#requires -Version 5.1
[CmdletBinding()]
param([switch]$PrepareOnly, [string]$PythonPath)
$ErrorActionPreference = 'Stop'
try {
    foreach ($module in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security')) {
        Import-Module (Join-Path $PSHOME ('Modules\' + $module + '\' + $module + '.psd1')) -ErrorAction Stop
    }
    . (Join-Path $PSScriptRoot 'Company-ProfileRepair.ps1')
    if (-not $PythonPath) {
        $bundled = Join-Path $PSScriptRoot 'primary-runtime\dependencies\python\python.exe'
        if ([IO.File]::Exists($bundled)) { $PythonPath = $bundled }
        else { $PythonPath = (Get-Command python.exe -ErrorAction Stop).Source }
    }
    $personalHome = [Environment]::GetFolderPath('UserProfile')
    $config = Join-Path $personalHome '.codex\config.toml'
    if (-not [IO.File]::Exists($config)) { throw 'The installed app configuration was not found. Use START-CHATGPT.cmd for the portable Cube-GPT build.' }
    $repair = Update-CompanyProfileConfig -ConfigPath $config -PythonPath $PythonPath
    if ($PrepareOnly) {
        Write-Host 'Installed app configuration checked. Existing credentials and preferences are preserved.'
        return
    }
    $package = Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1
    if (-not $package) { throw 'The installed ChatGPT app was not found. Use START-CHATGPT.cmd for the portable Cube-GPT build.' }
    $app = Join-Path $package.InstallLocation 'app\ChatGPT.exe'
    $engine = Join-Path $package.InstallLocation 'app\resources\codex.exe'
    if (-not [IO.File]::Exists($app) -or -not [IO.File]::Exists($engine)) { throw 'The installed app files are incomplete.' }
    $running = @(Get-Process -Name ChatGPT -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $app })
    if ($running.Count -gt 0) { throw 'Close ChatGPT completely, then run START-REPAIRED-CHATGPT.cmd again. The running app cannot load the repair until restarted.' }
    $env:COMPANY_REAL_CODEX = $engine
    $env:CODEX_CLI_PATH = Join-Path $PSScriptRoot 'company-cli.exe'
    $env:COMPANY_COMPACTION_STATE_DIR = Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-InstalledRepair\Compaction'
    foreach ($name in @('CODEX_APP_SERVER_URL','CODEX_APP_SERVER_WS_URL','CODEX_WINDOWS_REGISTERED_CORE','CODEX_INTERNAL_ORIGINATOR_OVERRIDE','CODEX_THREAD_ID','CODEX_TURN_ID','BROWSER_USE_ACCESS_PIPE_PATH','SKY_CUA_NATIVE_PIPE_DIRECTORY')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    # Keep the installed app's actual HOME and profile. No chats or keys are copied.
    Start-Process -FilePath $app -WorkingDirectory $personalHome | Out-Null
    Write-Host 'Started Cube-GPT with the installed app and compaction repair.'
} catch {
    Write-Host ('Could not start Cube-GPT with the installed app: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
