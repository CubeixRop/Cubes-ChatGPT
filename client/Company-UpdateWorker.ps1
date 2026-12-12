# Fixed native-app helper. No renderer-supplied commands, URLs or target paths.
param(
    [Parameter(Mandatory=$true)][string]$InstallRoot,
    [Parameter(Mandatory=$true)][string]$CompanyDataDirectory,
    [Parameter(Mandatory=$true)][int]$AppProcessId
)
$ErrorActionPreference = 'Stop'
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
function Publish-State([string]$State, [string]$Version, [string]$Nonce) {
    $value = @{state=$State;version=$Version}
    if ($Nonce) { $value.nonce=$Nonce }
    [Console]::Out.WriteLine((ConvertTo-Json $value -Compress))
    [Console]::Out.Flush()
}
try {
    $root = [IO.Path]::GetFullPath($InstallRoot)
    $scriptRoot = [IO.Path]::GetFullPath($PSScriptRoot)
    if ($root.TrimEnd('\') -ine $scriptRoot.TrimEnd('\')) { throw 'Wrong update root' }
    $companyData = [IO.Path]::GetFullPath($CompanyDataDirectory)
    $owner = Get-Process -Id $AppProcessId -ErrorAction Stop
    if ($owner.Path -ine [IO.Path]::Combine($root,'app\ChatGPT.exe')) { throw 'Wrong app owner' }
    $ownerStarted = $owner.StartTime.ToUniversalTime().Ticks
    . (Join-Path $root 'Company-Update.ps1')
    Initialize-CompanyUpdater
    [CompanyUpdater.Control]::Start()
    [CompanyUpdater.IO]::AssertPlainParents($companyData)
    if (-not [IO.Directory]::Exists((Join-Path $companyData 'Profile'))) { throw 'Missing company profile' }
    $before = Read-CompanySettings $root
    $script:readyVersion = $null
    $candidate = Get-CompanyLaunchBundle -InstallRoot $root -Force -StageOnly -Progress {
        param($state,$version)
        # A callback cannot authorize restart. Only the completed, authenticated
        # result below may emit ready with a matching newer version.
        if ($state -eq 'ready') { $script:readyVersion=$version }
        else { Publish-State $state $version }
    }
    if (-not $script:readyVersion -or $candidate -ieq $root) { exit 0 }
    $after = Read-CompanySettings $candidate
    if ($after.version -cne $script:readyVersion -or
        (ConvertTo-CompanyVersion $after.version) -le (ConvertTo-CompanyVersion $before.version)) { throw 'Update result mismatch' }
    $nonce = [Guid]::NewGuid().ToString('N')
    [CompanyUpdater.Control]::Arm($nonce)
    Publish-State 'ready' $after.version $nonce
    # Electron performs its normal quit path. Never kill unrelated processes or
    # force a restart when a quit handler refuses to close the app.
    # A valid vendor shutdown may drain services for longer than 30 seconds.
    # Stay attached to its private control pipe until final quit acknowledges,
    # cancellation/EOF revokes permission, or the exact owner disappears.
    $ownerGoneDeadline = $null
    while ($true) {
        [CompanyUpdater.Control]::ThrowIfCancelled()
        $current = Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue
        if (-not $current -or $current.StartTime.ToUniversalTime().Ticks -ne $ownerStarted) {
            if ([CompanyUpdater.Control]::Acknowledged) { break }
            # Allow the control reader to drain a final acknowledgement already
            # in transit. EOF without it cancels; never wait on a reused PID.
            if (-not $ownerGoneDeadline) { $ownerGoneDeadline = [DateTime]::UtcNow.AddSeconds(30) }
            if ([DateTime]::UtcNow -ge $ownerGoneDeadline) { exit 1 }
        }
        Start-Sleep -Milliseconds 250
    }
    $current = Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue
    [CompanyUpdater.Control]::ThrowIfCancelled()
    if (-not [CompanyUpdater.Control]::Acknowledged -or ($current -and $current.StartTime.ToUniversalTime().Ticks -eq $ownerStarted)) { exit 1 }
    Start-Sleep -Milliseconds 1000
    [CompanyUpdater.Control]::ThrowIfCancelled()
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    & $powershell -NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File (Join-Path $candidate 'Start-Company.ps1') -SkipUpdate -CompanyDataDirectory $companyData | Out-Null
    exit $LASTEXITCODE
} catch {
    try { Publish-State 'unavailable' $null } catch { }
    if (('CompanyUpdater.Control' -as [type]) -and [CompanyUpdater.Control]::Cancelled) { exit 0 }
    exit 1
}
