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
    param([string]$Path, [string]$PublicXml, [string]$PinnedVersion = '1.1.0', [string]$PinnedRepository = 'ExampleCo/company-chat', [string]$RootName = 'ChatGPT-Company', [string]$ManifestMode = 'valid')
    $zip = [System.IO.Compression.ZipFile]::Open($Path, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        $files = [ordered]@{
            'update-settings.json' = (@{ schema = 1; repository = $PinnedRepository; version = $PinnedVersion; checkIntervalHours = 6 } | ConvertTo-Json -Compress)
            'release-public-key.xml' = $PublicXml
            'README.txt' = 'Small offline publisher test. No application data.'
            'app/ChatGPT.exe' = 'FAKE EXECUTABLE FIXTURE. NEVER RUN.'
            'primary-runtime/runtime.json' = '{}'
            'Start-Company.ps1' = '# fake offline fixture launcher'
            'Company-Update.ps1' = '# fake offline fixture updater'
        }
        if ($ManifestMode -eq 'missing-required') { $files.Remove('Start-Company.ps1') }
        $inventory = @()
        $sha = [Security.Cryptography.SHA256]::Create()
        try {
            foreach ($name in $files.Keys) {
                $bytes = [Text.Encoding]::UTF8.GetBytes($files[$name])
                $inventory += [pscustomobject]@{ path=$name; bytes=[long]$bytes.Length; sha256=[BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() }
            }
        } finally { $sha.Dispose() }
        $manifest = [ordered]@{schema=1;package='ChatGPT-Company';version=$PinnedVersion;app_version='26.1201.41126';primary_runtime_version='26.1205.12249';privacy=@{profile_data_included=$false;api_key_included=$false;github_token_included=$false};files=$inventory}
        switch ($ManifestMode) {
            'stale-version' { $manifest.version = '1.0.0' }
            'missing-file' { $manifest.files[0].path = 'does-not-exist.txt' }
            'extra-file' { $files['unlisted.txt'] = 'not in manifest' }
            'bad-size' { $manifest.files[0].bytes++ }
            'bad-hash' { $manifest.files[0].sha256 = ('0' * 64) }
            'duplicate-path' { $manifest.files += $manifest.files[0] }
            'self-listed' { $manifest.files[0].path = 'PACKAGE-MANIFEST.json' }
            'unsafe-path' { $manifest.files[0].path = '../outside.txt' }
            'bad-privacy' { $manifest.privacy.api_key_included = $true }
            'unknown-field' { $manifest['surprise'] = 1 }
        }
        if ($ManifestMode -ne 'missing-manifest') { $files['PACKAGE-MANIFEST.json'] = ConvertTo-Json $manifest -Depth 10 -Compress }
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
    $manifestCases = @(
        @{Mode='missing-manifest';Expected='must contain PACKAGE-MANIFEST.json'},
        @{Mode='stale-version';Expected='manifest version does not match'},
        @{Mode='missing-file';Expected='inventory does not match'},
        @{Mode='extra-file';Expected='inventory does not match'},
        @{Mode='bad-size';Expected='byte length does not match'},
        @{Mode='bad-hash';Expected='SHA256 does not match'},
        @{Mode='duplicate-path';Expected='duplicate paths'},
        @{Mode='self-listed';Expected='lists itself'},
        @{Mode='unsafe-path';Expected='unsafe relative path'},
        @{Mode='missing-required';Expected='missing a required application file'},
        @{Mode='bad-privacy';Expected='privacy fields must be false'},
        @{Mode='unknown-field';Expected='unsupported field'}
    )
    foreach ($case in $manifestCases) {
        $invalidZip = Join-Path $testRoot ($case.Mode + '.zip')
        New-TestZip -Path $invalidZip -PublicXml $publicXml -ManifestMode $case.Mode
        $invalidPackage = @{} + $prepare
        $invalidPackage.ZipPath = $invalidZip
        $invalidPackage.OutputDirectory = Join-Path $testRoot ('prepared-' + $case.Mode)
        Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @invalidPackage } -Expected $case.Expected -Message ('Invalid package manifest must fail before signing: ' + $case.Mode)
        Assert-Test -Condition (-not [IO.Directory]::Exists($invalidPackage.OutputDirectory)) -Message ('Invalid package must not create prepared outputs: ' + $case.Mode)
    }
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
