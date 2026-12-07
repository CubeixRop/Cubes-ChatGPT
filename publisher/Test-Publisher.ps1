#requires -Version 5.1
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Publisher.Common.ps1')
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$testRoot = Join-Path $PSScriptRoot ('.publisher-test-' + [guid]::NewGuid().ToString('N'))
[System.IO.Directory]::CreateDirectory($testRoot) | Out-Null
$checks = 0
$verifyKey = $null
$otherKey = $null

function Assert-Test {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw ('TEST FAILED: ' + $Message) }
    $script:checks++
}

function Assert-Rejected {
    param([scriptblock]$Action, [string]$Expected, [string]$Message)
    $rejected = $false
    try { & $Action | Out-Null } catch {
        if ($_.Exception.Message -notlike ('*' + $Expected + '*')) { throw }
        $rejected = $true
    }
    Assert-Test -Condition $rejected -Message $Message
}

function New-TestZip {
    param([string]$Path, [string]$PublicXml, [string]$PinnedVersion = '1.1.0', [string]$PinnedRepository = 'ExampleCo/company-chat', [string]$RootName = 'ChatGPT-Company')
    $zip = [System.IO.Compression.ZipFile]::Open($Path, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        $files = @{
            'update-settings.json' = (@{ schema = 1; repository = $PinnedRepository; version = $PinnedVersion; checkIntervalHours = 6 } | ConvertTo-Json -Compress)
            'release-public-key.xml' = $PublicXml
            'README.txt' = 'Small offline publisher test. No application data.'
        }
        foreach ($name in $files.Keys) {
            $entry = $zip.CreateEntry($RootName + '/' + $name)
            $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
            try { $writer.Write($files[$name]) } finally { $writer.Dispose() }
        }
    } finally { $zip.Dispose() }
}

