param(
    [switch]$ResetApiKey,
    [switch]$ImportLegacyKey,
    [switch]$CheckUpdates,
    [switch]$SkipUpdate,
    [switch]$RepairXingchiProvider,
    [switch]$DirectLaunchBootstrap,
    [int]$OwnerProcessId = 0,
    [string]$CompanyDataDirectory
)

$ErrorActionPreference = 'Stop'

# Older update helpers deliberately forward a small public-download environment.
# Restore this standard Windows variable before native components expand cache
# paths; otherwise Windows creates a literal %SystemDrive% directory in the app.
if ([string]::IsNullOrWhiteSpace($env:SystemDrive)) {
    $env:SystemDrive = [IO.Path]::GetPathRoot([Environment]::SystemDirectory).TrimEnd('\')
}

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

function Write-CompanyBootstrap($Value) {
    # spawnSync decodes UTF-8. Windows PowerShell's Console.Out can otherwise
    # serialize non-ASCII profile paths through the inherited console code page.
    $json = ConvertTo-Json -InputObject $Value -Compress
    $bytes = (New-Object Text.UTF8Encoding($false)).GetBytes($json + [Environment]::NewLine)
    $output = [Console]::OpenStandardOutput()
    $output.Write($bytes, 0, $bytes.Length)
    $output.Flush()
}

function Update-CompanyAppShortcut([string]$ShortcutPath, [string]$BundleRoot, [string]$ProfilePath) {
    $shell = $null; $link = $null
    try {
        # Only migrate an existing company app shortcut. A missing or unrelated
        # desktop entry is the user's choice, and must not be recreated here.
        if (-not [IO.File]::Exists($ShortcutPath)) { return }
        foreach ($path in @($ShortcutPath, $BundleRoot)) {
            for ($parent = [IO.Path]::GetFullPath($path); $parent; $parent = [IO.Path]::GetDirectoryName($parent)) {
                if (([IO.File]::Exists($parent) -or [IO.Directory]::Exists($parent)) -and
                    (([IO.File]::GetAttributes($parent) -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { return }
            }
        }
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($ShortcutPath)
        $app = Join-Path $BundleRoot 'app\ChatGPT.exe'
        $arguments = '--user-data-dir="' + $ProfilePath + '"'
        if ((Get-NormalizedPath $link.TargetPath) -ieq (Get-NormalizedPath $app) -and $link.Arguments -ceq $arguments) { return }
        if (-not ([string]$link.TargetPath).EndsWith('\app\ChatGPT.exe', [StringComparison]::OrdinalIgnoreCase)) { return }
        if ($link.Arguments -and $link.Arguments -cne $arguments) { return }
        if ($link.Description -cne 'Open Cube-GPT' -or
            (Get-NormalizedPath $link.WorkingDirectory) -ine (Get-NormalizedPath ([IO.Path]::GetDirectoryName([string]$link.TargetPath)))) { return }
        $oldBundle = [IO.Path]::GetDirectoryName([IO.Path]::GetDirectoryName([string]$link.TargetPath))
        $localRoot = [regex]::Escape((Get-NormalizedPath $env:LOCALAPPDATA))
        $launcherStore = '^' + $localRoot + '\\Cube-GPT\\App\\[0-9]+(?:\.[0-9]+){2,3}\\ChatGPT-Company$'
        $updateStore = '^' + $localRoot + '\\ChatGPT-Company-Xingchi\\Updates\\[a-f0-9]{16}\\versions\\[0-9]+(?:\.[0-9]+){2,3}$'
        if ($oldBundle -notmatch $launcherStore -and $oldBundle -notmatch $updateStore) { return }
        for ($parent = $oldBundle; $parent; $parent = [IO.Path]::GetDirectoryName($parent)) {
            if (([IO.File]::GetAttributes($parent) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { return }
        }
        $oldManifest = Get-BundleManifest $oldBundle
        $newManifest = Get-BundleManifest $BundleRoot
        if ([version]$oldManifest.version -gt [version]$newManifest.version) { return }
        $oldKey = [IO.File]::ReadAllText((Join-Path $oldBundle 'release-public-key.xml'))
        $newKey = [IO.File]::ReadAllText((Join-Path $BundleRoot 'release-public-key.xml'))
        if ($oldKey -cne $newKey) { return }
        $link.TargetPath = $app
        $link.Arguments = $arguments
        $link.WorkingDirectory = [IO.Path]::GetDirectoryName($app)
        $link.IconLocation = $app + ',0'
        $link.Save()
    } catch {
        # Shortcut policy or an obsolete/missing original package cannot block
        # the verified replacement. The app's own cached handoff still applies.
    } finally {
        if ($link) { [Runtime.InteropServices.Marshal]::FinalReleaseComObject($link) | Out-Null }
        if ($shell) { [Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) | Out-Null }
    }
}

function Get-CompanyProcessProfile([string]$CommandLine) {
    if ([string]::IsNullOrWhiteSpace($CommandLine)) { return $null }
    $match = [regex]::Match($CommandLine, '(?i)(?:^|\s)(?:"--user-data-dir=([^"]+)"|--user-data-dir(?:=|\s+)(?:"([^"]+)"|([^\s"]+)))(?=\s|$)')
    if (-not $match.Success) { return $null }
    $value = $match.Groups[1].Value
    if (-not $value) { $value = $match.Groups[2].Value }
    if (-not $value) { $value = $match.Groups[3].Value }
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

function Open-CompanyRunningApp([string]$ProfilePath, [bool]$ResetApiKey = $false, [bool]$CheckUpdates = $false, [bool]$ImportLegacyKey = $false, [bool]$RepairXingchiProvider = $false) {
    # Ordinary launches should ask Electron's existing instance to show its window.
    # Credential changes and forced updates still require a closed company app.
    if ($ResetApiKey -or $ImportLegacyKey -or $CheckUpdates -or $RepairXingchiProvider) { return $false }
    $running = Get-CompanyRunningMainProcess $ProfilePath
    if ($null -eq $running) { return $false }
    $previousCompanyData = $env:CUBE_GPT_COMPANY_DATA
    try {
        $env:CUBE_GPT_COMPANY_DATA = [IO.Path]::GetDirectoryName((Get-NormalizedPath $ProfilePath))
        Start-Process -FilePath $running.ExecutablePath -ArgumentList ('--user-data-dir="' + $ProfilePath + '"') -WorkingDirectory ([IO.Path]::GetDirectoryName([string]$running.ExecutablePath)) | Out-Null
    } finally { [Environment]::SetEnvironmentVariable('CUBE_GPT_COMPANY_DATA', $previousCompanyData, 'Process') }
    return $true
}

function Assert-CompanyClosed([string]$AppPath, [string]$ProfilePath) {
    if (-not (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue)) { return }
    $processes = Get-CimInstance -ClassName Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction Stop
    foreach ($process in $processes) {
        if (Test-CompanyChildProcess $process.CommandLine) { continue }
        if ($script:DirectLaunchBootstrap -and $OwnerProcessId -gt 0 -and [int]$process.ProcessId -eq $OwnerProcessId) {
            if (-not $process.ExecutablePath -or ((Get-NormalizedPath $process.ExecutablePath) -ine (Get-NormalizedPath $AppPath))) {
                throw 'The direct-start owner process does not match the packaged app.'
            }
            continue
        }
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
    if ($manifest.schema -ne 1 -or $manifest.package -cne 'ChatGPT-Company' -or
        $manifest.version -notmatch '^(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2,3}$' -or
        -not $manifest.files -or $manifest.files.Count -gt 50000) {
        throw 'The package manifest has an invalid header or inventory. Extract the entire ZIP again.'
    }
    # Keep full verification on direct startup. Bounded read concurrency helps
    # cold disks without creating one PowerShell object pipeline for each file.
    if (-not ('CubeBundleInventory' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Threading.Tasks;
public sealed class CubeBundleInventory {
    private readonly Dictionary<string, Tuple<long, string>> rows =
        new Dictionary<string, Tuple<long, string>>(StringComparer.OrdinalIgnoreCase);
    public void Add(string name, long bytes, string hash) {
        if (rows.ContainsKey(name)) throw new InvalidDataException("The package manifest contains duplicate file paths.");
        rows.Add(name, Tuple.Create(bytes, hash));
    }
    public void Verify(string folder) {
        string root = Path.GetFullPath(folder).TrimEnd('\\') + "\\";
        if (!root.StartsWith(@"\\?\")) root = root.StartsWith(@"\\") ? @"\\?\UNC\" + root.Substring(2) : @"\\?\" + root;
        var pending = new Stack<string>();
        var actual = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        pending.Push(root);
        while (pending.Count != 0) {
            string directory = pending.Pop();
            if ((File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException("The application package contains a linked or redirected path.");
            foreach (string file in Directory.GetFileSystemEntries(directory)) {
                FileAttributes attributes = File.GetAttributes(file);
                if ((attributes & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("The application package contains a linked or redirected path.");
                if ((attributes & FileAttributes.Directory) != 0) { pending.Push(file); continue; }
                if (!file.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Invalid application path.");
                string name = file.Substring(root.Length).Replace('\\', '/');
                if (name.Equals("PACKAGE-MANIFEST.json", StringComparison.OrdinalIgnoreCase)) continue;
                if (!actual.Add(name)) throw new InvalidDataException("The application package contains duplicate file paths.");
                if (!rows.ContainsKey(name)) throw new InvalidDataException("An unlisted application file was found: " + name);
            }
        }
        if (actual.Count != rows.Count) throw new InvalidDataException("The application package is missing one or more inventoried files.");
        try {
            Parallel.ForEach(actual, new ParallelOptions { MaxDegreeOfParallelism = 4 }, name => {
                var row = rows[name];
                using (var stream = new FileStream(root + name.Replace('/', '\\'), FileMode.Open, FileAccess.Read,
                                                   FileShare.Read, 131072, FileOptions.SequentialScan)) {
                    if (stream.Length != row.Item1) throw new InvalidDataException("An application file is incomplete: " + name);
                    using (var sha = SHA256.Create()) {
                        var digest = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
                        if (!String.Equals(digest, row.Item2, StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException("An application file failed its SHA-256 check: " + name);
                    }
                }
            });
        } catch (AggregateException error) { throw error.Flatten().InnerExceptions[0]; }
    }
}
'@ -ErrorAction Stop
    }
    $records = New-Object CubeBundleInventory
    foreach ($entry in $manifest.files) {
        $relative = [string]$entry.path
        if ([string]::IsNullOrWhiteSpace($relative) -or $relative.Length -gt 30000 -or $relative.Contains('\') -or
            [IO.Path]::IsPathRooted($relative) -or $relative -match '(^|/)\.\.?(/|$)' -or $relative -match '[:<>"|?*\x00-\x1f]' -or
            $relative.EndsWith('/') -or $relative -ieq 'PACKAGE-MANIFEST.json' -or
            -not ($entry.bytes -is [int] -or $entry.bytes -is [long]) -or [long]$entry.bytes -lt 0 -or
            [string]$entry.sha256 -notmatch '^[a-fA-F0-9]{64}$') {
            throw 'The package manifest contains an invalid file record.'
        }
        $records.Add($relative, [long]$entry.bytes, [string]$entry.sha256)
    }
    $records.Verify($BundleRoot)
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
        $filePath = [IO.Path]::Combine($RuntimeRoot, $relative)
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
    $byPath = @{}
    foreach ($entry in $Manifest.files) { $byPath[[string]$entry.path] = $entry }
    foreach ($required in @('app/ChatGPT.exe', 'app/resources/app.asar', 'app/resources/codex.exe', 'company-cli.exe', 'company-broker.exe', 'compaction-settings.json', 'company-config.toml', 'Company-ProfileRepair.ps1')) {
        $filePath = Join-Path $BundleRoot $required.Replace('/', '\')
        $fileLength = [CompanyLauncherFile]::Length($filePath)
        if ($fileLength -lt 0) { throw ('A required application file is missing: ' + $required + '. Extract the entire ZIP again.') }
        if (-not $byPath.ContainsKey($required) -or $fileLength -ne [long]$byPath[$required].bytes) { throw ('A required application file is incomplete: ' + $required + '. Extract the entire ZIP again.') }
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
    $defaultModel = [string]$ProviderInfo.DefaultModel
    if ($defaultModel -and ([string]::IsNullOrWhiteSpace($defaultModel) -or [regex]::IsMatch($defaultModel, '["\x00-\x1f]'))) { throw 'The configured default model is invalid.' }
    $settingsPath = Join-Path $CompanyData ('.provider-start-' + [Guid]::NewGuid().ToString('N') + '.dpapi')
    $arguments = @('--profile', ('"' + $CompanyData + '"'), '--provider', ('"' + $ProviderInfo.BaseUrl + '"'), '--session', ('"' + $sessionPath + '"'), '--owner-pid', [string]$PID, '--provider-settings-file', ('"' + $settingsPath + '"'))
    # Model is optional in a valid CLI profile. Let the runtime select its model;
    # metadata discovery and manager startup must not force the shipped default.
    if ($defaultModel) { $arguments += @('--model', ('"' + $defaultModel + '"')) }
    if ($ImportLegacy) { $arguments += '--import-legacy' }
    # Catalog queries can contain access parameters. Stage only CurrentUser
    # DPAPI ciphertext with a private ACL; no URI/query enters argv or session
    # metadata. Shell launch avoids inheriting a caller's redirected pipe handles.
    try {
        Add-Type -AssemblyName System.Security
        $catalogUrl = ''
        if ($ProviderInfo.PSObject.Properties['SensitiveModelCatalogUrl']) { $catalogUrl = [string]$ProviderInfo.SensitiveModelCatalogUrl }
        $settings = @{ modelCatalogUrl = $catalogUrl } | ConvertTo-Json -Compress
        $bytes = [Text.Encoding]::UTF8.GetBytes($settings)
        if ($bytes.Length -gt 65536) { throw 'Catalog configuration is too large.' }
        $encrypted = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        $acl = New-Object Security.AccessControl.FileSecurity
        $acl.SetAccessRuleProtection($true, $false)
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl.SetOwner($identity)
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($identity, [Security.AccessControl.FileSystemRights]::FullControl, [Security.AccessControl.AccessControlType]::Allow)))
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier('S-1-5-18')), [Security.AccessControl.FileSystemRights]::FullControl, [Security.AccessControl.AccessControlType]::Allow)))
        $file = New-Object IO.FileStream($settingsPath, [IO.FileMode]::CreateNew, [Security.AccessControl.FileSystemRights]::Write, [IO.FileShare]::None, 4096, [IO.FileOptions]::None, $acl)
        try { $file.Write($encrypted, 0, $encrypted.Length); $file.Flush($true) } finally { $file.Dispose() }
        $broker = Start-Process -FilePath $brokerExe -ArgumentList $arguments -WindowStyle Hidden -PassThru
    } catch {
        if ([IO.File]::Exists($settingsPath)) { [IO.File]::Delete($settingsPath) }
        throw 'The local API key manager configuration could not be transferred.'
    } finally {
        $settings = $null; $catalogUrl = $null
        if ($bytes) { [Array]::Clear($bytes, 0, $bytes.Length) }
        if ($encrypted) { [Array]::Clear($encrypted, 0, $encrypted.Length) }
    }
    $session = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    try {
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
    } finally {
        try {
            if ([IO.File]::Exists($settingsPath)) { [IO.File]::Delete($settingsPath) }
        } finally {
            if (-not $session) { try { if (-not $broker.HasExited) { $broker.Kill() } } catch { } }
        }
    }
    if (-not $session) { try { $broker.Kill() } catch { }; throw 'The local API key manager did not become ready.' }
    $env:CUBE_GPT_BROKER_SESSION = $sessionPath
    $env:CUBE_GPT_PROVIDER_ID = [string]$ProviderInfo.ProviderId
    $env:OPENAI_API_KEY = [string]$session.token
    return $session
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

    if ($DirectLaunchBootstrap) {
        if ($OwnerProcessId -le 0 -or $OwnerProcessId -eq $PID) { throw 'The direct-start owner process is invalid.' }
        $owner = Get-CimInstance -ClassName Win32_Process -Filter ('ProcessId=' + $OwnerProcessId) -ErrorAction Stop
        if (-not $owner -or $owner.Name -cne 'ChatGPT.exe' -or -not $owner.ExecutablePath -or
            (Get-NormalizedPath $owner.ExecutablePath) -ine (Get-NormalizedPath $app)) {
            throw 'Direct startup is available only from the packaged Cube-GPT app.'
        }
        $script:DirectLaunchBootstrap = $true
    }

    if (-not $DirectLaunchBootstrap -and (Open-CompanyRunningApp -ProfilePath $electronProfile -ResetApiKey ([bool]$ResetApiKey) -CheckUpdates ([bool]$CheckUpdates) -ImportLegacyKey ([bool]$ImportLegacyKey) -RepairXingchiProvider ([bool]$RepairXingchiProvider))) { exit 0 }

    if ($ResetApiKey) { Write-Host 'Add or replace API keys from Cube-GPT: open the model menu and choose Manage API keys.' }

    # A reset or update must not race a running app that still holds the old key/runtime.
    if ($ResetApiKey -or $ImportLegacyKey -or $CheckUpdates -or $RepairXingchiProvider) { Assert-CompanyClosed $app $electronProfile }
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
            if ($RepairXingchiProvider) { $launchArgs += '-RepairXingchiProvider' }
            if ($CompanyDataDirectory) { $launchArgs += @('-CompanyDataDirectory', $companyData) }
            & powershell.exe @launchArgs
            exit $LASTEXITCODE
        }
    }

    $manifest = Get-BundleManifest $bundle
    if ($DirectLaunchBootstrap) {
        . (Join-Path $bundle 'Company-Update.ps1')
        $cachedBundle = Get-CompanyLaunchBundle -InstallRoot $bundle -CachedOnly
        if ((Get-NormalizedPath $cachedBundle) -ine (Get-NormalizedPath $bundle)) {
            Write-CompanyBootstrap ([ordered]@{
                marker = 'CUBE_GPT_DIRECT_BOOTSTRAP'; action = 'relaunch'
                bundle = [string]$cachedBundle; companyData = $companyData; profile = $electronProfile
            })
            exit 0
        }
    }
    Assert-ApplicationFiles $bundle $manifest
    Assert-RuntimeFiles $runtime $manifest
    $defaultCompanyData = Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-Xingchi'
    if ((Get-NormalizedPath $companyData) -ieq (Get-NormalizedPath $defaultCompanyData)) {
        $desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
        if ($desktop) { Update-CompanyAppShortcut (Join-Path $desktop 'Cube-GPT.lnk') $bundle $electronProfile }
    }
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
    $repairKnown116 = $false
    if (-not $RepairXingchiProvider -and -not [IO.File]::Exists((Join-Path $companyData 'api-keys.dpapi'))) {
        $previousProvider = Get-CompanyProfileProvider -ConfigPath $config -PythonPath $validatorPython
        try { $repairKnown116 = [bool]$previousProvider.Legacy116Provider }
        finally { if ($previousProvider.SecureKey) { $previousProvider.SecureKey.Dispose() }; $previousProvider = $null }
    }
    if ($RepairXingchiProvider -or $repairKnown116) {
        $providerRepair = Repair-CompanyXingchiProvider -CompanyDataDirectory $companyData -PythonPath $validatorPython
        Write-Host 'The company profile now uses Xingchi. Use a Xingchi API key in Manage API keys. Keep using 1.1.8; the older 1.1.6 launcher can restore the incorrect OpenAI settings.'
    }
    $migration = Update-CompanyProfileConfig -ConfigPath $config -PythonPath $validatorPython -ManagedAuth
    if ($migration.Changed) { Write-Host 'Updated the Cube-GPT connection settings. Your previous configuration was saved encrypted for this Windows account.' }
    $providerInfo = Get-CompanyProfileProvider -ConfigPath $config -PythonPath $validatorPython
    foreach ($name in @('CUBE_GPT_BROKER_SESSION','CUBE_GPT_PROVIDER_ID')) { [Environment]::SetEnvironmentVariable($name, $null, 'Process') }
    $brokerSession = $null
    try {
        $managedPool = $providerInfo.BrokerEligible -and $providerInfo.AuthKind -eq 'Environment' -and $providerInfo.EnvKey -ceq 'OPENAI_API_KEY'
        if ($managedPool) {
            # First launch opens with an empty managed key library. Add or replace
            # credentials in the app's model-menu manager, never in this startup.
            $brokerSession = Start-CompanyBroker $bundle $companyData $providerInfo ([bool]$ImportLegacyKey)
        } elseif ($ResetApiKey -or $ImportLegacyKey) {
            throw 'This profile uses custom authentication. Update its configured provider credentials before starting again.'
        } else {
            Write-Host 'Keeping the custom provider authentication settings. The API key manager is unavailable for this profile.'
        }
    } finally {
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
    $env:CUBE_GPT_COMPANY_DATA = $companyData
    $runtimeBins = @('dependencies\node\bin', 'dependencies\python', 'dependencies\python\Scripts', 'dependencies\native\git\cmd', 'dependencies\native\powershell', 'dependencies\native\poppler\Library\bin', 'dependencies\native\tectonic') | ForEach-Object { Join-Path $runtime $_ }
    $env:PATH = ($runtimeBins -join ';') + ';' + $env:PATH
    if ($DirectLaunchBootstrap) {
        $managedKeyManager = $null -ne $brokerSession
        $sessionPath = $null
        if ($managedKeyManager) {
            Invoke-CompanyBrokerAdmin $brokerSession @{ op = 'owner'; pid = $OwnerProcessId }
            $sessionPath = Join-Path $companyData 'broker-session.json'
        }
        $bootstrapResult = [ordered]@{
            marker = 'CUBE_GPT_DIRECT_BOOTSTRAP'
            action = 'ready'
            bundle = $bundle
            companyData = $companyData
            profile = $electronProfile
            runtime = $runtime
            sessionPath = $sessionPath
            managedKeyManager = $managedKeyManager
            providerId = [string]$providerInfo.ProviderId
        }
        Write-CompanyBootstrap $bootstrapResult
    } else {
        $appProcess = Start-Process -FilePath $app -ArgumentList ('--user-data-dir="' + $electronProfile + '"') -WorkingDirectory $bundle -PassThru
        if ($brokerSession) { Invoke-CompanyBrokerAdmin $brokerSession @{ op = 'owner'; pid = $appProcess.Id } }
    }
    exit 0
} catch {
    Write-Host ('Could not start Cube-GPT: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    $brokerSession = $null
    foreach ($name in @('OPENAI_API_KEY','CUBE_GPT_BROKER_SESSION','CUBE_GPT_PROVIDER_ID','CUBE_GPT_COMPANY_DATA')) { [Environment]::SetEnvironmentVariable($name, $null, 'Process') }
}
