#requires -Version 5.1
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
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
    param([string]$Path, [string]$PublicXml, [string]$PinnedVersion = '1.1.0', [string]$PinnedRepository = 'CubeixRop/chatgpt-company-releases', [string]$RootName = 'ChatGPT-Company', [string]$ManifestMode = 'valid')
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
            'compaction-settings.json' = '{"schema":1,"completedTurnsPerChat":80}'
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

function Reset-ReleaseLookupMock {
    $script:lookupCalls = New-Object 'Collections.Generic.List[string]'
    $script:lookupTagResponse = $null
    $script:lookupPages = @{}
    $script:lookupFailurePage = 0
    $script:lookupBase = 'https://api.github.com/repos/ExampleCo/company-chat'
    $script:allowPatch = $false
    $script:patchResponseOverride = $null
}

function Invoke-CompanyGitHub {
    param([string]$Method, [string]$Url, $Body, [switch]$AllowNotFound)
    if ($Method -ceq 'PATCH' -and $script:allowPatch) {
        $script:patchUrl = $Url
        $script:patchBody = $Body
        if ($null -ne $script:patchResponseOverride) { return $script:patchResponseOverride }
        return [pscustomobject]@{id=[long]472773421;tag_name=$Body.tag_name;draft=$Body.draft;prerelease=$Body.prerelease}
    }
    if ($Method -cne 'GET') { throw 'Offline release mock forbids unexpected network mutations.' }
    $script:lookupCalls.Add($Url)
    if ($Url -ceq ($script:lookupBase + '/releases/tags/v1.1.0')) {
        if (-not $AllowNotFound) { throw 'Tag lookup must allow 404.' }
        return $script:lookupTagResponse
    }
    if ($AllowNotFound) { throw 'Release list errors must never be treated as not found.' }
    $pagePrefix = $script:lookupBase + '/releases?per_page=100&page='
    if (-not $Url.StartsWith($pagePrefix,[StringComparison]::Ordinal)) { throw 'Unexpected mocked lookup URL.' }
    $page = [int]$Url.Substring($pagePrefix.Length)
    if ($script:lookupFailurePage -eq $page) { throw 'Mock release list request failed.' }
    if (-not $script:lookupPages.ContainsKey($page)) { return @() }
    return $script:lookupPages[$page]
}

