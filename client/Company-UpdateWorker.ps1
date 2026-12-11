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
function Publish-State([string]$State, [string]$Version) {
    [Console]::Out.WriteLine((ConvertTo-Json @{state=$State;version=$Version} -Compress))
    [Console]::Out.Flush()
}
try {
    $root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')
    if ($root -ine [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')) { throw 'Wrong update root' }
    $companyData = [IO.Path]::GetFullPath($CompanyDataDirectory).TrimEnd('\')
    $owner = Get-Process -Id $AppProcessId -ErrorAction Stop
    if ($owner.Path -ine [IO.Path]::Combine($root,'app\ChatGPT.exe')) { throw 'Wrong app owner' }
    $ownerStarted = $owner.StartTime.ToUniversalTime().Ticks
    . (Join-Path $root 'Company-Update.ps1')
    Initialize-CompanyUpdater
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
    Publish-State 'ready' $after.version
    # Electron performs its normal quit path. Never kill unrelated processes or
    # force a restart when a quit handler refuses to close the app.
    $deadline = [DateTime]::UtcNow.AddMinutes(5)
    while ([DateTime]::UtcNow -lt $deadline) {
        $current = Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue
        if (-not $current -or $current.StartTime.ToUniversalTime().Ticks -ne $ownerStarted) { break }
        Start-Sleep -Milliseconds 250
    }
    $current = Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue
    if ($current -and $current.StartTime.ToUniversalTime().Ticks -eq $ownerStarted) { exit 1 }
    Start-Sleep -Milliseconds 1000
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    & $powershell -NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File (Join-Path $candidate 'Start-Company.ps1') -SkipUpdate -CompanyDataDirectory $companyData | Out-Null
    exit $LASTEXITCODE
} catch {
    Publish-State 'unavailable' $null
    exit 1
}
