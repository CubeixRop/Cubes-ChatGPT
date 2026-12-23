# Windows PowerShell 5.1. Dot-sourcing this file only defines functions.
# The launcher calls Get-CompanyLaunchBundle; its only success output is a folder.

function Initialize-CompanyUpdater {
    if (-not ('CompanyUpdater.IO' -as [type])) {
        Add-Type -AssemblyName System.IO.Compression
        Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Security.Cryptography;
using System.Collections.Generic;
namespace CompanyUpdater {
 // Private worker control pipe. Launch-time updates do not start this reader.
 public static class Control {
  static volatile bool cancelled, acknowledged;
  static string nonce;
  static System.Net.HttpWebRequest activeRequest;
  static readonly object gate = new object();
  public static bool Cancelled { get { return cancelled; } }
  public static bool Acknowledged { get { return acknowledged; } }
  public static void ThrowIfCancelled() { if(cancelled) throw new OperationCanceledException("Update cancelled"); }
  public static void SetRequest(System.Net.HttpWebRequest request) {
   lock(gate) { ThrowIfCancelled(); activeRequest=request; }
  }
  public static void ClearRequest() { lock(gate) { activeRequest=null; } }
  public static void Cancel() {
   lock(gate) { cancelled=true; acknowledged=false; if(activeRequest!=null) try { activeRequest.Abort(); } catch { } }
  }
  public static void Arm(string value) { lock(gate) { ThrowIfCancelled(); nonce=value; } }
  public static void Start() {
   new System.Threading.Thread(() => {
    try {
     var line=new System.Text.StringBuilder(); int value;
     while((value=Console.In.Read())!=-1) {
      if(value==10) {
       string command=line.ToString().TrimEnd('\r'); line.Length=0;
       lock(gate) {
        if(command=="cancel") { Cancel(); return; }
        if(!cancelled && nonce!=null && command=="restart:"+nonce) { acknowledged=true; }
        else { Cancel(); return; }
       }
      } else { if(line.Length>=128) { Cancel(); return; } line.Append((char)value); }
     }
     // Parent disappearance is never permission to reopen an app it closed.
     if(!acknowledged || line.Length!=0) Cancel();
    } catch { Cancel(); }
   }) { IsBackground=true }.Start();
  }
 }
 public static class IO {
  public static string Long(string path) {
   if (path.StartsWith(@"\\?\", StringComparison.Ordinal)) return path;
   string p = Path.GetFullPath(path);
   return p.StartsWith(@"\\", StringComparison.Ordinal) ? @"\\?\UNC\" + p.Substring(2) : @"\\?\" + p;
  }
  public static bool FileExists(string p) { return File.Exists(Long(p)); }
  public static bool DirectoryExists(string p) { return Directory.Exists(Long(p)); }
  public static void Mkdir(string p) { Directory.CreateDirectory(Long(p)); }
  public static byte[] Read(string p) { return File.ReadAllBytes(Long(p)); }
  public static void Write(string p, byte[] b) { File.WriteAllBytes(Long(p), b); }
  public static long Size(string p) { using(var f = File.OpenRead(Long(p))) return f.Length; }
  public static string Hash(string p) { using(var f = File.OpenRead(Long(p))) return HashStream(f); }
  public static string HashBytes(byte[] b) { using(var s = SHA256.Create()) return BitConverter.ToString(s.ComputeHash(b)).Replace("-", "").ToLowerInvariant(); }
  public static string HashStream(Stream stream) {
   using(var s=SHA256.Create()) {
    var buffer=new byte[262144]; int count;
    while((count=stream.Read(buffer,0,buffer.Length))!=0) { Control.ThrowIfCancelled(); s.TransformBlock(buffer,0,count,null,0); }
    Control.ThrowIfCancelled(); s.TransformFinalBlock(new byte[0],0,0);
    return BitConverter.ToString(s.Hash).Replace("-", "").ToLowerInvariant();
   }
  }
  public static void MoveDirectory(string a,string b) { Directory.Move(Long(a),Long(b)); }
  public static void MoveFile(string a,string b) { File.Move(Long(a),Long(b)); }
  public static void DeleteFile(string p) { if(FileExists(p)) File.Delete(Long(p)); }
  public static void DeleteStage(string p) { if(DirectoryExists(p)) Directory.Delete(Long(p), true); }
  public static void AtomicWrite(string p, byte[] b) {
   string t=p+".tmp-"+Guid.NewGuid().ToString("N");
   try {
    using(var f = new FileStream(Long(t),FileMode.CreateNew,FileAccess.Write,FileShare.None)) { f.Write(b,0,b.Length); f.Flush(true); }
    if(FileExists(p)) File.Replace(Long(t),Long(p),null); else File.Move(Long(t),Long(p));
   } finally { DeleteFile(t); }
  }
  public static string[] Directories(string p) { return Directory.GetDirectories(Long(p)); }
  public static string[] Files(string p) {
   var files=new List<string>(); var pending=new Stack<string>(); pending.Push(Long(p));
   while(pending.Count>0) {
    Control.ThrowIfCancelled();
    string d=pending.Pop();
    if((File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Reparse directory");
    foreach(string f in Directory.GetFiles(d)) {
     if((File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Reparse file");
     files.Add(f);
    }
    foreach(string child in Directory.GetDirectories(d)) pending.Push(child);
   }
   return files.ToArray();
  }
  public static void AssertPlainParents(string p) {
   string q=Long(p);
   while(q!=null && q.Length>7) {
    if((Directory.Exists(q)||File.Exists(q)) && (File.GetAttributes(q)&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Reparse ancestor");
    q=Path.GetDirectoryName(q);
   }
  }
  public static void AssertPlainDirectoryTree(string p) {
   var pending=new Stack<string>(); pending.Push(Long(p));
   while(pending.Count>0) {
    string d=pending.Pop();
    if((File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Reparse directory");
    foreach(string child in Directory.GetDirectories(d)) pending.Push(child);
   }
  }
 }
}
'@ -ErrorAction Stop | Out-Null
    }
}

function Join-CompanyPath([string]$Root, [string]$Relative) {
    return $Root.TrimEnd('\', '/') + '\' + $Relative.Replace('/', '\')
}

function Read-CompanyJson([string]$Path, [int]$MaximumBytes = 1048576) {
    if ([CompanyUpdater.IO]::Size($Path) -gt $MaximumBytes) { throw 'JSON size limit' }
    $bytes = [CompanyUpdater.IO]::Read($Path)
    if ($bytes.Length -gt $MaximumBytes) { throw 'JSON size limit' }
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    return (ConvertFrom-Json -InputObject $utf8.GetString($bytes) -ErrorAction Stop)
}

function Write-CompanyJson([string]$Path, $Value) {
    $json = ConvertTo-Json -InputObject $Value -Depth 20 -Compress
    [CompanyUpdater.IO]::AtomicWrite($Path, [Text.Encoding]::UTF8.GetBytes($json))
}

function Assert-CompanyObject($Value, [string[]]$Required, [string[]]$Optional = @()) {
    if ($null -eq $Value -or $Value -isnot [pscustomobject]) { throw 'Expected JSON object' }
    $names = @($Value.PSObject.Properties.Name)
    foreach ($name in $Required) { if ($names -cnotcontains $name) { throw 'Missing JSON field' } }
    foreach ($name in $names) { if (($Required -cnotcontains $name) -and ($Optional -cnotcontains $name)) { throw 'Unknown JSON field' } }
}

function Test-CompanyInteger($Value) {
    return ($Value -is [int] -or $Value -is [long])
}

function Assert-CompanySchema($Value) {
    if (-not (Test-CompanyInteger $Value) -or $Value -ne 1) { throw 'Unsupported schema' }
}

function ConvertTo-CompanyVersion($Value) {
    if ($Value -isnot [string] -or $Value -cnotmatch '\A(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8}))?\z') { throw 'Invalid version' }
    if ($Value.Split('.').Count -eq 3) { return [version]($Value + '.0') }
    return [version]$Value
}

function Read-CompanySettings([string]$Root) {
    $settings = Read-CompanyJson (Join-CompanyPath $Root 'update-settings.json')
    Assert-CompanyObject $settings @('schema','repository','version','checkIntervalHours')
    Assert-CompanySchema $settings.schema
    if ($settings.repository -cne 'CubeixRop/chatgpt-company-releases') { throw 'Unexpected repository' }
    $null = ConvertTo-CompanyVersion $settings.version
    if (-not (Test-CompanyInteger $settings.checkIntervalHours) -or $settings.checkIntervalHours -ne 6) { throw 'Invalid check interval' }
    return $settings
}

function New-CompanyPublicKey([string]$KeyXml) {
    $readerSettings = New-Object System.Xml.XmlReaderSettings
    $readerSettings.DtdProcessing = [Xml.DtdProcessing]::Prohibit
    $readerSettings.XmlResolver = $null
    $stringReader = New-Object System.IO.StringReader($KeyXml)
    $reader = [Xml.XmlReader]::Create($stringReader, $readerSettings)
    try {
        $document = New-Object System.Xml.XmlDocument
        $document.XmlResolver = $null
        $document.Load($reader)
        if ($document.DocumentElement.Name -cne 'RSAKeyValue' -or $document.DocumentElement.ChildNodes.Count -ne 2) { throw 'Invalid public key' }
        if ($document.DocumentElement.ChildNodes[0].Name -cne 'Modulus' -or $document.DocumentElement.ChildNodes[1].Name -cne 'Exponent') { throw 'Private or malformed key' }
    } finally { $reader.Dispose(); $stringReader.Dispose() }
    $parameters = New-Object System.Security.Cryptography.CspParameters(24)
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider($parameters)
    try {
        $rsa.PersistKeyInCsp = $false
        $rsa.FromXmlString($KeyXml)
        if ($rsa.KeySize -lt 2048 -or $rsa.KeySize -gt 8192) { throw 'Unsupported public key strength' }
        return $rsa
    } catch { $rsa.Dispose(); throw }
}

function Get-CompanySignedPayload($Envelope, [string]$KeyXml, [string]$Repository) {
    Assert-CompanyObject $Envelope @('schema','payload','signature')
    Assert-CompanySchema $Envelope.schema
    if ($Envelope.payload -isnot [string] -or $Envelope.signature -isnot [string] -or $Envelope.payload.Length -gt 131072 -or $Envelope.signature.Length -gt 2048) { throw 'Invalid signed envelope' }
    if ($Envelope.payload -cnotmatch '^[A-Za-z0-9+/]+={0,2}$' -or $Envelope.signature -cnotmatch '^[A-Za-z0-9+/]+={0,2}$') { throw 'Invalid base64' }
    $payloadBytes = [Convert]::FromBase64String($Envelope.payload)
    $signature = [Convert]::FromBase64String($Envelope.signature)
    $rsa = New-CompanyPublicKey $KeyXml
    try {
        if (-not $rsa.VerifyData($payloadBytes, [Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256'), $signature)) { throw 'Signature mismatch' }
    } finally { $rsa.Dispose() }
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    $payload = ConvertFrom-Json -InputObject $utf8.GetString($payloadBytes) -ErrorAction Stop
    Assert-CompanyObject $payload @('schema','version','repository','tag','asset','sha256','bytes','rootFolder','minUpdaterVersion')
    Assert-CompanySchema $payload.schema
    $null = ConvertTo-CompanyVersion $payload.version
    if ($payload.repository -cne $Repository -or $payload.repository -cne 'CubeixRop/chatgpt-company-releases') { throw 'Repository mismatch' }
    if ($payload.tag -cne ('v' + $payload.version)) { throw 'Tag mismatch' }
    if ($payload.asset -cne ('ChatGPT-Company-' + $payload.version + '-win-x64.zip')) { throw 'Asset mismatch' }
    if ($payload.rootFolder -cne 'ChatGPT-Company') { throw 'Root mismatch' }
    if ($payload.sha256 -isnot [string] -or $payload.sha256 -cnotmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid SHA256' }
    if (-not (Test-CompanyInteger $payload.bytes) -or $payload.bytes -le 0 -or $payload.bytes -gt 2147483648) { throw 'Invalid asset size' }
    if (-not (Test-CompanyInteger $payload.minUpdaterVersion) -or $payload.minUpdaterVersion -lt 1 -or $payload.minUpdaterVersion -gt 1) { throw 'Updater upgrade required' }
    return $payload
}

function Open-CompanyWebResponse([string]$Url, [int]$TimeoutMilliseconds, [string[]]$AllowedHosts) {
    $uri = [uri]$Url
    $deadline = [DateTime]::UtcNow.AddMilliseconds($TimeoutMilliseconds)
    for ($redirect = 0; $redirect -le 5; $redirect++) {
        $remaining = [int][Math]::Ceiling(($deadline - [DateTime]::UtcNow).TotalMilliseconds)
        if ($remaining -le 0) { throw (New-Object TimeoutException('HTTP timeout')) }
        if ($uri.Scheme -cne 'https' -or $uri.Port -ne 443 -or $uri.UserInfo -ne '' -or $AllowedHosts -cnotcontains $uri.DnsSafeHost) { throw 'Unsafe download URL' }
        [CompanyUpdater.Control]::ThrowIfCancelled()
        $request = [Net.HttpWebRequest]::Create($uri)
        $request.Method = 'GET'
        $request.UserAgent = 'ChatGPT-Company-Updater/1'
        $request.Accept = 'application/vnd.github+json, application/octet-stream'
        $request.AllowAutoRedirect = $false
        $request.UseDefaultCredentials = $false
        $request.Credentials = $null
        $request.Timeout = $remaining
        $request.ReadWriteTimeout = $remaining
        $request.AutomaticDecompression = [Net.DecompressionMethods]::None
        [CompanyUpdater.Control]::SetRequest($request)
        $response = $request.GetResponse()
        $status = [int]$response.StatusCode
        if ($status -in @(301,302,303,307,308)) {
            try { $uri = New-Object System.Uri($uri, $response.Headers['Location']) } finally { $response.Dispose() }
            continue
        }
        if ($status -ne 200) { $response.Dispose(); throw 'Unexpected HTTP status' }
        return $response
    }
    throw 'Too many redirects'
}

function Get-CompanyWebJson([string]$Url) {
    $hosts = @('api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com')
    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    $response = Open-CompanyWebResponse $Url 20000 $hosts
    $memory = New-Object IO.MemoryStream
    try {
        if ($response.ContentLength -gt 1048576) { throw 'Metadata size limit' }
        $stream = $response.GetResponseStream()
        try {
            $buffer = New-Object byte[] 16384
            while ($true) {
                [CompanyUpdater.Control]::ThrowIfCancelled()
                $remaining = [int][Math]::Ceiling(($deadline - [DateTime]::UtcNow).TotalMilliseconds)
                if ($remaining -le 0) { throw (New-Object TimeoutException('Metadata timeout')) }
                if ($stream.CanTimeout) { $stream.ReadTimeout = $remaining }
                $count = $stream.Read($buffer,0,$buffer.Length)
                if ($count -eq 0) { break }
                if ($memory.Length + $count -gt 1048576 -or [DateTime]::UtcNow -gt $deadline) { throw 'Metadata limit' }
                $memory.Write($buffer,0,$count)
            }
        } finally { $stream.Dispose() }
        $utf8 = New-Object System.Text.UTF8Encoding($false,$true)
        return (ConvertFrom-Json -InputObject $utf8.GetString($memory.ToArray()) -ErrorAction Stop)
    } finally { $memory.Dispose(); $response.Dispose(); [CompanyUpdater.Control]::ClearRequest() }
}

function Save-CompanyDownload([string]$Url, [string]$Destination, [long]$ExpectedBytes) {
    $hosts = @('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com')
    $deadline = [DateTime]::UtcNow.AddMinutes(30)
    $response = Open-CompanyWebResponse $Url 1800000 $hosts
    try {
        if ($response.ContentLength -ge 0 -and $response.ContentLength -ne $ExpectedBytes) { throw 'Download size mismatch' }
        $stream = $response.GetResponseStream()
        try {
            $file = New-Object IO.FileStream([CompanyUpdater.IO]::Long($Destination),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
            try {
                $buffer = New-Object byte[] 262144
                $total = [long]0
                while ($true) {
                    [CompanyUpdater.Control]::ThrowIfCancelled()
                    $remaining = [int][Math]::Ceiling(($deadline - [DateTime]::UtcNow).TotalMilliseconds)
                    if ($remaining -le 0) { throw 'Download timeout' }
                    if ($stream.CanTimeout) { $stream.ReadTimeout = $remaining }
                    $count = $stream.Read($buffer,0,$buffer.Length)
                    if ($count -eq 0) { break }
                    $total += $count
                    if ($total -gt $ExpectedBytes -or [DateTime]::UtcNow -gt $deadline) { throw 'Download limit' }
                    $file.Write($buffer,0,$count)
                }
                $file.Flush($true)
                if ($total -ne $ExpectedBytes) { throw 'Incomplete download' }
            } finally { $file.Dispose() }
        } finally { $stream.Dispose() }
    } finally { $response.Dispose(); [CompanyUpdater.Control]::ClearRequest() }
}

function Assert-CompanyRelativePath([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path) -or $Path.Length -gt 30000 -or $Path.Contains('\') -or $Path.StartsWith('/') -or $Path.Contains(':') -or $Path -match '[\x00-\x1f<>"|?*]') { throw 'Unsafe archive path' }
    foreach ($part in $Path.Split('/')) {
        if ($part -eq '' -or $part -eq '.' -or $part -eq '..' -or $part.EndsWith('.') -or $part.EndsWith(' ') -or $part -match '^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)') { throw 'Unsafe archive component' }
    }
}

function Expand-CompanyArchive([string]$ZipPath, [string]$StageRoot, [string]$RootFolder) {
    [CompanyUpdater.IO]::AssertPlainParents($StageRoot)
    [CompanyUpdater.IO]::Mkdir($StageRoot)
    $file = [IO.File]::OpenRead([CompanyUpdater.IO]::Long($ZipPath))
    try {
        $zip = New-Object IO.Compression.ZipArchive($file,[IO.Compression.ZipArchiveMode]::Read,$false)
        try {
            if ($zip.Entries.Count -gt 50000) { throw 'Archive entry limit' }
            $seen = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
            $total = [long]0
            foreach ($entry in $zip.Entries) {
                [CompanyUpdater.Control]::ThrowIfCancelled()
                $name = $entry.FullName
                $directory = $name.EndsWith('/')
                if ($name.EndsWith('//')) { throw 'Invalid directory entry' }
                $clean = $name.TrimEnd('/')
                Assert-CompanyRelativePath $clean
                if (-not $seen.Add($clean)) { throw 'Duplicate archive entry' }
                $attributes = $entry.ExternalAttributes
                if (($attributes -band 1024) -ne 0 -or (($attributes -shr 16) -band 61440) -eq 40960) { throw 'Archive link rejected' }
                $unixType = ($attributes -shr 16) -band 61440
                if ($unixType -ne 0 -and $unixType -ne 32768 -and $unixType -ne 16384) { throw 'Archive special entry rejected' }
                if ($clean -ceq $RootFolder -and $directory) {
                    if ($entry.Length -ne 0) { throw 'Invalid root directory' }
                    continue
                }
                if (-not $clean.StartsWith($RootFolder + '/', [StringComparison]::Ordinal)) { throw 'Unexpected archive root' }
                $relative = $clean.Substring($RootFolder.Length + 1)
                $destination = Join-CompanyPath $StageRoot $relative
                if ($directory) {
                    if ($entry.Length -ne 0) { throw 'Invalid directory size' }
                    [CompanyUpdater.IO]::Mkdir($destination)
                    continue
                }
                $total += $entry.Length
                if ($entry.Length -lt 0 -or $total -gt 6442450944) { throw 'Archive expanded size limit' }
                [CompanyUpdater.IO]::Mkdir([IO.Path]::GetDirectoryName([CompanyUpdater.IO]::Long($destination)))
                $inputStream = $entry.Open()
                try {
                    $outputStream = New-Object IO.FileStream([CompanyUpdater.IO]::Long($destination),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
                    try {
                        $buffer = New-Object byte[] 262144
                        $written = [long]0
                        while (($count = $inputStream.Read($buffer,0,$buffer.Length)) -gt 0) {
                            [CompanyUpdater.Control]::ThrowIfCancelled()
                            $written += $count
                            if ($written -gt $entry.Length) { throw 'Expanded entry size mismatch' }
                            $outputStream.Write($buffer,0,$count)
                        }
                        if ($written -ne $entry.Length) { throw 'Truncated archive entry' }
                    } finally { $outputStream.Dispose() }
                } finally { $inputStream.Dispose() }
            }
        } finally { $zip.Dispose() }
    } finally { $file.Dispose() }
}

function Assert-CompanyBundle([string]$Root, $Payload, [string]$KeyXml) {
    [CompanyUpdater.IO]::AssertPlainParents($Root)
    $manifest = Read-CompanyJson (Join-CompanyPath $Root 'PACKAGE-MANIFEST.json') 33554432
    Assert-CompanyObject $manifest @('files') @('schema','package','version','app_version','primary_runtime_version','privacy')
    if ($manifest.PSObject.Properties.Name -ccontains 'schema') { Assert-CompanySchema $manifest.schema }
    if ($manifest.PSObject.Properties.Name -ccontains 'version') {
        $null = ConvertTo-CompanyVersion $manifest.version
        if ($manifest.version -cne $Payload.version) { throw 'Manifest version mismatch' }
    }
    if ($manifest.PSObject.Properties.Name -ccontains 'package') {
        if ($manifest.package -cne 'ChatGPT-Company') { throw 'Manifest package mismatch' }
    }
    if ($manifest.PSObject.Properties.Name -ccontains 'privacy') {
        Assert-CompanyObject $manifest.privacy @('profile_data_included','api_key_included','github_token_included')
        foreach ($field in @('profile_data_included','api_key_included','github_token_included')) {
            if ($manifest.privacy.$field -isnot [bool] -or $manifest.privacy.$field) { throw 'Private data in package' }
        }
    }
    if ($manifest.files -isnot [array] -or $manifest.files.Count -eq 0 -or $manifest.files.Count -gt 50000) { throw 'Invalid manifest inventory' }
    $inventory = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($item in $manifest.files) {
        Assert-CompanyObject $item @('path','bytes','sha256')
        if ($item.path -isnot [string]) { throw 'Invalid manifest path' }
        Assert-CompanyRelativePath $item.path
        if ($item.path -ieq 'PACKAGE-MANIFEST.json' -or -not $inventory.Add($item.path)) { throw 'Duplicate manifest entry' }
        if (-not (Test-CompanyInteger $item.bytes) -or $item.bytes -lt 0 -or $item.bytes -gt 6442450944) { throw 'Invalid manifest size' }
        if ($item.sha256 -isnot [string] -or $item.sha256 -cnotmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid manifest hash' }
        $path = Join-CompanyPath $Root $item.path
        if (-not [CompanyUpdater.IO]::FileExists($path) -or [CompanyUpdater.IO]::Size($path) -ne $item.bytes -or [CompanyUpdater.IO]::Hash($path) -ine $item.sha256) { throw 'Package integrity failure' }
    }
    $prefix = [CompanyUpdater.IO]::Long($Root).TrimEnd('\') + '\'
    $actual = [CompanyUpdater.IO]::Files($Root)
    if ($actual.Length -ne ($inventory.Count + 1)) { throw 'Package inventory mismatch' }
    foreach ($file in $actual) {
        if (-not $file.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Package path escape' }
        $relative = $file.Substring($prefix.Length).Replace('\','/')
        if ($relative -cne 'PACKAGE-MANIFEST.json' -and -not $inventory.Contains($relative)) { throw 'Unlisted package file' }
    }
    foreach ($required in @('app/ChatGPT.exe','primary-runtime/runtime.json','Start-Company.ps1','update-settings.json','release-public-key.xml','Company-Update.ps1')) {
        if (-not $inventory.Contains($required)) { throw 'Missing required package file' }
    }
    $settings = Read-CompanySettings $Root
    if ($settings.version -cne $Payload.version -or $settings.repository -cne $Payload.repository) { throw 'Package settings mismatch' }
    $packageKey = [Text.Encoding]::UTF8.GetString([CompanyUpdater.IO]::Read((Join-CompanyPath $Root 'release-public-key.xml'))).TrimStart([char]0xFEFF)
    if ($packageKey -cne $KeyXml) { throw 'Package key mismatch' }
}

function Write-CompanyUpdateLog([string]$CacheRoot, [string]$Code) {
    # Never record remote content, process arguments, credentials, URLs, or exceptions.
    try {
        $path = Join-CompanyPath $CacheRoot 'updater.log'
        if ([CompanyUpdater.IO]::FileExists($path) -and [CompanyUpdater.IO]::Size($path) -gt 65536) { [CompanyUpdater.IO]::DeleteFile($path) }
        $line = [DateTime]::UtcNow.ToString('o') + ' ' + $Code + [Environment]::NewLine
        [IO.File]::AppendAllText([CompanyUpdater.IO]::Long($path), $line, [Text.Encoding]::UTF8)
    } catch { }
}

function Assert-CompanyCachedProof([string]$Root, $Payload) {
    # The signed payload authenticates the ZIP, so retain it as the trust anchor
    # for the extracted manifest. A writable manifest cannot authenticate itself.
    $archive = $Root + '.zip'
    if ([CompanyUpdater.IO]::Size($archive) -ne $Payload.bytes -or [CompanyUpdater.IO]::Hash($archive) -ine $Payload.sha256) { throw 'Cached archive integrity failure' }
    $file = [IO.File]::OpenRead([CompanyUpdater.IO]::Long($archive))
    try {
        $zip = New-Object IO.Compression.ZipArchive($file,[IO.Compression.ZipArchiveMode]::Read,$false)
        try {
            $entry = $zip.GetEntry($Payload.rootFolder + '/PACKAGE-MANIFEST.json')
            if ($null -eq $entry -or $entry.Length -gt 33554432) { throw 'Missing authenticated manifest' }
            $stream = $entry.Open()
            try { $expectedHash = [CompanyUpdater.IO]::HashStream($stream) } finally { $stream.Dispose() }
            $manifest = Join-CompanyPath $Root 'PACKAGE-MANIFEST.json'
            if ([CompanyUpdater.IO]::Size($manifest) -ne $entry.Length -or [CompanyUpdater.IO]::Hash($manifest) -cne $expectedHash) { throw 'Cached manifest authentication failure' }
        } finally { $zip.Dispose() }
    } finally { $file.Dispose() }
}

function Get-CompanyRunningBundle([string]$InstallRoot) {
    $profile = Join-CompanyPath $env:LOCALAPPDATA 'ChatGPT-Company-Xingchi\Profile'
    try { $processes = @(Get-CimInstance -ClassName Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction Stop) }
    catch {
        try { $processes = @(Get-WmiObject -Class Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction Stop) }
        catch { return $null }
    }
    foreach ($process in $processes) {
        $command = ([string]$process.CommandLine).Replace('/','\')
        if ($command -match (([regex]::Escape($profile)) + '(?:["\s]|$)')) {
            $exe = [string]$process.ExecutablePath
            if ($exe.EndsWith('\app\ChatGPT.exe',[StringComparison]::OrdinalIgnoreCase) -and [CompanyUpdater.IO]::FileExists($exe)) {
                return $exe.Substring(0,$exe.Length - '\app\ChatGPT.exe'.Length)
            }
            return $InstallRoot
        }
    }
    return $null
}

function Get-CompanyCachedBundle([string]$CacheRoot, [string]$KeyXml, $Settings) {
    $versionsRoot = Join-CompanyPath $CacheRoot 'versions'
    if (-not [CompanyUpdater.IO]::DirectoryExists($versionsRoot)) { return $null }
    [CompanyUpdater.IO]::AssertPlainParents($versionsRoot)
    $candidates = New-Object 'Collections.Generic.List[string]'
    try {
        $pointer = Read-CompanyJson (Join-CompanyPath $CacheRoot 'current.json')
        Assert-CompanyObject $pointer @('schema','version')
        Assert-CompanySchema $pointer.schema
        $null = ConvertTo-CompanyVersion $pointer.version
        $candidates.Add($pointer.version)
    } catch { }
    $otherVersions = @()
    foreach ($directory in [CompanyUpdater.IO]::Directories($versionsRoot)) {
        $name = [IO.Path]::GetFileName($directory)
        try { $null = ConvertTo-CompanyVersion $name; $otherVersions += $name } catch { }
    }
    foreach ($name in ($otherVersions | Sort-Object { ConvertTo-CompanyVersion $_ } -Descending)) { if (-not $candidates.Contains($name)) { $candidates.Add($name) } }
    # The unsigned pointer is a hint, never permission to downgrade a valid
    # installed version. Always choose the highest authenticated intact copy.
    # Preserve distinct signed spellings such as1.1.7 and1.1.7.0 even though
    # they compare equally. A broken copy of one must not hide the other.
    foreach ($version in ($candidates | Sort-Object { ConvertTo-CompanyVersion $_ } -Descending)) {
        try {
            if ((ConvertTo-CompanyVersion $version) -lt (ConvertTo-CompanyVersion $Settings.version)) { continue }
            $bundle = Join-CompanyPath $versionsRoot $version
            $envelope = Read-CompanyJson ($bundle + '.release.json')
            $payload = Get-CompanySignedPayload $envelope $KeyXml $Settings.repository
            if ($payload.version -cne $version) { throw 'Cached version mismatch' }
            Assert-CompanyCachedProof $bundle $payload
            Assert-CompanyBundle $bundle $payload $KeyXml
            return [pscustomobject]@{ Root = $bundle; Version = $version }
        } catch { Write-CompanyUpdateLog $CacheRoot 'cached-package-rejected' }
    }
    return $null
}

function Get-CompanyRelease($Settings, [string]$KeyXml, [switch]$Direct) {
    # The original repository string remains the signed identity and cache scope
    # so existing installations accept this migration package. Network discovery
    # uses the renamed public repository, never a value supplied by metadata.
    $downloadRepository = 'CubeixRop/Cubes-ChatGPT'
    $discoveryFailed = [bool]$Direct
    if (-not $Direct) { try {
        $release = Get-CompanyWebJson ('https://api.github.com/repos/' + $downloadRepository + '/releases/latest')
    } catch [System.Net.WebException] {
        $discoveryFailed = $true
    } catch [System.IO.IOException] {
        $discoveryFailed = $true
    } catch [System.TimeoutException] {
        $discoveryFailed = $true
    } }
    if ($discoveryFailed) {
        # Anonymous API rate limits must not disable signed public updates.
        # Authentication still comes entirely from the existing pinned RSA key.
        $envelope = Get-CompanyWebJson ('https://github.com/' + $downloadRepository + '/releases/latest/download/company-update.json')
        $payload = Get-CompanySignedPayload $envelope $KeyXml $Settings.repository
        $url = 'https://github.com/' + $downloadRepository + '/releases/download/' + $payload.tag + '/' + $payload.asset
        return [pscustomobject]@{ Payload = $payload; Envelope = $envelope; Url = $url }
    }
    if ($release -isnot [pscustomobject] -or $release.tag_name -isnot [string] -or $release.tag_name -cnotmatch '\Av(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2,3}\z' -or $release.draft -isnot [bool] -or $release.prerelease -isnot [bool] -or $release.draft -or $release.prerelease) { throw 'Invalid stable release' }
    $metadataAssets = @($release.assets | Where-Object { $_.name -ceq 'company-update.json' })
    if ($metadataAssets.Count -ne 1) { throw 'Missing release metadata' }
    $base = 'https://github.com/' + $downloadRepository + '/releases/download/' + $release.tag_name + '/'
    $metadataUrl = $base + 'company-update.json'
    if ($metadataAssets[0].browser_download_url -cne $metadataUrl) { throw 'Metadata URL mismatch' }
    $envelope = Get-CompanyWebJson $metadataUrl
    $payload = Get-CompanySignedPayload $envelope $KeyXml $Settings.repository
    if ($payload.tag -cne $release.tag_name) { throw 'Release tag mismatch' }
    $assets = @($release.assets | Where-Object { $_.name -ceq $payload.asset })
    if ($assets.Count -ne 1 -or $assets[0].browser_download_url -cne ($base + $payload.asset)) { throw 'Asset URL mismatch' }
    if ($null -ne $assets[0].size -and $assets[0].size -ne $payload.bytes) { throw 'Release asset size mismatch' }
    return [pscustomobject]@{ Payload = $payload; Envelope = $envelope; Url = ($base + $payload.asset) }
}

function Get-CompanyLaunchBundle {
    [CmdletBinding()]
    param([Parameter(Mandatory=$true)][string]$InstallRoot, [switch]$Force,
        [switch]$StageOnly, [switch]$CachedOnly, [scriptblock]$Progress)
    $original = [IO.Path]::GetFullPath($InstallRoot)
    if ($original.Length -gt [IO.Path]::GetPathRoot($original).Length) { $original = $original.TrimEnd('\') }
    $fallback = $original
    $cacheRoot = $null
    $mutex = $null
    $locked = $false
    $stage = $null
    $download = $null
    $proofTarget = $null
    $installed = $false
    $release = $null
    try {
        Initialize-CompanyUpdater
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $settings = Read-CompanySettings $original
        $keyBytes = [CompanyUpdater.IO]::Read((Join-CompanyPath $original 'release-public-key.xml'))
        if ($keyBytes.Length -gt 16384) { throw 'Public key size limit' }
        $keyXml = [Text.Encoding]::UTF8.GetString($keyBytes).TrimStart([char]0xFEFF)
        $key = New-CompanyPublicKey $keyXml
        $key.Dispose()
        [CompanyUpdater.Control]::ThrowIfCancelled()
        if ($Progress) { & $Progress 'checking' $null | Out-Null }
        # The live app stages an immutable replacement. It never changes files
        # belonging to the running version, and checks discovery before doing a
        # costly cached-tree verification on every poll.
        if ($StageOnly) {
            # Minute polling uses the small public signed manifest directly,
            # avoiding GitHub's anonymous REST API hourly request quota.
            try { $release = Get-CompanyRelease $settings $keyXml -Direct }
            catch {
                [CompanyUpdater.Control]::ThrowIfCancelled()
                $failure = $_.Exception
                while ($failure.InnerException -and $failure -isnot [Net.WebException] -and $failure -isnot [IO.IOException] -and $failure -isnot [TimeoutException]) { $failure = $failure.InnerException }
                $transportFailure = $failure -is [IO.IOException] -or $failure -is [TimeoutException]
                if ($failure -is [Net.WebException]) {
                    $transportFailure = $failure.Status -in @([Net.WebExceptionStatus]::ConnectFailure, [Net.WebExceptionStatus]::NameResolutionFailure, [Net.WebExceptionStatus]::ProxyNameResolutionFailure, [Net.WebExceptionStatus]::Timeout, [Net.WebExceptionStatus]::ConnectionClosed, [Net.WebExceptionStatus]::ReceiveFailure, [Net.WebExceptionStatus]::SendFailure)
                }
                if (-not $transportFailure) { throw }
                # If the app already verified and staged a signed newer bundle,
                # let its worker complete the same acknowledged restart offline.
                # current.json is only a hint; Get-CompanyCachedBundle verifies
                # the release signature and every file before a candidate is ready.
                if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { throw }
                $scope = [CompanyUpdater.IO]::HashBytes([Text.Encoding]::UTF8.GetBytes(([string]$settings.repository + [char]10 + $keyXml))).Substring(0,16)
                $cacheRoot = Join-CompanyPath $env:LOCALAPPDATA ('ChatGPT-Company-Xingchi\Updates\' + $scope)
                [CompanyUpdater.IO]::AssertPlainParents($cacheRoot)
                [CompanyUpdater.IO]::Mkdir($cacheRoot)
                $mutex = New-Object Threading.Mutex($false, ('Local\ChatGPT-Company-Update-' + $scope))
                try { $locked = $mutex.WaitOne(1500) } catch [Threading.AbandonedMutexException] { $locked = $true }
                if ($locked) {
                    $cached = Get-CompanyCachedBundle $cacheRoot $keyXml $settings
                    [CompanyUpdater.Control]::ThrowIfCancelled()
                    if ($cached -and (ConvertTo-CompanyVersion $cached.Version) -gt (ConvertTo-CompanyVersion $settings.version)) {
                        $fallback = $cached.Root
                        if ($Progress) { & $Progress 'ready' $cached.Version | Out-Null }
                        return [string]$cached.Root
                    }
                }
                if ($Progress) { & $Progress 'unavailable' $null | Out-Null }
                return [string]$original
            }
            if ((ConvertTo-CompanyVersion $release.Payload.version) -le (ConvertTo-CompanyVersion $settings.version)) {
                if ($Progress) { & $Progress 'idle' $null | Out-Null }
                return [string]$original
            }
        }
        $running = if (-not ($StageOnly -or $CachedOnly)) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { throw 'No local cache directory' }
        $scope = [CompanyUpdater.IO]::HashBytes([Text.Encoding]::UTF8.GetBytes($settings.repository + "`n" + $keyXml)).Substring(0,16)
        $cacheRoot = Join-CompanyPath $env:LOCALAPPDATA ('ChatGPT-Company-Xingchi\Updates\' + $scope)
        [CompanyUpdater.IO]::AssertPlainParents($cacheRoot)
        [CompanyUpdater.IO]::Mkdir($cacheRoot)
        $mutex = New-Object Threading.Mutex($false, ('Local\ChatGPT-Company-Update-' + $scope))
        try { $locked = $mutex.WaitOne(1500) } catch [Threading.AbandonedMutexException] { $locked = $true }
        $cached = Get-CompanyCachedBundle $cacheRoot $keyXml $settings
        if ($cached) { $fallback = $cached.Root }
        # Direct opening must retain an authenticated newer installation even
        # offline. This path performs no discovery, download or broker setup,
        # and must not mistake the bootstrapping process for a selected bundle.
        if ($CachedOnly) {
            if ($cached -and (ConvertTo-CompanyVersion $cached.Version) -gt (ConvertTo-CompanyVersion $settings.version)) { return [string]$cached.Root }
            return [string]$original
        }
        $running = if (-not ($StageOnly -or $CachedOnly)) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        if (-not $locked) { return [string]$fallback }
        $running = if (-not ($StageOnly -or $CachedOnly)) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        # Every launch checks now. checkIntervalHours is retained only for signed
        # package schema compatibility with older launchers; it is not a delay.
        Write-CompanyJson (Join-CompanyPath $cacheRoot 'last-check.json') @{ schema=1; checkedUtc=[DateTimeOffset]::UtcNow.ToString('o') }
        if (-not $release) { $release = Get-CompanyRelease $settings $keyXml }
        $currentVersion = $settings.version
        if ($cached) { $currentVersion = $cached.Version }
        if ((ConvertTo-CompanyVersion $release.Payload.version) -le (ConvertTo-CompanyVersion $currentVersion)) {
            if ($StageOnly -and $cached -and (ConvertTo-CompanyVersion $cached.Version) -gt (ConvertTo-CompanyVersion $settings.version)) {
                if ($Progress) { & $Progress 'ready' $cached.Version | Out-Null }
            } elseif ($Progress) { & $Progress 'idle' $null | Out-Null }
            return [string]$fallback
        }
        $running = if (-not $StageOnly) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        $versions = Join-CompanyPath $cacheRoot 'versions'
        [CompanyUpdater.IO]::AssertPlainParents($versions)
        [CompanyUpdater.IO]::Mkdir($versions)
        $target = Join-CompanyPath $versions $release.Payload.version
        if ([CompanyUpdater.IO]::DirectoryExists($target) -or [CompanyUpdater.IO]::FileExists($target) -or [CompanyUpdater.IO]::FileExists($target + '.release.json') -or [CompanyUpdater.IO]::FileExists($target + '.zip')) { throw 'Version already exists' }
        $download = Join-CompanyPath $cacheRoot ('.download-' + [guid]::NewGuid().ToString('N') + '.zip')
        if ($Progress) { & $Progress 'downloading' $release.Payload.version | Out-Null }
        [CompanyUpdater.Control]::ThrowIfCancelled()
        Save-CompanyDownload $release.Url $download $release.Payload.bytes
        if ($Progress) { & $Progress 'verifying' $release.Payload.version | Out-Null }
        if ([CompanyUpdater.IO]::Size($download) -ne $release.Payload.bytes -or [CompanyUpdater.IO]::Hash($download) -ine $release.Payload.sha256) { throw 'Downloaded asset integrity failure' }
        $running = if (-not $StageOnly) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        $stage = Join-CompanyPath $versions ('.stage-' + [guid]::NewGuid().ToString('N'))
        Expand-CompanyArchive $download $stage $release.Payload.rootFolder
        Assert-CompanyBundle $stage $release.Payload $keyXml
        [CompanyUpdater.Control]::ThrowIfCancelled()
        $running = if (-not $StageOnly) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        $proofTarget = $target
        Write-CompanyJson ($target + '.release.json') $release.Envelope
        [CompanyUpdater.IO]::MoveFile($download, $target + '.zip')
        $download = $null
        [CompanyUpdater.Control]::ThrowIfCancelled()
        # A complete verified tree becomes visible in one rename; versions are immutable.
        [CompanyUpdater.IO]::MoveDirectory($stage,$target)
        $stage = $null
        $installed = $true
        $running = if (-not $StageOnly) { Get-CompanyRunningBundle $original } else { $null }
        if ($running) { return [string]$running }
        Write-CompanyJson (Join-CompanyPath $cacheRoot 'current.json') @{schema=1;version=$release.Payload.version}
        Write-CompanyUpdateLog $cacheRoot 'update-installed'
        if ($Progress) { & $Progress 'ready' $release.Payload.version | Out-Null }
        return [string]$target
    } catch {
        if ($Progress) { try { & $Progress 'unavailable' $null | Out-Null } catch { } }
        if ($cacheRoot) { Write-CompanyUpdateLog $cacheRoot 'update-deferred-or-rejected' }
        try {
            if ('CompanyUpdater.IO' -as [type]) {
                $running = if (-not ($StageOnly -or $CachedOnly)) { Get-CompanyRunningBundle $original } else { $null }
                if ($running) { return [string]$running }
            }
        } catch { }
        return [string]$fallback
    } finally {
        [CompanyUpdater.Control]::ClearRequest()
        if ($stage) { try { [CompanyUpdater.IO]::DeleteStage($stage) } catch { } }
        if ($download) { try { [CompanyUpdater.IO]::DeleteFile($download) } catch { } }
        if ($proofTarget -and -not $installed) {
            try { [CompanyUpdater.IO]::DeleteFile($proofTarget + '.release.json') } catch { }
            try { [CompanyUpdater.IO]::DeleteFile($proofTarget + '.zip') } catch { }
        }
        if ($locked -and $mutex) { try { $mutex.ReleaseMutex() } catch { } }
        if ($mutex) { $mutex.Dispose() }
    }
}