try {
    # Lookup tests call only the GET-only in-memory mock above. They never
    # construct an HTTP client, request a token, or access production keys.
    $draft = [pscustomobject]@{ id=[long]472773421;tag_name='v1.1.0';draft=$true;assets=@();upload_url='https://uploads.github.com/repos/ExampleCo/company-chat/releases/472773421/assets{?name,label}' }
    $published = [pscustomobject]@{ id=[long]472773422;tag_name='v1.1.0';draft=$false;assets=@() }
    Reset-ReleaseLookupMock
    $script:lookupTagResponse = $draft
    $found = Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets
    Assert-Test ($found.id -eq $draft.id -and $script:lookupCalls.Count -eq 1) 'Exact tag lookup reuses the existing draft.'
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' } 'draft already exists' 'Existing drafts require explicit asset replacement.'
    $script:lookupTagResponse = $published
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'already published' 'Published tag lookup remains immutable.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @($draft)
    $found = Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets
    Assert-Test ($found.id -eq $draft.id -and $script:lookupCalls.Count -eq 2) 'Tag 404 finds and reuses an untagged draft through the release list.'
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' } 'draft already exists' 'Untagged drafts still require explicit replacement.'
    Reset-ReleaseLookupMock
    $fullPage = @(1..100 | ForEach-Object { [pscustomobject]@{id=[long]$_;tag_name=('v9.0.'+$_);draft=$true} })
    $script:lookupPages[1] = $fullPage
    $script:lookupPages[2] = @($draft)
    $found = Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets
    Assert-Test ($found.id -eq $draft.id -and $script:lookupCalls.Count -eq 3) 'Draft lookup paginates beyond 100 releases.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @($draft) + $fullPage[0..98]
    $script:lookupPages[2] = @([pscustomobject]@{id=[long]999;tag_name='v1.1.0';draft=$true})
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'Multiple releases' 'Distinct matching drafts on later pages fail closed.'
    Assert-Test ($script:lookupCalls.Count -eq 3) 'Lookup continues through full pages after its first match.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @($draft) + $fullPage[0..98]
    $script:lookupPages[2] = @($draft)
    $found = Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets
    Assert-Test ($found.id -eq $draft.id) 'The same release ID repeated across pages is not an ambiguous draft.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = $fullPage
    $found = Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets
    Assert-Test ($null -eq $found -and $script:lookupCalls.Count -eq 3) 'A full page followed by an empty page terminates as no existing release.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @([pscustomobject]@{id=[long]99;tag_name='V1.1.0';draft=$true})
    Assert-Test ($null -eq (Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets)) 'Only an exact case-sensitive tag match is reused.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @($published)
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'already published' 'Published release found through fallback remains immutable.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @([pscustomobject]@{id=[long]99;tag_name='v1.1.0';draft='false'})
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'unexpected release' 'Malformed draft status fails closed.'
    Reset-ReleaseLookupMock
    $script:lookupPages[1] = @([pscustomobject]@{id='99';tag_name='v1.1.0';draft=$true})
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'invalid matching release' 'Malformed release IDs fail closed.'
    Reset-ReleaseLookupMock
    $script:lookupFailurePage = 1
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'Mock release list request failed' 'Release list errors propagate instead of permitting a new draft.'
    Reset-ReleaseLookupMock
    $script:lookupTagResponse = [pscustomobject]@{id=[long]99;tag_name='v2.0.0';draft=$true}
    Assert-Rejected { Get-CompanyReusableDraft -ApiBase $script:lookupBase -Tag 'v1.1.0' -ReplaceExistingDraftAssets } 'unexpected release' 'Unexpected direct tag response fails closed.'

    Reset-ReleaseLookupMock
    $script:allowPatch = $true
    $finalize = @{ApiBase=$script:lookupBase;ReleaseId=[long]472773421;Tag='v1.1.0';Name='ChatGPT Company 1.1.0';ReleaseBody='Offline fixture'}
    foreach ($publishNow in @($false, $true)) {
        $final = Set-CompanyReleaseState @finalize -Publish:$publishNow
        Assert-Test ($script:patchUrl -ceq ($script:lookupBase + '/releases/472773421')) 'Final release update must target the existing release ID.'
        Assert-Test ($script:patchBody.tag_name -ceq 'v1.1.0' -and $final.tag_name -ceq 'v1.1.0') 'Both draft edits and publication must explicitly pin the exact release tag.'
        Assert-Test ($script:patchBody.draft -eq (-not $publishNow) -and $final.draft -eq (-not $publishNow)) 'Final draft state must follow the explicit publication flag.'
        Assert-Test (($script:patchBody.Keys | Sort-Object) -join ',' -ceq 'body,draft,name,prerelease,tag_name') 'Final PATCH must include the complete release metadata contract.'
    }
    $script:patchResponseOverride = [pscustomobject]@{id=[long]472773421;tag_name='untagged-fixture';draft=$true}
    Assert-Rejected { Set-CompanyReleaseState @finalize } 'did not preserve' 'A changed response tag must block a success report.'
    $script:patchResponseOverride = [pscustomobject]@{id=[long]472773421;tag_name='v1.1.0';draft=$false}
    Assert-Rejected { Set-CompanyReleaseState @finalize } 'did not preserve' 'An unexpected publication state must block a success report.'
    $script:patchResponseOverride = [pscustomobject]@{id=[long]472773421;tag_name='v1.1.0';draft='true'}
    Assert-Rejected { Set-CompanyReleaseState @finalize } 'did not preserve' 'A non-boolean draft state must be rejected.'
    $script:patchResponseOverride = [pscustomobject]@{id=[long]472773422;tag_name='v1.1.0';draft=$true}
    Assert-Rejected { Set-CompanyReleaseState @finalize } 'did not preserve' 'An unexpected response release ID must be rejected.'
    $script:allowPatch = $false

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
        Repository = 'CubeixRop/Cubes-ChatGPT'; Version = '1.1.0'; ZipPath = $zipPath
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
    Assert-Test ($metadata.repository -ceq 'CubeixRop/Cubes-ChatGPT') 'Canonical publication targets the renamed GitHub repository.'
    Assert-Test ($payload.repository -ceq 'CubeixRop/chatgpt-company-releases') 'Renaming preserves the installed signed trust identity.'
    Assert-Test ((Get-CompanyTrustRepository 'CubeixRop/Cubes-ChatGPT') -ceq (Get-CompanyTrustRepository 'CubeixRop/chatgpt-company-releases')) 'Canonical and compatibility destinations share exactly one trust identity.'
    Assert-Test ((@(Get-CompanyPublishRepositories 'CubeixRop/Cubes-ChatGPT') -join ',') -ceq 'CubeixRop/Cubes-ChatGPT,CubeixRop/chatgpt-company-releases') 'Canonical direct publication includes both required feeds in order.'
    Assert-Test ((@(Get-CompanyPublishRepositories 'CubeixRop/chatgpt-company-releases') -join ',') -ceq 'CubeixRop/chatgpt-company-releases') 'Explicit legacy retry targets only the compatibility feed.'
    $assetFixture = [pscustomobject]@{name='fixture.zip';state='uploaded';size=[long]123;digest=('sha256:' + ('a' * 64))}
    Assert-CompanyUploadedAsset $assetFixture 'fixture.zip' 123 ('a' * 64)
    Assert-Test $true 'Exact GitHub upload state, integer size and digest are accepted.'
    foreach ($mutation in @(@{name='other.zip'},@{state='starter'},@{size=[long]124},@{size='123'},@{digest=('sha256:' + ('b' * 64))})) {
        $changedAsset = [ordered]@{name=$assetFixture.name;state=$assetFixture.state;size=$assetFixture.size;digest=$assetFixture.digest}
        foreach ($field in $mutation.Keys) { $changedAsset[$field] = $mutation[$field] }
        Assert-Rejected { Assert-CompanyUploadedAsset ([pscustomobject]$changedAsset) 'fixture.zip' 123 ('a' * 64) } 'does not match' 'Incorrect upload response cannot lead to publication.'
    }
    $legacyPrepare = @{} + $prepare
    $legacyPrepare.Repository = 'CubeixRop/chatgpt-company-releases'
    $legacyPrepare.OutputDirectory = Join-Path $testRoot 'prepared-legacy'
    $legacyResult = & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @legacyPrepare
    Assert-Test ([IO.File]::ReadAllText($legacyResult.ManifestPath) -ceq [IO.File]::ReadAllText($result.ManifestPath)) 'Both feeds receive byte-identical signed metadata for the same ZIP.'
    Assert-Rejected { Assert-CompanyRepository 'OtherCo/Cubes-ChatGPT' } 'does not match' 'A similarly named foreign publishing destination fails closed.'
    Assert-Rejected -Action { & (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @prepare } -Expected 'already exist' -Message 'Prepared metadata must not be silently replaced.'
    $patchZipPath = Join-Path $testRoot 'patch-fixture.zip'
    New-TestZip -Path $patchZipPath -PublicXml $publicXml -PinnedVersion '1.1.7.5'
    $patchPrepare = @{} + $prepare
    $patchPrepare.Version='1.1.7.5'; $patchPrepare.ZipPath=$patchZipPath
    $patchPrepare.OutputDirectory=Join-Path $testRoot 'prepared-patch'
    $patchResult=& (Join-Path $PSScriptRoot 'Publish-CompanyRelease.ps1') @patchPrepare
    $patchEnvelope=[IO.File]::ReadAllText($patchResult.ManifestPath) | ConvertFrom-Json
    $patchBytes=[Convert]::FromBase64String($patchEnvelope.payload)
    $patchPayload=[Text.Encoding]::UTF8.GetString($patchBytes) | ConvertFrom-Json
    $patchMetadata=[IO.File]::ReadAllText($patchResult.MetadataPath) | ConvertFrom-Json
    Assert-Test ($patchMetadata.body.Contains('/blob/v1.1.7.5/README.md#set-up-astra-and-your-api-key')) 'Picture guide follows the prepared release version.'
    Assert-Test ($patchMetadata.body.Contains('app/ChatGPT.exe') -and -not [regex]::IsMatch($patchMetadata.body, '[\x00-\x08\x0B\x0C\x0E-\x1F]')) 'Tutorial application path has no PowerShell escape/control characters.'
    Assert-Test ($verifyKey.VerifyData($patchBytes,$oid,[Convert]::FromBase64String($patchEnvelope.signature))) 'Four-part release metadata retains RSA signature validation.'
    Assert-Test ($patchPayload.version -ceq '1.1.7.5' -and $patchPayload.tag -ceq 'v1.1.7.5' -and $patchPayload.asset -ceq 'ChatGPT-Company-1.1.7.5-win-x64.zip') 'Four-part release preserves exact signed tag and asset names.'
    foreach ($invalid in @('v1.1.0', '1.1', '01.1.0', '1.1.0-beta', '1.1.0.0.0', '1.1.7.05', '1.1.7.1000000000', '2147483648.1.0',"1.1.7`n","1.1.7.5`n","1.1.7.5`r`n")) {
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
