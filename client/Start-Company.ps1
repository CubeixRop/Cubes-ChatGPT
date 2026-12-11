param(
    [switch]$ResetApiKey,
    [switch]$ImportLegacyKey,
    [switch]$CheckUpdates,
    [switch]$SkipUpdate,
    [string]$CompanyDataDirectory
)

$ErrorActionPreference = 'Stop'

# A launcher started by another app can inherit PowerShell 7 module directories.
# Resolve the Windows PowerShell modules explicitly without changing the app's
# PSModulePath or selecting an incompatible module through automatic discovery.
try {
    foreach ($moduleName in @('Microsoft.PowerShell.Management', 'Microsoft.PowerShell.Utility', 'Microsoft.PowerShell.Security', 'CimCmdlets')) {
        $modulePath = [IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))
        Import-Module -Name $modulePath -ErrorAction Stop
    }
} catch {
    Write-Host 'Could not start Cube-GPT: The Windows PowerShell system modules could not be loaded.' -ForegroundColor Red
    exit 1
}

# Windows PowerShell 5.1's File.Exists/Get-Item can reject valid paths over 260
# characters in downloaded version folders. Read attributes through Win32 instead.
if (-not ('CompanyLauncherFile' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
public static class CompanyLauncherFile {
    [StructLayout(LayoutKind.Sequential)]
    private struct FileData {
        public uint Attributes;
        public uint CreationTimeLow;
        public uint CreationTimeHigh;
        public uint LastAccessTimeLow;
        public uint LastAccessTimeHigh;
        public uint LastWriteTimeLow;
        public uint LastWriteTimeHigh;
        public uint SizeHigh;
        public uint SizeLow;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    private static extern bool GetFileAttributesExW(string path, int level, out FileData data);
    public static long Length(string fullPath) {
        var extended = fullPath.StartsWith(@"\\?\") ? fullPath :
            (fullPath.StartsWith(@"\\") ? @"\\?\UNC\" + fullPath.Substring(2) : @"\\?\" + fullPath);
        FileData data;
        if (!GetFileAttributesExW(extended, 0, out data)) {
            var code = Marshal.GetLastWin32Error();
            if (code == 2 || code == 3) return -1;
            throw new Win32Exception(code);
        }
        if ((data.Attributes & 0x10) != 0) return -1;
        return ((long)data.SizeHigh << 32) | data.SizeLow;
    }
}
'@
}

function Get-NormalizedPath([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd('\')
}

function Get-CompanyProcessProfile([string]$CommandLine) {
    if ([string]::IsNullOrWhiteSpace($CommandLine)) { return $null }
    $match = [regex]::Match($CommandLine, '(?i)(?:^|\s)--user-data-dir(?:=|\s+)(?:"([^"]+)"|([^\s"]+))(?=\s|$)')
    if (-not $match.Success) { return $null }
    $value = $match.Groups[1].Value
    if (-not $value) { $value = $match.Groups[2].Value }
    try { return Get-NormalizedPath $value }
    catch { return $null }
}

function Test-CompanyChildProcess([string]$CommandLine) {
    return [regex]::IsMatch([string]$CommandLine, '(?i)(?:^|\s)--type(?:=|\s|$)')
}

function Get-CompanyRunningMainProcess([string]$ProfilePath) {
    if (-not (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue)) { return $null }
    $targetProfile = Get-NormalizedPath $ProfilePath
    $processes = Get-CimInstance -ClassName Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction Stop
    foreach ($process in $processes) {
        if (-not $process.ExecutablePath -or (Test-CompanyChildProcess $process.CommandLine)) { continue }
        if ([IO.Path]::GetFileName([string]$process.ExecutablePath) -ine 'ChatGPT.exe') { continue }
        $activeProfile = Get-CompanyProcessProfile $process.CommandLine
        if ($activeProfile -and $activeProfile -ieq $targetProfile) { return $process }
    }
    return $null
}

function Open-CompanyRunningApp([string]$ProfilePath, [bool]$ResetApiKey = $false, [bool]$CheckUpdates = $false, [bool]$ImportLegacyKey = $false) {
    # Ordinary launches should ask Electron's existing instance to show its window.
    # Credential changes and forced updates still require a closed company app.
    if ($ResetApiKey -or $ImportLegacyKey -or $CheckUpdates) { return $false }
    $running = Get-CompanyRunningMainProcess $ProfilePath
    if ($null -eq $running) { return $false }
    Start-Process -FilePath $running.ExecutablePath -ArgumentList ('--user-data-dir="' + $ProfilePath + '"') -WorkingDirectory ([IO.Path]::GetDirectoryName([string]$running.ExecutablePath)) | Out-Null
    return $true
}

function Assert-CompanyClosed([string]$AppPath, [string]$ProfilePath) {
    if (-not (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue)) { return }
    $processes = Get-CimInstance -ClassName Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction Stop
    foreach ($process in $processes) {
        if (Test-CompanyChildProcess $process.CommandLine) { continue }
        $sameApp = $process.ExecutablePath -and ((Get-NormalizedPath $process.ExecutablePath) -ieq (Get-NormalizedPath $AppPath))
        $activeProfile = Get-CompanyProcessProfile $process.CommandLine
        $sameProfile = $activeProfile -and ($activeProfile -ieq (Get-NormalizedPath $ProfilePath))
        # A different explicit profile is a separate app instance. If the same
        # executable's profile cannot be identified, keep the conservative guard.
        $unknownProfile = $sameApp -and -not $activeProfile
        if ($sameProfile -or $unknownProfile) {
            throw 'Close Cube-GPT completely, then run this shortcut again.'
        }
    }
}

function Get-BundleManifest([string]$BundleRoot) {
    $manifestPath = Join-Path $BundleRoot 'PACKAGE-MANIFEST.json'
    if (-not [IO.File]::Exists($manifestPath)) { throw 'The package manifest is missing. Extract the entire ZIP again.' }
    try { $manifest = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json }
    catch { throw 'The package manifest could not be read. Extract the entire ZIP again.' }
    if (-not $manifest.files) { throw 'The package manifest has no files. Extract the entire ZIP again.' }
    return $manifest
}

function Assert-RuntimeFiles([string]$RuntimeRoot, $Manifest) {
    $root = (Get-NormalizedPath $RuntimeRoot) + '\'
    $runtimeCount = 0
    foreach ($entry in $Manifest.files) {
        $relative = ([string]$entry.path).Replace('/', '\')
        if (-not $relative.StartsWith('primary-runtime\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        $runtimeCount++
        $relative = $relative.Substring('primary-runtime\'.Length)
        $filePath = Join-Path $RuntimeRoot $relative
        if ($relative.Split('\') -contains '..' -or [IO.Path]::IsPathRooted($relative)) { throw 'The runtime manifest contains an invalid path.' }
        if (-not $filePath.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { throw 'The runtime manifest contains an invalid path.' }
        $fileLength = [CompanyLauncherFile]::Length($filePath)
        if ($fileLength -lt 0) { throw ('A bundled runtime file is missing: ' + $relative + '. Extract the entire ZIP again.') }
        if ($fileLength -ne [long]$entry.bytes) { throw ('A bundled runtime file is incomplete: ' + $relative + '. Extract the entire ZIP again.') }
    }
    if ($runtimeCount -eq 0) { throw 'The package manifest does not include the runtime.' }
    foreach ($required in @('runtime.json', 'dependencies\node\bin\node.exe', 'dependencies\python\python.exe')) {
        if ([CompanyLauncherFile]::Length((Join-Path $RuntimeRoot $required)) -lt 0) { throw ('A required runtime file is missing: ' + $required + '. Extract the entire ZIP again.') }
    }
}

function Assert-ApplicationFiles([string]$BundleRoot, $Manifest) {
    foreach ($required in @('app/ChatGPT.exe', 'app/resources/app.asar', 'app/resources/codex.exe', 'company-cli.exe', 'company-broker.exe', 'compaction-settings.json', 'company-config.toml', 'Company-ProfileRepair.ps1')) {
        $filePath = Join-Path $BundleRoot $required.Replace('/', '\')
        $fileLength = [CompanyLauncherFile]::Length($filePath)
        if ($fileLength -lt 0) { throw ('A required application file is missing: ' + $required + '. Extract the entire ZIP again.') }
        $entries = @($Manifest.files | Where-Object { ([string]$_.path).Replace('\', '/') -ieq $required })
        if ($entries.Count -ne 1 -or $fileLength -ne [long]$entries[0].bytes) { throw ('A required application file is incomplete: ' + $required + '. Extract the entire ZIP again.') }
    }
}

function Get-RuntimeLinkTarget($Item) {
    $target = [string](@($Item.Target)[0])
    if ([string]::IsNullOrWhiteSpace($target)) { return '' }
    if ($target.StartsWith('\??\')) { $target = $target.Substring(4) }
    return Get-NormalizedPath $target
}

function Initialize-CompanyRuntime([string]$RuntimeRoot, [string]$RuntimeLink, [string]$AppPath, [string]$ProfilePath, $Manifest) {
    $existing = Get-Item -LiteralPath $RuntimeLink -Force -ErrorAction SilentlyContinue
    if ($existing -and -not $existing.PSIsContainer) { throw 'The Cube-GPT runtime location is occupied by a file.' }
    $isLink = $existing -and (($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)
    Assert-CompanyClosed $AppPath $ProfilePath
    if ($isLink) {
        # Delete only the junction itself. Never recurse through its target.
        [IO.Directory]::Delete($RuntimeLink)
    }
    # The bundled Artifact Session daemon's ESM entry guard compares its real path
    # with argv[1]. A junction makes that comparison fail and exits silently before
    # readiness. Keep a real runtime directory and repair partial copies each launch.
    Write-Host 'Preparing the bundled runtime for this Windows account...'
    & robocopy.exe $RuntimeRoot $RuntimeLink /E /XJ /R:1 /W:1 /COPY:DAT /DCOPY:DAT /NFL /NDL /NJH /NJS /NP | Out-Null
    $copyExit = $LASTEXITCODE
    if ($copyExit -ge 8) { throw 'Could not prepare the Cube-GPT runtime. Close the app and try again.' }
    Assert-RuntimeFiles $RuntimeLink $Manifest
}

# Session capabilities are local-only; upstream credentials never enter argv.
function Invoke-CompanyBrokerAdmin($Session, $Payload) {
    $uri = [uri]$Session.adminUrl
    if ($uri.Scheme -cne 'http' -or $uri.Host -cne '127.0.0.1' -or $uri.AbsolutePath -cne '/admin' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) {
        throw 'The local API key manager returned an invalid address.'
    }
    $request = [Net.HttpWebRequest]::Create($uri)
    $request.Method = 'POST'; $request.AllowAutoRedirect = $false; $request.Proxy = $null
    $request.Timeout = 10000; $request.ReadWriteTimeout = 10000
    $request.ContentType = 'application/json'
    $request.Headers['Authorization'] = 'Bearer ' + [string]$Session.token
    $bytes = [Text.Encoding]::UTF8.GetBytes(($Payload | ConvertTo-Json -Compress))
    $response = $null; $stream = $null
    try {
        $request.ContentLength = $bytes.Length
        $stream = $request.GetRequestStream(); $stream.Write($bytes, 0, $bytes.Length); $stream.Dispose(); $stream = $null
        $response = $request.GetResponse()
        if ([int]$response.StatusCode -ne 200) { throw 'The local API key manager did not accept the operation.' }
    } finally {
        if ($stream) { $stream.Dispose() }
        if ($response) { $response.Dispose() }
        [Array]::Clear($bytes, 0, $bytes.Length)
        $request.Headers.Remove('Authorization'); $request.Abort()
    }
}

function Start-CompanyBroker([string]$BundleRoot, [string]$CompanyData, $ProviderInfo, [bool]$ImportLegacy) {
    $brokerExe = Join-Path $BundleRoot 'company-broker.exe'
    if (-not [IO.File]::Exists($brokerExe)) { throw 'The local API key manager is missing. Extract the entire ZIP again.' }
    $sessionPath = Join-Path $CompanyData 'broker-session.json'
    if ([IO.File]::Exists($sessionPath)) {
        $item = Get-Item -LiteralPath $sessionPath -Force
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or $item.Length -gt 16384) { throw 'The local API key manager session path is invalid.' }
        # This function is called only after the company app has been confirmed
        # closed. A leftover broker from the prior build must not hold old code.
        try {
            $oldSession = [IO.File]::ReadAllText($sessionPath) | ConvertFrom-Json
            $old = Get-Process -Id ([int]$oldSession.pid) -ErrorAction Stop
            if ($old.ProcessName -cne 'company-broker') { throw 'Unexpected local API key manager process.' }
            Invoke-CompanyBrokerAdmin $oldSession @{ op = 'shutdown' }
            [void]$old.WaitForExit(5000)
            if (-not $old.HasExited) { throw 'The previous local API key manager is still closing.' }
        } catch {
            if ($old -and -not $old.HasExited) { throw 'The previous local API key manager could not be closed safely.' }
        } finally { $oldSession = $null; $old = $null }
    }
    if ([string]::IsNullOrWhiteSpace([string]$ProviderInfo.DefaultModel) -or [regex]::IsMatch([string]$ProviderInfo.DefaultModel, '["\x00-\x1f]')) { throw 'The configured default model is invalid.' }
    $arguments = @('--profile', ('"' + $CompanyData + '"'), '--provider', ('"' + $ProviderInfo.BaseUrl + '"'), '--model', ('"' + $ProviderInfo.DefaultModel + '"'), '--session', ('"' + $sessionPath + '"'), '--owner-pid', [string]$PID)
    if ($ImportLegacy) { $arguments += '--import-legacy' }
    $broker = Start-Process -FilePath $brokerExe -ArgumentList $arguments -WindowStyle Hidden -PassThru
    $session = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    while ([DateTime]::UtcNow -lt $deadline) {
        if ($broker.HasExited) { throw 'The local API key manager could not start. Check access to local application data.' }
        if ([IO.File]::Exists($sessionPath)) {
            try {
                $candidate = [IO.File]::ReadAllText($sessionPath) | ConvertFrom-Json
                if ([int]$candidate.pid -eq $broker.Id -and ([string]$candidate.token).Length -ge 32) { $session = $candidate; break }
            } catch { }
        }
        Start-Sleep -Milliseconds 100
    }
    if (-not $session) { try { $broker.Kill() } catch { }; throw 'The local API key manager did not become ready.' }
    $env:CUBE_GPT_BROKER_SESSION = $sessionPath
    $env:CUBE_GPT_PROVIDER_ID = [string]$ProviderInfo.ProviderId
    $env:OPENAI_API_KEY = [string]$session.token
    return $session
}

function Test-ApiKey($SecureKey) {
    if ($null -eq $SecureKey -or $SecureKey.Length -eq 0) { return $false }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureKey)
    try {
        $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        return (-not [string]::IsNullOrWhiteSpace($plainKey) -and -not [regex]::IsMatch($plainKey, '\s'))
    } finally {
        $plainKey = $null
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

function Write-EncryptedApiKey([string]$KeyPath, $SecureKey) {
    $temporary = $KeyPath + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    try {
        $encrypted = ConvertFrom-SecureString -SecureString $SecureKey
        [IO.File]::WriteAllText($temporary, $encrypted, (New-Object Text.UTF8Encoding($false)))
        if ([IO.File]::Exists($KeyPath)) { [IO.File]::Replace($temporary, $KeyPath, [Management.Automation.Language.NullString]::Value) }
        else { [IO.File]::Move($temporary, $KeyPath) }
    } catch { throw 'The API key could not be saved securely for this Windows account.' }
    finally {
        $encrypted = $null
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
}

function Read-CompanyApiKey([string]$KeyPath, [bool]$Reset) {
    $secureKey = $null
    if (-not $Reset -and [IO.File]::Exists($KeyPath)) {
        try {
            # Older launchers wrote a trailing newline; DPAPI parsing needs it removed.
            $encrypted = [IO.File]::ReadAllText($KeyPath).Trim()
            $secureKey = ConvertTo-SecureString -String $encrypted
            if (-not (Test-ApiKey $secureKey)) { $secureKey.Dispose(); $secureKey = $null }
        } catch { $secureKey = $null }
        finally { $encrypted = $null }
    }
    if (-not $Reset -and $null -eq $secureKey -and $env:OPENAI_API_KEY) {
        $secureKey = ConvertTo-SecureString -String $env:OPENAI_API_KEY -AsPlainText -Force
        if (-not (Test-ApiKey $secureKey)) { $secureKey.Dispose(); $secureKey = $null }
    }
    if ($null -eq $secureKey) {
        Write-Host 'Enter your Cube-GPT provider API key. It is saved encrypted for this Windows account.'
        $secureKey = Read-Host 'API key' -AsSecureString
        if (-not (Test-ApiKey $secureKey)) {
            if ($secureKey) { $secureKey.Dispose() }
            throw 'Enter a nonempty API key with no spaces or line breaks. The saved key has not been changed.'
        }
        Write-EncryptedApiKey $KeyPath $secureKey
    }
    return $secureKey
}

try {
    $bundle = $PSScriptRoot
    $companyData = Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-Xingchi'
    if ($CompanyDataDirectory) {
        if (-not [IO.Path]::IsPathRooted($CompanyDataDirectory)) { throw 'The explicit company data directory must be an absolute path.' }
        $companyData = [IO.Path]::GetFullPath($CompanyDataDirectory).TrimEnd('\')
        if ($companyData -ieq [IO.Path]::GetPathRoot($companyData).TrimEnd('\')) { throw 'The company data directory cannot be a drive root.' }
    }
    $electronProfile = Join-Path $companyData 'Profile'
    $app = Join-Path $bundle 'app\ChatGPT.exe'
    $runtime = Join-Path $bundle 'primary-runtime'
    $Host.UI.RawUI.WindowTitle = 'Start Cube-GPT'

    if (Open-CompanyRunningApp -ProfilePath $electronProfile -ResetApiKey ([bool]$ResetApiKey) -CheckUpdates ([bool]$CheckUpdates) -ImportLegacyKey ([bool]$ImportLegacyKey)) { exit 0 }

    # A reset or update must not race a running app that still holds the old key/runtime.
    if ($ResetApiKey -or $ImportLegacyKey -or $CheckUpdates) { Assert-CompanyClosed $app $electronProfile }
    if (-not $SkipUpdate -and [IO.File]::Exists((Join-Path $bundle 'Company-Update.ps1'))) {
        $selected = $bundle
        try {
            . (Join-Path $bundle 'Company-Update.ps1')
            $candidate = Get-CompanyLaunchBundle -InstallRoot $PSScriptRoot -Force:$CheckUpdates
            if ($candidate -and [IO.Directory]::Exists([string]$candidate)) { $selected = [string]$candidate }
        } catch { Write-Host 'Updates could not be checked. Starting the current version.' }
        if ((Get-NormalizedPath $selected) -ine (Get-NormalizedPath $bundle)) {
            Assert-CompanyClosed $app $electronProfile
            $launchArgs = @('-NoLogo', '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File', (Join-Path $selected 'Start-Company.ps1'), '-SkipUpdate')
            if ($ResetApiKey) { $launchArgs += '-ResetApiKey' }
            if ($ImportLegacyKey) { $launchArgs += '-ImportLegacyKey' }
            if ($CompanyDataDirectory) { $launchArgs += @('-CompanyDataDirectory', $companyData) }
            & powershell.exe @launchArgs
            exit $LASTEXITCODE
        }
    }

    $manifest = Get-BundleManifest $bundle
    Assert-ApplicationFiles $bundle $manifest
    Assert-RuntimeFiles $runtime $manifest
    $isolatedHome = Join-Path $companyData 'Home'
    $codexHome = Join-Path $isolatedHome '.codex'
    $runtimeParent = Join-Path $isolatedHome '.cache\codex-runtimes'
    foreach ($dir in @($companyData, $isolatedHome, $codexHome, $electronProfile, $runtimeParent)) { [IO.Directory]::CreateDirectory($dir) | Out-Null }
    $runtimeLink = Join-Path $runtimeParent 'codex-primary-runtime'
    Assert-CompanyClosed $app $electronProfile
    $config = Join-Path $codexHome 'config.toml'
    if (-not [IO.File]::Exists($config)) { Copy-Item -LiteralPath (Join-Path $bundle 'company-config.toml') -Destination $config }
    . (Join-Path $bundle 'Company-ProfileRepair.ps1')
    $validatorPython = Join-Path $runtime 'dependencies\python\python.exe'
    $migration = Update-CompanyProfileConfig -ConfigPath $config -PythonPath $validatorPython -ManagedAuth
    if ($migration.Changed) { Write-Host 'Updated the Cube-GPT connection settings. Your previous configuration was saved encrypted for this Windows account.' }
    $providerInfo = Get-CompanyProfileProvider -ConfigPath $config -PythonPath $validatorPython
    foreach ($name in @('CUBE_GPT_BROKER_SESSION','CUBE_GPT_PROVIDER_ID')) { [Environment]::SetEnvironmentVariable($name, $null, 'Process') }
    $brokerSession = $null
    $secureKey = $null
    try {
        $managedPool = $providerInfo.BrokerEligible -and $providerInfo.AuthKind -eq 'Environment' -and $providerInfo.EnvKey -ceq 'OPENAI_API_KEY'
        if ($managedPool) {
            $libraryFile = Join-Path $companyData 'api-keys.dpapi'
            $keyFile = Join-Path $companyData 'openai-api-key.dpapi'
            $legacyKeyFile = Join-Path $companyData 'xingchi-key.dpapi'
            # An existing library may intentionally have no enabled keys. Open the
            # app so its model-menu panel can fix that state without a startup gate.
            if ($ResetApiKey -or (-not [IO.File]::Exists($libraryFile) -and -not [IO.File]::Exists($keyFile) -and -not [IO.File]::Exists($legacyKeyFile))) {
                $secureKey = Read-CompanyApiKey $keyFile ([bool]$ResetApiKey)
            }
            $brokerSession = Start-CompanyBroker $bundle $companyData $providerInfo ([bool]($ResetApiKey -or $ImportLegacyKey))
        } elseif ($ResetApiKey -or $ImportLegacyKey) {
            throw 'This profile uses custom authentication. Update its configured provider credentials before starting again.'
        } else {
            Write-Host 'Keeping the custom provider authentication settings. The API key manager is unavailable for this profile.'
        }
    } finally {
        if ($secureKey) { $secureKey.Dispose() }
        if ($providerInfo.SecureKey) { $providerInfo.SecureKey.Dispose() }
    }
    Initialize-CompanyRuntime $runtime $runtimeLink $app $electronProfile $manifest
    foreach ($name in @('CODEX_WINDOWS_REGISTERED_CORE', 'CODEX_APP_SERVER_URL', 'CODEX_APP_SERVER_WS_URL', 'CODEX_INTERNAL_ORIGINATOR_OVERRIDE', 'CODEX_THREAD_ID', 'CODEX_TURN_ID', 'BROWSER_USE_ACCESS_PIPE_PATH', 'SKY_CUA_NATIVE_PIPE_DIRECTORY')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    $env:USERPROFILE = $isolatedHome
    $env:HOME = $isolatedHome
    $env:CODEX_HOME = $codexHome
    $env:CODEX_ELECTRON_USER_DATA_PATH = $electronProfile
    $env:COMPANY_REAL_CODEX = Join-Path $bundle 'app\resources\codex.exe'
    $env:CODEX_CLI_PATH = Join-Path $bundle 'company-cli.exe'
    $env:COMPANY_COMPACTION_STATE_DIR = Join-Path $companyData 'Compaction'
    $runtimeBins = @('dependencies\node\bin', 'dependencies\python', 'dependencies\python\Scripts', 'dependencies\native\git\cmd', 'dependencies\native\powershell', 'dependencies\native\poppler\Library\bin', 'dependencies\native\tectonic') | ForEach-Object { Join-Path $runtime $_ }
    $env:PATH = ($runtimeBins -join ';') + ';' + $env:PATH
    $appProcess = Start-Process -FilePath $app -ArgumentList ('--user-data-dir="' + $electronProfile + '"') -WorkingDirectory $bundle -PassThru
    if ($brokerSession) { Invoke-CompanyBrokerAdmin $brokerSession @{ op = 'owner'; pid = $appProcess.Id } }
    exit 0
} catch {
    Write-Host ('Could not start Cube-GPT: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    $brokerSession = $null
    foreach ($name in @('OPENAI_API_KEY','CUBE_GPT_BROKER_SESSION','CUBE_GPT_PROVIDER_ID')) { [Environment]::SetEnvironmentVariable($name, $null, 'Process') }
}