try {
    $keyPath = Join-Path $testRoot 'test-key.dpapi'
    $publicPath = Join-Path $testRoot 'test-public.xml'
    & (Join-Path $PSScriptRoot 'Initialize-ReleaseSigning.ps1') -SigningKeyPath $keyPath -PublicKeyPath $publicPath
    $encryptedHash = (Get-FileHash -LiteralPath $keyPath -Algorithm SHA256).Hash
    & (Join-Path $PSScriptRoot 'Initialize-ReleaseSigning.ps1') -SigningKeyPath $keyPath -PublicKeyPath $publicPath
    Assert-Test -Condition ((Get-FileHash -LiteralPath $keyPath -Algorithm SHA256).Hash -ceq $encryptedHash) -Message 'Initializer must retain an existing private key.'
    Assert-Test -Condition (-not [System.IO.File]::ReadAllText($keyPath).Contains('RSAKeyValue')) -Message 'Private key must be DPAPI encrypted.'
    $publicXml = [System.IO.File]::ReadAllText($publicPath)
    $zipPath = Join-Path $testRoot 'fixture.zip'
    New-TestZip -Path $zipPath -PublicXml $publicXml
    $prepare = @{
        Repository = 'ExampleCo/company-chat'; Version = '1.1.0'; ZipPath = $zipPath
        SigningKeyPath = $keyPath; OutputDirectory = (Join-Path $testRoot 'prepared'); PrepareOnly = $true
    }
    # This path never requests a token or connects to GitHub, even when GH_TOKEN is absent.
    $result = & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @prepare
    $envelope = [System.IO.File]::ReadAllText($result.ManifestPath) | ConvertFrom-Json
    $payloadBytes = [Convert]::FromBase64String($envelope.payload)
    $signature = [Convert]::FromBase64String($envelope.signature)
    $payload = [System.Text.Encoding]::UTF8.GetString($payloadBytes) | ConvertFrom-Json
    $verifyKey = New-CompanyRsa
    $verifyKey.FromXmlString($publicXml)
    $oid = [System.Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256')
    Assert-Test -Condition ($verifyKey.VerifyData($payloadBytes, $oid, $signature)) -Message 'Offline signed manifest must verify with the ZIP public key.'
    Assert-Test -Condition ($payload.sha256 -ceq (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()) -Message 'Manifest must hash the actual ZIP.'
    Assert-Test -Condition ($payload.bytes -eq (Get-Item -LiteralPath $zipPath).Length) -Message 'Manifest must record the actual ZIP length.'
    Assert-Test -Condition ($payload.tag -ceq 'v1.1.0' -and $payload.asset -ceq 'ChatGPT-Company-1.1.0-win-x64.zip' -and $payload.rootFolder -ceq 'ChatGPT-Company') -Message 'Manifest names must follow the updater contract.'
    $fieldNames = @($payload.PSObject.Properties.Name | Sort-Object)
    $expectedNames = @('schema', 'version', 'repository', 'tag', 'asset', 'sha256', 'bytes', 'rootFolder', 'minUpdaterVersion' | Sort-Object)
    Assert-Test -Condition (($fieldNames -join ',') -ceq ($expectedNames -join ',')) -Message 'Payload must contain exactly the agreed fields.'
    $tampered = [byte[]]$payloadBytes.Clone()
    $tampered[0] = $tampered[0] -bxor 1
    Assert-Test -Condition (-not $verifyKey.VerifyData($tampered, $oid, $signature)) -Message 'Changed payload must fail signature verification.'
    $badSignature = [byte[]]$signature.Clone()
    $badSignature[0] = $badSignature[0] -bxor 1
    Assert-Test -Condition (-not $verifyKey.VerifyData($payloadBytes, $oid, $badSignature)) -Message 'Changed signature must fail verification.'
    $metadata = [System.IO.File]::ReadAllText($result.MetadataPath) | ConvertFrom-Json
    Assert-Test -Condition ($metadata.draft -eq $true) -Message 'Release default must be draft.'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @prepare } -Expected 'already exist' -Message 'Prepared metadata must not be silently replaced.'
    foreach ($invalid in @('v1.1.0', '1.1', '01.1.0', '1.1.0-beta', '1.1.0.0', '2147483648.1.0')) {
        Assert-Rejected -Action { Assert-CompanyVersion -Value $invalid } -Expected 'Version' -Message ('Invalid version must be rejected: ' + $invalid)
    }
    Assert-Rejected -Action { Assert-CompanyRepository -Value 'https://github.com/ExampleCo/company-chat' } -Expected 'owner/repo' -Message 'Repository URLs must not be accepted as owner/repo.'
    $wrongVersion = @{} + $prepare
    $wrongVersion.Version = '1.2.0'
    $wrongVersion.OutputDirectory = Join-Path $testRoot 'wrong-version'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @wrongVersion } -Expected 'does not match' -Message 'Bundled version mismatch must fail.'
    $wrongRepo = @{} + $prepare
    $wrongRepo.Repository = 'DifferentCo/company-chat'
    $wrongRepo.OutputDirectory = Join-Path $testRoot 'wrong-repo'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @wrongRepo } -Expected 'does not match' -Message 'Pinned repository mismatch must fail.'
    $otherKey = New-CompanyRsa -KeySize 2048
    $wrongKeyZip = Join-Path $testRoot 'wrong-key.zip'
    New-TestZip -Path $wrongKeyZip -PublicXml $otherKey.ToXmlString($false)
    $wrongKey = @{} + $prepare
    $wrongKey.ZipPath = $wrongKeyZip
    $wrongKey.OutputDirectory = Join-Path $testRoot 'wrong-key'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @wrongKey } -Expected 'does not match' -Message 'ZIP with a different public key must fail.'
    $wrongRootZip = Join-Path $testRoot 'wrong-root.zip'
    New-TestZip -Path $wrongRootZip -PublicXml $publicXml -RootName 'Different-App'
    $wrongRoot = @{} + $prepare
    $wrongRoot.ZipPath = $wrongRootZip
    $wrongRoot.OutputDirectory = Join-Path $testRoot 'wrong-root'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @wrongRoot } -Expected 'root folder' -Message 'ZIP with a different root folder must fail.'
    Write-Host ('PASS: ' + $checks + ' offline publisher checks. Production keys and GitHub were not accessed.')
} finally {
    if ($null -ne $verifyKey) { $verifyKey.Dispose() }
    if ($null -ne $otherKey) { $otherKey.Dispose() }
    $resolvedTest = [System.IO.Path]::GetFullPath($testRoot)
    $allowedParent = [System.IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\') + '\'
    if ($resolvedTest.StartsWith($allowedParent, [StringComparison]::OrdinalIgnoreCase) -and [System.IO.Path]::GetFileName($resolvedTest).StartsWith('.publisher-test-')) {
        Remove-Item -LiteralPath $resolvedTest -Recurse -Force -ErrorAction SilentlyContinue
    }
}
