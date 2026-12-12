#requires -Version 5.1
[CmdletBinding()]
param([string]$TargetDirectory, [switch]$VerifyOnly, [switch]$RepairXingchiProvider, [string]$CompanyDataDirectory)
$ErrorActionPreference = 'Stop'
# Desktop parents may pass PowerShell 7 module paths to Windows PowerShell.
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}

function Get-RepairLongPath([string]$Path) {
    if ($Path.StartsWith('\\?\')) { return $Path }
    $full = [IO.Path]::GetFullPath($Path)
    if ($full.StartsWith('\\')) { return '\\?\UNC\' + $full.Substring(2) }
    return '\\?\' + $full
}
function Get-RepairHash([string]$Path) {
    $hash = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead((Get-RepairLongPath $Path))
    try { return [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-','').ToLowerInvariant() }
    finally { $stream.Dispose(); $hash.Dispose() }
}
function Assert-PlainAncestors([string]$Path) {
    for ($p=[IO.Path]::GetFullPath($Path); $p; $p=[IO.Path]::GetDirectoryName($p)) {
        if (([IO.File]::Exists((Get-RepairLongPath $p)) -or [IO.Directory]::Exists((Get-RepairLongPath $p))) -and (([IO.File]::GetAttributes((Get-RepairLongPath $p)) -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { throw 'Repair paths cannot contain links.' }
    }
}
function Assert-Relative([string]$Name) {
    if ([string]::IsNullOrWhiteSpace($Name) -or $Name -match '[\\:\x00-\x1f<>"|?*]' -or $Name.StartsWith('/')) { throw 'Invalid repair path.' }
    foreach ($part in $Name.Split('/')) {
        if ($part -in @('','.','..') -or $part.EndsWith('.') -or $part.EndsWith(' ') -or $part -match '^(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\.|$)') { throw 'Invalid repair path.' }
    }
}
function Get-RepairInventory($Manifest) {
    if ($Manifest.schema -ne 1 -or $Manifest.package -cne 'ChatGPT-Company' -or -not $Manifest.files) { throw 'Invalid package inventory.' }
    $rows = New-Object 'Collections.Generic.Dictionary[string,object]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($entry in $Manifest.files) {
        Assert-Relative $entry.path
        if ($entry.path -ieq 'PACKAGE-MANIFEST.json' -or $entry.bytes -isnot [int] -and $entry.bytes -isnot [long] -or $entry.bytes -lt 0 -or $entry.sha256 -cnotmatch '^[a-f0-9]{64}$' -or $rows.ContainsKey($entry.path)) { throw 'Invalid package inventory entry.' }
        $rows.Add($entry.path, $entry)
    }
    foreach ($name in $rows.Keys) {
        for ($parent = [IO.Path]::GetDirectoryName($name.Replace('/','\')); $parent; $parent = [IO.Path]::GetDirectoryName($parent)) {
            if ($rows.ContainsKey($parent.Replace('\','/'))) { throw 'Conflicting package paths.' }
        }
    }
    return ,$rows
}
function Assert-ExactRepairInventory([string]$Root, $Rows) {
    $expected = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    $null = $expected.Add('PACKAGE-MANIFEST.json')
    foreach ($name in $Rows.Keys) { $null = $expected.Add($name) }
    foreach ($path in [CompanyUpdater.IO]::Files($Root)) {
        $relative = $path.Substring(([CompanyUpdater.IO]::Long($Root)).TrimEnd('\').Length + 1).Replace('\','/')
        if (-not $expected.Remove($relative)) { throw 'The application folder contains unlisted files. Use the full package.' }
    }
    if ($expected.Count -ne 0) { throw 'The application folder contains missing files. Use the full package.' }
}
try {
    if (-not $TargetDirectory) {
        Add-Type -AssemblyName System.Windows.Forms
        $picker = New-Object System.Windows.Forms.FolderBrowserDialog
        $picker.Description = 'Select the extracted Cube-GPT 1.1.6 ChatGPT-Company folder. EXE-managed installations require the new full EXE.'
        if ($picker.ShowDialog() -ne [Windows.Forms.DialogResult]::OK) { return }
        $TargetDirectory = $picker.SelectedPath
        $picker.Dispose()
    }
    $TargetDirectory = [IO.Path]::GetFullPath($TargetDirectory)
    Assert-PlainAncestors $TargetDirectory
    Assert-PlainAncestors $PSScriptRoot
    $keyXml = '__PINNED_PUBLIC_KEY_XML__'
    $rsa = New-Object Security.Cryptography.RSACryptoServiceProvider
    $rsa.PersistKeyInCsp = $false
    try {
        $rsa.FromXmlString($keyXml)
        $envelope = [IO.File]::ReadAllText((Get-RepairLongPath (Join-Path $PSScriptRoot 'repair-update.json'))) | ConvertFrom-Json
        if ($envelope.schema -ne 1) { throw 'Unsupported signed repair.' }
        $payloadBytes = [Convert]::FromBase64String($envelope.payload)
        if ($payloadBytes.Length -gt 1048576 -or -not $rsa.VerifyData($payloadBytes,[Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256'),[Convert]::FromBase64String($envelope.signature))) { throw 'Repair signature verification failed.' }
        $meta = [Text.Encoding]::UTF8.GetString($payloadBytes) | ConvertFrom-Json
    } finally { $rsa.Dispose() }
    if ($meta.schema -ne 1 -or $meta.kind -cne 'Cube-GPT-portable-repair' -or $meta.sourceVersion -cne '1.1.6' -or $meta.targetVersion -cne '__TARGET_VERSION__') { throw 'Unsupported repair version.' }
    $manifestPath = Join-Path $TargetDirectory 'PACKAGE-MANIFEST.json'
    if (-not [IO.File]::Exists((Get-RepairLongPath $manifestPath)) -or (Get-RepairHash $manifestPath) -cne $meta.sourceManifestSha256) { throw 'This repair supports the unmodified extracted 1.1.6 ZIP only. Use the full __TARGET_VERSION__ EXE or ZIP for other installations.' }
    if ((Split-Path -Leaf $TargetDirectory) -cne 'ChatGPT-Company') { throw 'Select the extracted ChatGPT-Company folder.' }
    $versionParent = Split-Path -Parent $TargetDirectory
    if ((Split-Path -Leaf $versionParent) -eq '1.1.6' -and (Split-Path -Leaf (Split-Path -Parent $versionParent)) -eq 'App') { throw 'This folder is managed by the EXE. Download the full __TARGET_VERSION__ EXE instead.' }
    $old = [IO.File]::ReadAllText((Get-RepairLongPath $manifestPath)) | ConvertFrom-Json
    if ($old.version -cne '1.1.6') { throw 'Unsupported source package.' }
    $oldRows = Get-RepairInventory $old
    $helper = @($old.files | Where-Object { $_.path -ceq 'Company-Update.ps1' })
    $helperPath = Join-Path $TargetDirectory 'Company-Update.ps1'
    if ($helper.Count -ne 1 -or (Get-RepairHash $helperPath) -cne $helper[0].sha256) { throw 'The source updater is modified. Use the full package.' }
    . $helperPath
    Initialize-CompanyUpdater
    [CompanyUpdater.IO]::AssertPlainDirectoryTree($TargetDirectory)
    $expected = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    $null = $expected.Add('PACKAGE-MANIFEST.json')
    foreach ($entry in $old.files) {
        Assert-Relative $entry.path
        $null = $expected.Add($entry.path)
        $path = Join-CompanyPath $TargetDirectory $entry.path
        Assert-PlainAncestors $path
        if (-not [CompanyUpdater.IO]::FileExists($path) -or [CompanyUpdater.IO]::Size($path) -ne $entry.bytes -or [CompanyUpdater.IO]::Hash($path) -cne $entry.sha256) { throw ('Modified or missing source file: ' + $entry.path + '. Use the full package.') }
    }
    foreach ($path in [CompanyUpdater.IO]::Files($TargetDirectory)) {
        $relative = $path.Substring(([CompanyUpdater.IO]::Long($TargetDirectory)).TrimEnd('\').Length + 1).Replace('\','/')
        if (-not $expected.Contains($relative)) { throw 'The source folder contains unlisted files. Move private data out and use the full package.' }
    }
    $processes = @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and ([string]$_.ExecutablePath).StartsWith($TargetDirectory.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase) })
    if ($processes.Count -gt 0) { throw 'Close this Cube-GPT installation completely before repairing it.' }
    $payload = Join-Path $PSScriptRoot 'repair-payload'
    Assert-PlainAncestors $payload
    $payloadRows = New-Object 'Collections.Generic.Dictionary[string,object]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($entry in $meta.files) {
        Assert-Relative $entry.path
        if ($entry.bytes -isnot [int] -and $entry.bytes -isnot [long] -or $entry.bytes -lt 0 -or $entry.sha256 -cnotmatch '^[a-f0-9]{64}$' -or $payloadRows.ContainsKey($entry.path)) { throw 'Invalid repair payload entry.' }
        $payloadRows.Add($entry.path, $entry)
        $path = Join-CompanyPath $payload $entry.path
        Assert-PlainAncestors $path
        if (-not [CompanyUpdater.IO]::FileExists($path) -or [CompanyUpdater.IO]::Size($path) -ne $entry.bytes -or [CompanyUpdater.IO]::Hash($path) -cne $entry.sha256) { throw 'Repair payload verification failed.' }
    }
    $removed = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($name in $meta.removals) {
        Assert-Relative $name
        if (-not $removed.Add($name) -or -not $oldRows.ContainsKey($name) -or $payloadRows.ContainsKey($name)) { throw 'Invalid repair removal.' }
    }
    if (-not $payloadRows.ContainsKey('PACKAGE-MANIFEST.json')) { throw 'The target manifest is missing from the repair.' }
    $nextManifestPath = Join-CompanyPath $payload 'PACKAGE-MANIFEST.json'
    if ([CompanyUpdater.IO]::Hash($nextManifestPath) -cne $meta.targetManifestSha256) { throw 'Target manifest verification failed.' }
    $nextManifest = Read-CompanyJson $nextManifestPath 33554432
    if ($nextManifest.version -cne '__TARGET_VERSION__') { throw 'Unsupported target package.' }
    $newRows = Get-RepairInventory $nextManifest
    foreach ($name in $newRows.Keys) {
        $row = $newRows[$name]
        $differs = -not $oldRows.ContainsKey($name) -or $oldRows[$name].bytes -ne $row.bytes -or $oldRows[$name].sha256 -cne $row.sha256
        if ($differs -ne $payloadRows.ContainsKey($name)) { throw 'The repair does not match the target inventory.' }
        if ($differs -and ($payloadRows[$name].bytes -ne $row.bytes -or $payloadRows[$name].sha256 -cne $row.sha256)) { throw 'The repair payload does not match the target inventory.' }
    }
    foreach ($name in $payloadRows.Keys) { if ($name -ine 'PACKAGE-MANIFEST.json' -and -not $newRows.ContainsKey($name)) { throw 'Unlisted repair payload entry.' } }
    foreach ($name in $oldRows.Keys) { if ((-not $newRows.ContainsKey($name)) -ne $removed.Contains($name)) { throw 'The repair removal inventory is incomplete.' } }
    $actualPayload = [CompanyUpdater.IO]::Files($payload)
    if ($actualPayload.Count -ne $payloadRows.Count) { throw 'The repair payload contains unlisted files.' }
    foreach ($path in $actualPayload) {
        $relative = $path.Substring(([CompanyUpdater.IO]::Long($payload)).TrimEnd('\').Length + 1).Replace('\','/')
        if (-not $payloadRows.ContainsKey($relative)) { throw 'The repair payload contains unlisted files.' }
    }
    if ($VerifyOnly) { Write-Host 'Signed repair and supported source installation verified. No files changed.'; return }
    $backup = Join-Path (Split-Path -Parent $TargetDirectory) ('.cube-gpt-repair-backup-'+[guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($backup) | Out-Null
    $changed = New-Object 'Collections.Generic.List[string]'
    $added = New-Object 'Collections.Generic.List[string]'
    try {
        foreach ($name in @($meta.files.path) + @($meta.removals)) {
            $destination = Join-CompanyPath $TargetDirectory $name
            Assert-PlainAncestors $destination
            if ([CompanyUpdater.IO]::FileExists($destination)) {
                $saved = Join-CompanyPath $backup $name
                [CompanyUpdater.IO]::Mkdir([IO.Path]::GetDirectoryName($saved))
                [IO.File]::Copy([CompanyUpdater.IO]::Long($destination),[CompanyUpdater.IO]::Long($saved),$false)
                $changed.Add($name)
            } else { $added.Add($name) }
        }
        foreach ($entry in $meta.files) {
            $destination = Join-CompanyPath $TargetDirectory $entry.path
            [CompanyUpdater.IO]::Mkdir([IO.Path]::GetDirectoryName($destination))
            [IO.File]::Copy([CompanyUpdater.IO]::Long((Join-CompanyPath $payload $entry.path)),[CompanyUpdater.IO]::Long($destination),$true)
        }
        foreach ($name in $meta.removals) { [IO.File]::Delete([CompanyUpdater.IO]::Long((Join-CompanyPath $TargetDirectory $name))) }
        $newManifest = Read-CompanyJson $manifestPath 33554432
        foreach ($entry in $newManifest.files) {
            $path = Join-CompanyPath $TargetDirectory $entry.path
            if ([CompanyUpdater.IO]::Size($path) -ne $entry.bytes -or [CompanyUpdater.IO]::Hash($path) -cne $entry.sha256) { throw 'Repaired installation verification failed.' }
        }
        if ([CompanyUpdater.IO]::Hash($manifestPath) -cne $meta.targetManifestSha256) { throw 'Target manifest verification failed.' }
        Assert-ExactRepairInventory $TargetDirectory $newRows
    } catch {
        $failure = $_
        $rollbackErrors = 0
        foreach ($name in $changed) {
            try {
                $saved = Join-CompanyPath $backup $name
                $destination = Join-CompanyPath $TargetDirectory $name
                # A later locked file may have prevented copying before it changed.
                # Skip already-identical files so its lock does not abort rollback
                # of files that were changed earlier in the operation.
                if (-not [CompanyUpdater.IO]::FileExists($destination) -or [CompanyUpdater.IO]::Hash($saved) -cne [CompanyUpdater.IO]::Hash($destination)) {
                    [CompanyUpdater.IO]::Mkdir([IO.Path]::GetDirectoryName($destination))
                    [IO.File]::Copy([CompanyUpdater.IO]::Long($saved),[CompanyUpdater.IO]::Long($destination),$true)
                }
            } catch { $rollbackErrors++ }
        }
        foreach ($name in $added) { try { [IO.File]::Delete([CompanyUpdater.IO]::Long((Join-CompanyPath $TargetDirectory $name))) } catch { $rollbackErrors++ } }
        if ($rollbackErrors) { throw ('Repair failed and rollback could not restore every file. Keep the backup beside the folder and use the full package. Original error: ' + $failure.Exception.Message) }
        throw $failure
    }
    Write-Host 'Cube-GPT was repaired to __TARGET_VERSION__. A rollback backup was retained beside the folder.'
    if ($RepairXingchiProvider) {
        # First replace the faulty 1.1.6 helper with the verified __TARGET_VERSION__ files.
        # Launching 1.1.6 after only editing config.toml would undo the correction.
        $launchArgs = @('-NoLogo','-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',(Join-Path $TargetDirectory 'Start-Company.ps1'),'-SkipUpdate','-RepairXingchiProvider')
        if ($CompanyDataDirectory) { $launchArgs += @('-CompanyDataDirectory',$CompanyDataDirectory) }
        & powershell.exe @launchArgs
        if ($LASTEXITCODE -ne 0) { throw 'The application files are repaired to __TARGET_VERSION__, but the Xingchi profile repair did not finish. Close Cube-GPT and retry Start-Company.ps1 -RepairXingchiProvider. No provider-bound API key library was moved or rebound.' }
    } else { Write-Host 'Run START-CHATGPT.cmd.' }
} catch {
    Write-Host ('Repair stopped: '+$_.Exception.Message) -ForegroundColor Red
    exit 1
}
