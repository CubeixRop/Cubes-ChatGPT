param([string]$Updater = (Join-Path $PSScriptRoot '..\client\Company-Update.ps1'))
$ErrorActionPreference = 'Stop'
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
$beforeTypes = 'CompanyUpdater.IO' -as [type]
$loadOutput = @(. $Updater)
if ($loadOutput.Count -ne 0 -or (-not $beforeTypes -and ('CompanyUpdater.IO' -as [type]))) { throw 'Dot-source has side effects' }
Initialize-CompanyUpdater
$script:assertions = 0
$script:fixture = Join-Path ([IO.Path]::GetTempPath()) ('company-updater-tests-' + [guid]::NewGuid().ToString('N'))
$savedLocalAppData = $env:LOCALAPPDATA
$script:repo = 'CubeixRop/chatgpt-company-releases'
$script:downloadRepo = 'CubeixRop/Cubes-ChatGPT'
$script:privateKey = New-Object Security.Cryptography.RSACryptoServiceProvider(2048,(New-Object Security.Cryptography.CspParameters(24)))
$script:privateKey.PersistKeyInCsp = $false
$script:publicXml = $script:privateKey.ToXmlString($false)

function Check($Condition, [string]$Message) {
    $script:assertions++
    if (-not $Condition) { throw ('FAILED: ' + $Message) }
}
function Reject([scriptblock]$Action, [string]$Message) {
    $rejected = $false
    try { & $Action | Out-Null } catch { $rejected = $true }
    Check $rejected $Message
}
function Put([string]$Path, [string]$Content) {
    [CompanyUpdater.IO]::Mkdir([IO.Path]::GetDirectoryName($Path))
    [CompanyUpdater.IO]::Write($Path, [Text.Encoding]::UTF8.GetBytes($Content))
}
function Sign($Payload) {
    $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $Payload -Compress -Depth 10))
    $signature = $script:privateKey.SignData($bytes,[Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256'))
    return [pscustomobject]@{ schema=1; payload=[Convert]::ToBase64String($bytes); signature=[Convert]::ToBase64String($signature) }
}
function Make-Archive([string]$Path, [object[]]$Entries) {
    $file = New-Object IO.FileStream([CompanyUpdater.IO]::Long($Path),[IO.FileMode]::CreateNew)
    try {
        $zip = New-Object IO.Compression.ZipArchive($file,[IO.Compression.ZipArchiveMode]::Create,$false)
        try {
            foreach ($item in $Entries) {
                $entry = $zip.CreateEntry($item.Name)
                if ($null -ne $item.Attributes) { $entry.ExternalAttributes = $item.Attributes }
                $stream = $entry.Open()
                try { $stream.Write($item.Bytes,0,$item.Bytes.Length) } finally { $stream.Dispose() }
            }
        } finally { $zip.Dispose() }
    } finally { $file.Dispose() }
}
function Fixture-Release([string]$Version) {
    $root = Join-CompanyPath $script:fixture ('source-' + $Version + '-' + [guid]::NewGuid().ToString('N'))
    [CompanyUpdater.IO]::Mkdir($root)
    $files = [ordered]@{
        'app/ChatGPT.exe'='FAKE EXECUTABLE - NEVER RUN'
        'primary-runtime/runtime.json'='{}'
        'Start-Company.ps1'='# fake fixture launcher'
        'Company-Update.ps1'='# fake fixture updater'
        'release-public-key.xml'=$script:publicXml
        'update-settings.json'=('{"schema":1,"repository":"' + $script:repo + '","version":"' + $Version + '","checkIntervalHours":6}')
        ('primary-runtime/' + ('very-long-runtime-subdirectory/' * 10) + 'asset.txt')='LONG PATH FIXTURE'
    }
    $inventory = @()
    $entries = @()
    foreach ($relative in $files.Keys) {
        $path = Join-CompanyPath $root $relative
        Put $path $files[$relative]
        $bytes = [Text.Encoding]::UTF8.GetBytes($files[$relative])
        $inventory += [pscustomobject]@{ path=$relative; bytes=[long]$bytes.Length; sha256=[CompanyUpdater.IO]::HashBytes($bytes) }
        $entries += [pscustomobject]@{ Name=('ChatGPT-Company/' + $relative); Bytes=$bytes }
    }
    $manifest = ConvertTo-Json @{schema=1;package='ChatGPT-Company';version=$Version;app_version='26.1201.41126';primary_runtime_version='26.1205.12249';privacy=@{profile_data_included=$false;api_key_included=$false;github_token_included=$false};files=$inventory} -Depth 10 -Compress
    Put (Join-CompanyPath $root 'PACKAGE-MANIFEST.json') $manifest
    $entries += [pscustomobject]@{Name='ChatGPT-Company/PACKAGE-MANIFEST.json';Bytes=[Text.Encoding]::UTF8.GetBytes($manifest)}
    $archive = $root + '.zip'
    Make-Archive $archive $entries
    $payload = [pscustomobject]@{schema=1;version=$Version;repository=$script:repo;tag=('v'+$Version);asset=('ChatGPT-Company-'+$Version+'-win-x64.zip');sha256=[CompanyUpdater.IO]::Hash($archive);bytes=[CompanyUpdater.IO]::Size($archive);rootFolder='ChatGPT-Company';minUpdaterVersion=1}
    $envelope = Sign $payload
    return [pscustomobject]@{Root=$root;Archive=$archive;Payload=$payload;Envelope=$envelope}
}
function Activate-Fixture($Value) {
    $script:remote = $Value
    $base = 'https://github.com/' + $script:downloadRepo + '/releases/download/' + $Value.Payload.tag + '/'
    $script:releaseResponse = [pscustomobject]@{tag_name=$Value.Payload.tag;draft=$false;prerelease=$false;assets=@(
        [pscustomobject]@{name='company-update.json';browser_download_url=($base+'company-update.json')},
        [pscustomobject]@{name=$Value.Payload.asset;browser_download_url=($base+$Value.Payload.asset);size=$Value.Payload.bytes}
    )}
}
function Get-CompanyWebJson([string]$Url) {
    $script:webCalls++
    if ($script:networkFailure) { throw 'FAKE OFFLINE' }
    if ($Url -ceq ('https://api.github.com/repos/'+$script:downloadRepo+'/releases/latest')) {
        if ($script:apiFailure -eq '403') { throw (New-Object Net.WebException('Fixture API HTTP403', [Net.WebExceptionStatus]::ProtocolError)) }
        if ($script:apiFailure -eq 'timeout') { throw (New-Object Net.WebException('Fixture API timeout', [Net.WebExceptionStatus]::Timeout)) }
        if ($script:apiFailure -eq 'offline') { throw (New-Object Net.WebException('Fixture API offline', [Net.WebExceptionStatus]::ConnectFailure)) }
        if ($script:apiFailure -eq 'malformed') { throw 'Fixture malformed JSON' }
        return $script:releaseResponse
    }
    if ($Url -ceq ('https://github.com/'+$script:downloadRepo+'/releases/latest/download/company-update.json')) {
        $script:directCalls++
        if ($script:directFailure) { throw (New-Object Net.WebException('Fixture direct offline', [Net.WebExceptionStatus]::ConnectFailure)) }
        if ($null -ne $script:directEnvelope) { return $script:directEnvelope }
        return $script:remote.Envelope
    }
    if ($Url.EndsWith('/company-update.json')) { return $script:remote.Envelope }
    throw 'Unexpected fixture URL'
}
function Save-CompanyDownload([string]$Url,[string]$Destination,[long]$ExpectedBytes) {
    $script:downloadCalls++
    if ($script:downloadFailure) { throw 'FAKE DOWNLOAD FAILURE' }
    $bytes = [CompanyUpdater.IO]::Read($script:remote.Archive)
    if ($script:corruptDownload) { $bytes[0] = $bytes[0] -bxor 1 }
    [CompanyUpdater.IO]::Write($Destination,$bytes)
}
function Get-CompanyRunningBundle([string]$InstallRoot) { return $script:runningBundle }
function Cache-Root {
    $scope = [CompanyUpdater.IO]::HashBytes([Text.Encoding]::UTF8.GetBytes($script:repo + "`n" + $script:publicXml)).Substring(0,16)
    return (Join-CompanyPath $env:LOCALAPPDATA ('ChatGPT-Company-Xingchi\Updates\'+$scope))
}
function Reset-Cache {
    $env:LOCALAPPDATA = Join-CompanyPath $script:fixture ('local-' + [guid]::NewGuid().ToString('N'))
    $script:webCalls=0; $script:downloadCalls=0; $script:networkFailure=$false
    $script:downloadFailure=$false; $script:corruptDownload=$false; $script:runningBundle=$null
    $script:apiFailure=$null; $script:directCalls=0; $script:directFailure=$false; $script:directEnvelope=$null
}

try {
    [CompanyUpdater.IO]::Mkdir($script:fixture)
    $original = Fixture-Release '1.1.0'
    $v12 = Fixture-Release '1.2.0'
    $v13 = Fixture-Release '1.3.0'
    $settings = Read-CompanySettings $original.Root
    Check ((ConvertTo-CompanyVersion '1.1.7') -eq (ConvertTo-CompanyVersion '1.1.7.0')) 'three-part versions normalize to revision zero'
    Check ((ConvertTo-CompanyVersion '1.1.7.5') -gt (ConvertTo-CompanyVersion '1.1.7')) 'next four-part patch sorts after current release'
    Check ((ConvertTo-CompanyVersion '1.1.7.5') -lt (ConvertTo-CompanyVersion '1.1.8')) 'next patch sorts before next three-part minor'
    foreach ($invalidVersion in @('1.1','1.1.7.05','01.1.7.5','1.1.7.5.0','1.1.7-beta','1.1.7.1000000000',"1.1.7`n","1.1.7.5`n","1.1.7.5`r`n")) {
        Reject { ConvertTo-CompanyVersion $invalidVersion } ('invalid version rejected: ' + $invalidVersion)
    }
    $nextPatch = Fixture-Release '1.1.7.5'
    Reset-Cache
    Activate-Fixture $nextPatch
    $script:releaseResponse.tag_name = "v1.1.7.5`n"
    Reject { Get-CompanyRelease $settings $script:publicXml } 'API release tags reject trailing newline'
    foreach ($apiMode in @($null,'403')) {
        Reset-Cache
        Activate-Fixture $nextPatch
        $script:apiFailure=$apiMode
        $patchRelease=Get-CompanyRelease $settings $script:publicXml
        Check ($patchRelease.Payload.version -ceq '1.1.7.5' -and $patchRelease.Url.Contains('/v1.1.7.5/ChatGPT-Company-1.1.7.5-win-x64.zip')) 'four-part signed release preserves exact tag and asset through API or direct discovery'
        $patchRoot=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
        Check ($patchRoot -ceq (Join-CompanyPath (Cache-Root) 'versions/1.1.7.5')) 'four-part signed package stages and selects authenticated target'
    }
    foreach ($failure in @('403','timeout','offline')) {
        Reset-Cache
        Activate-Fixture $v12
        $script:apiFailure=$failure
        $release=Get-CompanyRelease $settings $script:publicXml
        Check ($release.Url -ceq ('https://github.com/'+$script:downloadRepo+'/releases/download/v1.2.0/ChatGPT-Company-1.2.0-win-x64.zip') -and $script:directCalls -eq 1) ('API '+$failure+' discovers signed direct manifest with exact versioned URL')
        $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
        Check ($result -ceq (Join-CompanyPath (Cache-Root) 'versions/1.2.0') -and $script:downloadCalls -eq 1) ('API '+$failure+' installs verified update through direct signed metadata')
        $script:directFailure=$true
        $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
        Check ($result -ceq (Join-CompanyPath (Cache-Root) 'versions/1.2.0')) ('API '+$failure+' plus direct failure keeps prior valid cached bundle')
    }
    Reset-Cache
    Activate-Fixture $v12
    $script:apiFailure='malformed'
    Reject { Get-CompanyRelease $settings $script:publicXml } 'malformed API JSON fails closed'
    Check ($script:directCalls -eq 0) 'malformed API JSON never triggers alternate discovery'
    $script:apiFailure=$null
    $script:releaseResponse.draft=$true
    Reject { Get-CompanyRelease $settings $script:publicXml } 'invalid stable API release fails closed'
    Check ($script:directCalls -eq 0) 'invalid API release never triggers alternate discovery'
    Reset-Cache
    Activate-Fixture $v12
    $script:apiFailure='403'
    $tampered=$v12.Envelope | ConvertTo-Json | ConvertFrom-Json
    $signature=[Convert]::FromBase64String($tampered.signature); $signature[0]=$signature[0] -bxor 1
    $tampered.signature=[Convert]::ToBase64String($signature)
    $script:directEnvelope=$tampered
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root -and $script:downloadCalls -eq 0) 'invalid direct signature keeps original and never downloads ZIP'
    $badPayload=$v12.Payload | ConvertTo-Json | ConvertFrom-Json
    $badPayload.repository='attacker/repo'
    $script:directEnvelope=Sign $badPayload
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root -and $script:downloadCalls -eq 0) 'signed wrong-repository direct manifest is rejected without ZIP download'
    $script:directEnvelope=$original.Envelope
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root -and $script:downloadCalls -eq 0) 'stale valid direct manifest cannot downgrade or redownload current version'
    $script:directEnvelope=$null; $script:directFailure=$true
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root -and $script:downloadCalls -eq 0) 'both discovery endpoints unavailable keeps original usable'
    $verified = Get-CompanySignedPayload $v12.Envelope $script:publicXml $script:repo
    Check ($verified.version -ceq '1.2.0') 'valid RSA-SHA256 signature'
    $bad = $v12.Envelope | ConvertTo-Json | ConvertFrom-Json
    $bad.payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('{"schema":1}'))
    Reject { Get-CompanySignedPayload $bad $script:publicXml $script:repo } 'tampered signed payload rejected'
    $bad = $v12.Envelope | ConvertTo-Json | ConvertFrom-Json
    $signature = [Convert]::FromBase64String($bad.signature); $signature[0] = $signature[0] -bxor 1
    $bad.signature = [Convert]::ToBase64String($signature)
    Reject { Get-CompanySignedPayload $bad $script:publicXml $script:repo } 'tampered signature rejected'
    foreach ($mutation in @(
        @{repository='other/repo'}, @{tag='v8.0.0'}, @{asset='other.zip'}, @{version='01.2.0'},
        @{rootFolder='../escape'}, @{minUpdaterVersion=2}, @{bytes=0}, @{bytes=2147483649}, @{sha256='bad'}, @{schema=2}
    )) {
        $payload = $v12.Payload | ConvertTo-Json | ConvertFrom-Json
        foreach ($name in $mutation.Keys) { $payload.$name = $mutation[$name] }
        $envelope = Sign $payload
        Reject { Get-CompanySignedPayload $envelope $script:publicXml $script:repo } ('invalid signed field '+($mutation.Keys -join ','))
    }
    Assert-CompanyBundle $v12.Root $v12.Payload $script:publicXml
    Check $true 'fixture inventory including long paths validates'
    foreach ($names in @(
        @('ChatGPT-Company/../escape'), @('/ChatGPT-Company/escape'), @('C:/escape'),
        @('ChatGPT-Company/app/evil:ads'), @('ChatGPT-Company/app/a','ChatGPT-Company/app/A'),
        @('ChatGPT-Company/app\\evil'), @('OtherFolder/evil'), @('ChatGPT-Company/app/NUL.txt')
    )) {
        $archive = Join-CompanyPath $script:fixture ([guid]::NewGuid().ToString('N')+'.zip')
        $entries = @($names | ForEach-Object { [pscustomobject]@{Name=$_;Bytes=[byte[]]@(65)} })
        Make-Archive $archive $entries
        $destination = Join-CompanyPath $script:fixture ([guid]::NewGuid().ToString('N'))
        Reject { Expand-CompanyArchive $archive $destination 'ChatGPT-Company' } ('unsafe ZIP '+($names -join ','))
    }
    $linkZip = Join-CompanyPath $script:fixture 'symlink.zip'
    Make-Archive $linkZip @([pscustomobject]@{Name='ChatGPT-Company/app/link';Bytes=[byte[]]@(65);Attributes=[int](-1577058304)})
    Reject { Expand-CompanyArchive $linkZip (Join-CompanyPath $script:fixture 'symlink-out') 'ChatGPT-Company' } 'symlink rejected'
    $reparseZip = Join-CompanyPath $script:fixture 'reparse.zip'
    Make-Archive $reparseZip @([pscustomobject]@{Name='ChatGPT-Company/app/link';Bytes=[byte[]]@(65);Attributes=1024})
    Reject { Expand-CompanyArchive $reparseZip (Join-CompanyPath $script:fixture 'reparse-out') 'ChatGPT-Company' } 'reparse point rejected'

    Reset-Cache
    Activate-Fixture $v12
    $result = @(Get-CompanyLaunchBundle -InstallRoot $original.Root -Force)
    Check ($result.Count -eq 1 -and $result[0] -is [string]) 'public function returns only a string'
    $installed12 = $result[0]
    Check ($installed12 -ceq (Join-CompanyPath (Cache-Root) 'versions/1.2.0')) 'new version selected'
    Check ([CompanyUpdater.IO]::FileExists((Join-CompanyPath $installed12 'app/ChatGPT.exe'))) 'new executable exists'
    $pointer = Read-CompanyJson (Join-CompanyPath (Cache-Root) 'current.json')
    Check ($pointer.version -ceq '1.2.0') 'pointer committed after valid install'
    Assert-CompanyCachedProof $installed12 $v12.Payload
    Check $true 'cached manifest anchored to signed archive'
    $calls = $script:webCalls; $downloads = $script:downloadCalls
    $script:runningBundle = $original.Root
    $cachedOnly = Get-CompanyLaunchBundle -InstallRoot $original.Root -CachedOnly
    Check ($cachedOnly -ceq $installed12) 'direct cached selection bypasses its own running process'
    Check ($script:webCalls -eq $calls -and $script:downloadCalls -eq $downloads) 'cached-only selection performs no discovery or download'
    $sameCached = Get-CompanyLaunchBundle -InstallRoot $installed12 -CachedOnly
    Check ($sameCached -ceq $installed12) 'same-version cache does not trigger another handoff'
    $cachedEnvelopePath = $installed12 + '.release.json'
    $cachedEnvelopeBytes = [CompanyUpdater.IO]::Read($cachedEnvelopePath)
    $badCachedEnvelope = Read-CompanyJson $cachedEnvelopePath
    $badCachedEnvelope.signature = 'AA=='
    Write-CompanyJson $cachedEnvelopePath $badCachedEnvelope
    Check ((Get-CompanyLaunchBundle -InstallRoot $original.Root -CachedOnly) -ceq $original.Root) 'invalid cached signature cannot select another executable'
    [CompanyUpdater.IO]::Write($cachedEnvelopePath, $cachedEnvelopeBytes)
    $wrongCachedPayload = $v12.Payload | ConvertTo-Json -Depth 10 | ConvertFrom-Json
    $wrongCachedPayload.repository = 'other/repository'
    Write-CompanyJson $cachedEnvelopePath (Sign $wrongCachedPayload)
    Check ((Get-CompanyLaunchBundle -InstallRoot $original.Root -CachedOnly) -ceq $original.Root) 'wrong signed repository cannot select a cache'
    [CompanyUpdater.IO]::Write($cachedEnvelopePath, $cachedEnvelopeBytes)
    $cachedAppPath = Join-CompanyPath $installed12 'app/ChatGPT.exe'
    $cachedAppBytes = [CompanyUpdater.IO]::Read($cachedAppPath)
    [CompanyUpdater.IO]::Write($cachedAppPath, [Text.Encoding]::UTF8.GetBytes('tampered'))
    Check ((Get-CompanyLaunchBundle -InstallRoot $original.Root -CachedOnly) -ceq $original.Root) 'cache-only selection retains full inventory verification'
    [CompanyUpdater.IO]::Write($cachedAppPath, $cachedAppBytes)
    Check ($script:webCalls -eq $calls -and $script:downloadCalls -eq $downloads) 'rejected caches never trigger discovery or download in cached-only mode'
    $script:runningBundle = $null
    # A lock held by another thread simulates a concurrent launcher. It may
    # select the completed current copy but must never check or download.
    $scope = [CompanyUpdater.IO]::HashBytes([Text.Encoding]::UTF8.GetBytes($script:repo + "`n" + $script:publicXml)).Substring(0,16)
    $lockHolder = [PowerShell]::Create()
    $signal = New-Object Threading.ManualResetEvent($false)
    $releaseSignal = New-Object Threading.ManualResetEvent($false)
    $null = $lockHolder.AddScript({param($Name,$Ready,$Release)
        $lock=New-Object Threading.Mutex($false,$Name)
        $null=$lock.WaitOne(); $null=$Ready.Set()
        try { $null=$Release.WaitOne(15000) } finally { $lock.ReleaseMutex(); $lock.Dispose() }
    }).AddArgument(('Local\ChatGPT-Company-Update-'+$scope)).AddArgument($signal).AddArgument($releaseSignal)
    $lockRun=$lockHolder.BeginInvoke()
    try {
        Check ($signal.WaitOne(5000)) 'fixture obtains concurrent update lock'
        $calls=$script:webCalls
        $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
        Check ($result -ceq $installed12 -and $script:webCalls -eq $calls) 'concurrent launch returns complete current without network'
    } finally { $null=$releaseSignal.Set(); $lockHolder.EndInvoke($lockRun); $lockHolder.Dispose(); $signal.Dispose(); $releaseSignal.Dispose() }
    $calls = $script:webCalls
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root
    Check ($result -ceq $installed12 -and $script:webCalls -gt $calls) 'every launch discovers immediately despite a fresh last-check record'
    Activate-Fixture $v13
    $script:downloadFailure=$true
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12) 'download failure retains current'
    Check ((Read-CompanyJson (Join-CompanyPath (Cache-Root) 'current.json')).version -ceq '1.2.0') 'failed download leaves pointer unchanged'
    $script:downloadFailure=$false; $script:corruptDownload=$true
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12 -and -not [CompanyUpdater.IO]::DirectoryExists((Join-CompanyPath (Cache-Root) 'versions/1.3.0'))) 'bad download hash never installs'
    $script:corruptDownload=$false
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    $installed13 = $result
    Check ($installed13 -ceq (Join-CompanyPath (Cache-Root) 'versions/1.3.0')) 'next version installs'
    Check ([CompanyUpdater.IO]::DirectoryExists($installed12)) 'previous version preserved'
    Write-CompanyJson (Join-CompanyPath (Cache-Root) 'current.json') @{schema=1;version='1.2.0'}
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root
    Check ($result -ceq $installed13) 'unsigned pointer cannot roll back intact newer copy'
    $script:networkFailure=$true
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed13) 'offline uses verified current'
    Put (Join-CompanyPath $installed13 'app/ChatGPT.exe') 'tampered'
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12) 'tampered current falls back to prior verified bundle'
    $manifest = Read-CompanyJson (Join-CompanyPath $installed13 'PACKAGE-MANIFEST.json')
    $manifest.files[0].bytes = [CompanyUpdater.IO]::Size((Join-CompanyPath $installed13 $manifest.files[0].path))
    $manifest.files[0].sha256 = [CompanyUpdater.IO]::Hash((Join-CompanyPath $installed13 $manifest.files[0].path))
    Write-CompanyJson (Join-CompanyPath $installed13 'PACKAGE-MANIFEST.json') $manifest
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12) 'rewritten cached manifest cannot authenticate tampered files'
    Write-CompanyJson (Join-CompanyPath (Cache-Root) 'current.json') @{schema=1;version='../../outside'}
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12) 'malicious pointer ignored'
    $script:networkFailure=$false
    Activate-Fixture $original
    $downloads = $script:downloadCalls
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12 -and $script:downloadCalls -eq $downloads) 'downgrade rejected without downloading'
    $script:runningBundle=$installed12
    $calls=$script:webCalls
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $installed12 -and $script:webCalls -eq $calls) 'running profile defers all update checks'
    $script:runningBundle=$null
    Reset-Cache
    Activate-Fixture $v12
    $script:releaseResponse.assets[1].browser_download_url='https://github.com.evil.invalid/package.zip'
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root -and $script:downloadCalls -eq 0) 'exact GitHub asset URL enforced'
    Reset-Cache
    Activate-Fixture $v12
    $script:networkFailure=$true
    $result = Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root) 'first startup offline returns original'
    Reset-Cache
    Activate-Fixture $v12
    # A failed atomic pointer commit leaves the complete version and proofs
    # available for authenticated recovery at the next startup.
    $cache=Cache-Root
    [CompanyUpdater.IO]::Mkdir((Join-CompanyPath $cache 'current.json'))
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq $original.Root) 'pointer commit failure returns original'
    $script:networkFailure=$true
    $result=Get-CompanyLaunchBundle -InstallRoot $original.Root -Force
    Check ($result -ceq (Join-CompanyPath $cache 'versions/1.2.0')) 'next startup recovers complete install after pointer failure'
    # A live app can stage a complete verified immutable replacement while its
    # current root stays in use; the full circle is never emitted on failures.
    Reset-Cache
    Activate-Fixture $v12
    $script:runningBundle=$original.Root
    $script:progressStates=New-Object 'Collections.Generic.List[string]'
    $progress={param($state,$version) $script:progressStates.Add([string]$state)}
    $originalHash=[CompanyUpdater.IO]::Hash((Join-CompanyPath $original.Root 'app/ChatGPT.exe'))
    $staged=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($staged -ceq (Join-CompanyPath (Cache-Root) 'versions/1.2.0')) 'running app stages a newer verified bundle without touching its executable'
    Check ([CompanyUpdater.IO]::Hash((Join-CompanyPath $original.Root 'app/ChatGPT.exe')) -ceq $originalHash) 'running executable remains byte identical'
    Check (($script:progressStates -join ',') -ceq 'checking,downloading,verifying,ready') 'ready is emitted only after full verification and atomic install'
    $script:progressStates.Clear()
    $stagedAgain=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($stagedAgain -ceq $staged -and $script:downloadCalls -eq 1 -and $script:progressStates.Contains('ready')) 'already authenticated newer cache may become ready without a second download'
    $script:directFailure=$true; $script:progressStates.Clear()
    $offlineCachedStage=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($offlineCachedStage -ceq $staged -and $script:progressStates.Contains('ready')) 'offline worker may restart only into a previously verified signed newer cache'
    $script:directFailure=$false
    $script:directEnvelope=[pscustomobject]@{payload=$script:remote.Envelope.payload;signature='AA=='}
    $script:progressStates.Clear()
    $invalidManifestStage=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($invalidManifestStage -ceq $original.Root -and -not $script:progressStates.Contains('ready') -and $script:progressStates.Contains('unavailable')) 'invalid signed metadata cannot authorize a cached restart'
    $script:directEnvelope=$null
    Reset-Cache
    Activate-Fixture $v12
    $script:runningBundle=$original.Root
    $script:corruptDownload=$true
    $script:progressStates.Clear()
    $rejectedStage=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($rejectedStage -ceq $original.Root -and -not $script:progressStates.Contains('ready') -and $script:progressStates.Contains('unavailable')) 'bad signed-package hash never becomes ready or replaces running app'
    $script:corruptDownload=$false; $script:directFailure=$true; $script:progressStates.Clear()
    $offlineStage=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($offlineStage -ceq $original.Root -and -not $script:progressStates.Contains('ready') -and $script:progressStates.Contains('unavailable')) 'offline runtime without verified newer cache never requests restart'
    $script:directFailure=$false; Activate-Fixture $original; $script:progressStates.Clear()
    $upToDate=Get-CompanyLaunchBundle -InstallRoot $original.Root -StageOnly -Progress $progress
    Check ($upToDate -ceq $original.Root -and ($script:progressStates -join ',') -ceq 'checking,idle') 'up-to-date runtime check avoids expensive cached-tree scan and restart'
    $badManifest=Read-CompanyJson (Join-CompanyPath $v12.Root 'PACKAGE-MANIFEST.json')
    $badManifest.version='1.9.0'
    Write-CompanyJson (Join-CompanyPath $v12.Root 'PACKAGE-MANIFEST.json') $badManifest
    Reject { Assert-CompanyBundle $v12.Root $v12.Payload $script:publicXml } 'real-shaped manifest version matches signed payload'
    Write-Output ('PASS: '+$script:assertions+' deterministic offline assertions on PowerShell '+$PSVersionTable.PSVersion)
} finally {
    $env:LOCALAPPDATA=$savedLocalAppData
    $script:privateKey.Dispose()
    [CompanyUpdater.IO]::DeleteStage($script:fixture)
}
