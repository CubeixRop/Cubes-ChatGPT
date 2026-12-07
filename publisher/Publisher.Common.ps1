Set-StrictMode -Version Latest

function Get-DefaultSigningKeyPath {
    if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { throw 'LOCALAPPDATA is unavailable. Specify -SigningKeyPath.' }
    return Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-Publisher\release-signing-key.dpapi'
}

function Assert-CompanyVersion {
    param([Parameter(Mandatory = $true)][string]$Value)
    if ($Value -cnotmatch '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$') {
        throw 'Version must be three numbers, such as 1.1.0, without a v prefix, suffix, or leading zeros.'
    }
    foreach ($part in $Value.Split('.')) {
        $number = 0
        if (-not [int]::TryParse($part, [ref]$number)) { throw 'Each version component must fit in a nonnegative 32-bit integer.' }
    }
}

function Assert-CompanyRepository {
    param([Parameter(Mandatory = $true)][string]$Value)
    if ($Value -cnotmatch '^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]+$' -or $Value.Split('/')[1] -in @('.', '..')) {
        throw 'Repository must be an owner/repo GitHub repository name.'
    }
}

function New-CompanyRsa {
    param([int]$KeySize = 4096)
    $parameters = New-Object System.Security.Cryptography.CspParameters
    $parameters.ProviderType = 24 # PROV_RSA_AES supports SHA-256 on Windows PowerShell 5.1.
    $parameters.Flags = [System.Security.Cryptography.CspProviderFlags]::CreateEphemeralKey
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider($KeySize, $parameters)
    $rsa.PersistKeyInCsp = $false
    return $rsa
}

function Read-CompanySigningKey {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not [System.IO.File]::Exists($Path)) {
        throw 'Signing key not found. Run Initialize-ReleaseSigning.ps1 on the Windows account that will publish releases.'
    }
    $secure = $null
    $pointer = [IntPtr]::Zero
    $rsa = $null
    try {
        $encrypted = [System.IO.File]::ReadAllText($Path)
        $secure = ConvertTo-SecureString -String $encrypted -ErrorAction Stop
        $pointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        $xml = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        $rsa = New-CompanyRsa
        $rsa.FromXmlString($xml)
        if ($rsa.PublicOnly) { throw 'The saved signing key does not contain a private key.' }
        return $rsa
    } catch {
        if ($null -ne $rsa) { $rsa.Dispose() }
        throw 'Cannot unlock the release signing key. Use the same Windows account and computer that created it.'
    } finally {
        $xml = $null
        if ($pointer -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
        if ($null -ne $secure) { $secure.Dispose() }
    }
}

function Write-CompanyAtomicText {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Text,
        [switch]$Replace
    )
    $fullPath = [System.IO.Path]::GetFullPath($Path)
    $parent = [System.IO.Path]::GetDirectoryName($fullPath)
    [System.IO.Directory]::CreateDirectory($parent) | Out-Null
    $temporary = Join-Path $parent ('.publisher-' + [guid]::NewGuid().ToString('N') + '.tmp')
    try {
        [System.IO.File]::WriteAllText($temporary, $Text, (New-Object System.Text.UTF8Encoding($false)))
        if ([System.IO.File]::Exists($fullPath)) {
            if (-not $Replace) { throw ('File already exists: ' + $fullPath) }
            [System.IO.File]::Replace($temporary, $fullPath, $null)
        } else {
            [System.IO.File]::Move($temporary, $fullPath)
        }
    } finally {
        if ([System.IO.File]::Exists($temporary)) { [System.IO.File]::Delete($temporary) }
    }
}

function Read-CompanyZipText {
    param([Parameter(Mandatory = $true)]$Entry, [long]$MaximumBytes = 65536)
    if ($Entry.Length -le 0 -or $Entry.Length -gt $MaximumBytes) { throw 'ZIP updater metadata is missing or too large.' }
    $stream = $Entry.Open()
    $reader = $null
    try {
        $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8, $true)
        return $reader.ReadToEnd()
    } finally {
        if ($null -ne $reader) { $reader.Dispose() } else { $stream.Dispose() }
    }
}

function Assert-CompanyZipSettings {
    param(
        [Parameter(Mandatory = $true)][string]$ZipPath,
        [Parameter(Mandatory = $true)][string]$Repository,
        [Parameter(Mandatory = $true)][string]$Version,
        [Parameter(Mandatory = $true)]$SigningKey
    )
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    $publicKey = $null
    try {
        $paths = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
        $settingsEntry = $null
        $publicEntry = $null
        foreach ($entry in $archive.Entries) {
            $name = $entry.FullName.Replace('\', '/')
            if (-not $paths.Add($name)) { throw 'ZIP contains duplicate entry paths.' }
            $segments = $name.TrimEnd('/').Split('/')
            if ($segments[0] -cne 'ChatGPT-Company' -or $name.Contains(':') -or $segments -contains '..' -or $segments -contains '.' -or $segments -contains '') {
                throw 'Every ZIP entry must be safely contained in the ChatGPT-Company root folder.'
            }
            if ((($entry.ExternalAttributes -shr 16) -band 61440) -eq 40960) { throw 'Release ZIP must contain regular files, not symbolic links.' }
            if ($name -ceq 'ChatGPT-Company/update-settings.json') { $settingsEntry = $entry }
            if ($name -ceq 'ChatGPT-Company/release-public-key.xml') { $publicEntry = $entry }
        }
        if ($null -eq $settingsEntry -or $null -eq $publicEntry) { throw 'ZIP must contain update-settings.json and release-public-key.xml directly under ChatGPT-Company.' }
        $settings = Read-CompanyZipText -Entry $settingsEntry | ConvertFrom-Json -ErrorAction Stop
        foreach ($property in @('schema', 'repository', 'version')) {
            if ($null -eq $settings.PSObject.Properties[$property]) { throw ('ZIP updater settings are missing ' + $property + '.') }
        }
        if ($settings.schema -ne 1 -or $settings.repository -ine $Repository -or $settings.version -cne $Version) {
            throw 'ZIP updater schema, pinned repository, or bundled version does not match this release.'
        }
        $publicKey = New-CompanyRsa
        $publicKey.FromXmlString((Read-CompanyZipText -Entry $publicEntry -MaximumBytes 32768))
        if (-not $publicKey.PublicOnly) { throw 'ZIP public-key file must not contain a private key.' }
        if ($publicKey.ToXmlString($false) -cne $SigningKey.ToXmlString($false)) {
            throw 'ZIP updater public key does not match the publisher signing key.'
        }
    } finally {
        if ($null -ne $publicKey) { $publicKey.Dispose() }
        $archive.Dispose()
    }
}
