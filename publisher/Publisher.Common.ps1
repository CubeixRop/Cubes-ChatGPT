Set-StrictMode -Version Latest

function Get-DefaultSigningKeyPath {
    if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { throw 'LOCALAPPDATA is unavailable. Specify -SigningKeyPath.' }
    return Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-Publisher\release-signing-key.dpapi'
}

function Assert-CompanyVersion {
    param([Parameter(Mandatory = $true)][string]$Value)
    if ($Value -cnotmatch '\A(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8}))?\z') {
        throw 'Version must be three or four numbers, such as 1.1.7 or 1.1.7.5, without a v prefix, suffix, or leading zeros.'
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
    if ($Value -cnotin @('CubeixRop/Cubes-ChatGPT', 'CubeixRop/chatgpt-company-releases')) {
        throw 'Repository does not match the canonical company repository or its legacy update feed.'
    }
}

function Get-CompanyTrustRepository {
    param([Parameter(Mandatory = $true)][string]$Repository)
    Assert-CompanyRepository $Repository
    # This signed identifier is an installed-client compatibility contract, not
    # the current GitHub download location. Do not change it after a rename.
    return 'CubeixRop/chatgpt-company-releases'
}

function Get-CompanyPublishRepositories {
    param([Parameter(Mandatory = $true)][string]$Repository)
    Assert-CompanyRepository $Repository
    if ($Repository -ceq 'CubeixRop/Cubes-ChatGPT') {
        return @('CubeixRop/Cubes-ChatGPT', 'CubeixRop/chatgpt-company-releases')
    }
    return @($Repository)
}

function Assert-CompanyUploadedAsset {
    param($Asset, [string]$Name, [long]$Bytes, [string]$Sha256)
    if ($null -eq $Asset) { throw 'GitHub did not return uploaded asset metadata.' }
    foreach ($field in @('name','state','size','digest')) {
        if ($null -eq $Asset.PSObject.Properties[$field]) { throw 'GitHub uploaded asset metadata is incomplete.' }
    }
    if ($Asset.name -cne $Name -or $Asset.state -cne 'uploaded' -or -not (Test-CompanyManifestInteger $Asset.size) -or $Asset.size -ne $Bytes -or $Asset.digest -cne ('sha256:' + $Sha256)) {
        throw 'GitHub uploaded asset state, size or SHA256 does not match the prepared file. Release remains a draft.'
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

function Assert-CompanyManifestObject {
    param($Value, [string[]]$Required, [string[]]$Optional = @())
    if ($null -eq $Value -or $Value -isnot [pscustomobject]) { throw 'Package manifest must contain JSON objects.' }
    $names = @($Value.PSObject.Properties.Name)
    foreach ($name in $Required) { if ($names -cnotcontains $name) { throw ('Package manifest is missing ' + $name + '.') } }
    foreach ($name in $names) {
        if ($Required -cnotcontains $name -and $Optional -cnotcontains $name) { throw ('Package manifest has an unsupported field: ' + $name + '.') }
    }
}

function Test-CompanyManifestInteger {
    param($Value)
    return ($Value -is [int] -or $Value -is [long])
}

function Get-CompanyReusableDraft {
    param(
        [Parameter(Mandatory = $true)][string]$ApiBase,
        [Parameter(Mandatory = $true)][string]$Tag,
        [switch]$ReplaceExistingDraftAssets
    )
    # GitHub's tag endpoint can return 404 for an untagged draft, even to
    # the authenticated publisher. Search the full authenticated release list
    # before deciding a new release is safe to create.
    $release = Invoke-CompanyGitHub -Method GET -Url ($ApiBase + '/releases/tags/' + [uri]::EscapeDataString($Tag)) -AllowNotFound
    if ($null -eq $release) {
        $matches = New-Object 'System.Collections.Generic.Dictionary[long,System.Object]'
        $page = 1
        do {
            if ($page -gt 1000) { throw 'Release lookup exceeded the pagination limit; no new draft was created.' }
            $items = @(Invoke-CompanyGitHub -Method GET -Url ($ApiBase + '/releases?per_page=100&page=' + $page))
            if ($items.Count -gt 100) { throw 'GitHub returned an unexpected release page; no new draft was created.' }
            foreach ($item in $items) {
                if ($null -ne $item -and $item.PSObject.Properties.Name -ccontains 'tag_name' -and $item.tag_name -ceq $Tag) {
                    if ($null -eq $item.PSObject.Properties['id'] -or -not (Test-CompanyManifestInteger $item.id) -or $item.id -le 0) { throw 'GitHub returned an invalid matching release; no new draft was created.' }
                    $matches[[long]$item.id] = $item
                    if ($matches.Count -gt 1) { throw 'Multiple releases have this exact tag. Resolve the ambiguous drafts in GitHub before retrying; no release was changed.' }
                }
            }
            $page++
        } while ($items.Count -eq 100)
        if ($matches.Count -eq 1) { $release = @($matches.Values)[0] }
    }
    if ($null -ne $release) {
        if ($null -eq $release.PSObject.Properties['tag_name'] -or $release.tag_name -cne $Tag -or $null -eq $release.PSObject.Properties['draft'] -or $release.draft -isnot [bool] -or $null -eq $release.PSObject.Properties['id'] -or -not (Test-CompanyManifestInteger $release.id) -or $release.id -le 0) { throw 'GitHub returned an unexpected release; no release was changed.' }
        if (-not $release.draft) { throw 'This version is already published. Build a new version; published releases are never replaced.' }
        if (-not $ReplaceExistingDraftAssets) { throw 'A draft already exists for this version. Choose a new version or explicitly pass -ReplaceExistingDraftAssets.' }
    }
    return $release
}

function Set-CompanyReleaseState {
    param(
        [Parameter(Mandatory = $true)][string]$ApiBase,
        [Parameter(Mandatory = $true)][long]$ReleaseId,
        [Parameter(Mandatory = $true)][string]$Tag,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$ReleaseBody,
        [switch]$Publish
    )
    if ($ReleaseId -le 0 -or $Tag -cnotmatch '\Av(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2,3}\z') { throw 'Invalid release ID or tag for the final release update.' }
    $expectedDraft = -not $Publish
    # GitHub can replace an untagged draft's tag when it is omitted from PATCH.
    # Pin the exact version on both draft edits and explicit publication.
    $release = Invoke-CompanyGitHub -Method PATCH -Url ($ApiBase + '/releases/' + $ReleaseId) -Body @{
        tag_name = $Tag; name = $Name; body = $ReleaseBody; draft = $expectedDraft; prerelease = $false
    }
    if ($null -eq $release -or $null -eq $release.PSObject.Properties['id'] -or $release.id -ne $ReleaseId -or $null -eq $release.PSObject.Properties['tag_name'] -or $release.tag_name -cne $Tag -or $null -eq $release.PSObject.Properties['draft'] -or $release.draft -isnot [bool] -or $release.draft -ne $expectedDraft) {
        throw 'GitHub final release response did not preserve the requested tag and draft state. The update may have committed; inspect the release before retrying.'
    }
    return $release
}

function Assert-CompanyPackageManifest {
    param($Archive, [string]$Version)
    $prefix = 'ChatGPT-Company/'
    $manifestEntry = $Archive.GetEntry($prefix + 'PACKAGE-MANIFEST.json')
    if ($null -eq $manifestEntry) { throw 'ZIP must contain PACKAGE-MANIFEST.json; regenerate it after all package changes and before creating the ZIP.' }
    $manifest = Read-CompanyZipText -Entry $manifestEntry -MaximumBytes 33554432 | ConvertFrom-Json -ErrorAction Stop
    Assert-CompanyManifestObject $manifest @('files') @('schema','package','version','app_version','primary_runtime_version','privacy')
    if ($manifest.PSObject.Properties.Name -ccontains 'schema') {
        if (-not (Test-CompanyManifestInteger $manifest.schema) -or $manifest.schema -ne 1) { throw 'Package manifest schema must be 1.' }
    }
    if ($manifest.PSObject.Properties.Name -ccontains 'version') {
        if ($manifest.version -isnot [string] -or $manifest.version -cne $Version) { throw 'Package manifest version does not match this release; regenerate PACKAGE-MANIFEST.json.' }
    }
    if ($manifest.PSObject.Properties.Name -ccontains 'package') {
        if ($manifest.package -cne 'ChatGPT-Company') { throw 'Package manifest package does not match ChatGPT-Company.' }
    }
    if ($manifest.PSObject.Properties.Name -ccontains 'privacy') {
        Assert-CompanyManifestObject $manifest.privacy @('profile_data_included','api_key_included','github_token_included')
        foreach ($field in @('profile_data_included','api_key_included','github_token_included')) {
            if ($manifest.privacy.$field -isnot [bool] -or $manifest.privacy.$field) { throw 'Package manifest privacy fields must be false; audit and remove private data before publishing.' }
        }
    }
    if ($manifest.files -isnot [array] -or $manifest.files.Count -eq 0 -or $manifest.files.Count -gt 50000) { throw 'Package manifest files must be a nonempty inventory of at most 50000 files.' }
    $actual = New-Object 'System.Collections.Generic.Dictionary[string,System.Object]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($entry in $Archive.Entries) {
        if ($entry.FullName.EndsWith('/')) { continue }
        $relative = $entry.FullName.Substring($prefix.Length)
        if ($relative -cne 'PACKAGE-MANIFEST.json') { $actual.Add($relative, $entry) }
    }
    $listed = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($item in $manifest.files) {
        Assert-CompanyManifestObject $item @('path','bytes','sha256')
        $path = $item.path
        if ($path -isnot [string] -or [string]::IsNullOrWhiteSpace($path) -or $path.Contains('\') -or $path.Contains(':') -or $path -match '[\x00-\x1f<>"|?*]' -or $path.Length -gt 30000) { throw 'Package manifest contains an unsafe relative path.' }
        foreach ($part in $path.Split('/')) {
            if ($part -in @('', '.', '..') -or $part.EndsWith('.') -or $part.EndsWith(' ') -or $part -match '^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)') { throw 'Package manifest contains an unsafe relative path.' }
        }
        if ($path -ieq 'PACKAGE-MANIFEST.json' -or -not $listed.Add($path)) { throw 'Package manifest contains duplicate paths or lists itself.' }
        if (-not (Test-CompanyManifestInteger $item.bytes) -or $item.bytes -lt 0 -or $item.bytes -gt 6442450944) { throw 'Package manifest contains an invalid byte length.' }
        if ($item.sha256 -isnot [string] -or $item.sha256 -cnotmatch '^[a-fA-F0-9]{64}$') { throw 'Package manifest contains an invalid SHA256 hash.' }
        if (-not $actual.ContainsKey($path)) { throw 'Package manifest inventory does not match the ZIP files.' }
        $entry = $actual[$path]
        if ($entry.Length -ne $item.bytes) { throw 'Package manifest byte length does not match a ZIP file; regenerate PACKAGE-MANIFEST.json.' }
        $stream = $entry.Open()
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','').ToLowerInvariant() }
        finally { $sha.Dispose(); $stream.Dispose() }
        if ($hash -ine $item.sha256) { throw 'Package manifest SHA256 does not match a ZIP file; regenerate PACKAGE-MANIFEST.json.' }
    }
    if ($listed.Count -ne $actual.Count) { throw 'Package manifest inventory does not match the ZIP files; regenerate PACKAGE-MANIFEST.json.' }
    foreach ($required in @('app/ChatGPT.exe','primary-runtime/runtime.json','Start-Company.ps1','Company-Update.ps1','update-settings.json','release-public-key.xml')) {
        if (-not $listed.Contains($required)) { throw ('Package manifest is missing a required application file: ' + $required + '.') }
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
        if ($archive.Entries.Count -gt 50000) { throw 'Release ZIP exceeds the updater entry limit.' }
        $expandedBytes = [long]0
        foreach ($entry in $archive.Entries) {
            $name = $entry.FullName
            if ($name.Contains('\') -or $name.EndsWith('//')) { throw 'Every ZIP entry must use safe forward-slash paths under the root folder.' }
            if (-not $paths.Add($name.TrimEnd('/'))) { throw 'ZIP contains duplicate entry paths.' }
            $segments = $name.TrimEnd('/').Split('/')
            if ($segments[0] -cne 'ChatGPT-Company' -or $name.Contains(':') -or $segments -contains '..' -or $segments -contains '.' -or $segments -contains '') {
                throw 'Every ZIP entry must be safely contained in the ChatGPT-Company root folder.'
            }
            if ((($entry.ExternalAttributes -shr 16) -band 61440) -eq 40960) { throw 'Release ZIP must contain regular files, not symbolic links.' }
            if (($entry.ExternalAttributes -band 1024) -ne 0) { throw 'Release ZIP must not contain reparse points.' }
            $expandedBytes += $entry.Length
            if ($expandedBytes -gt 6442450944) { throw 'Release ZIP exceeds the updater expanded size limit.' }
            if ($name -ceq 'ChatGPT-Company/update-settings.json') { $settingsEntry = $entry }
            if ($name -ceq 'ChatGPT-Company/release-public-key.xml') { $publicEntry = $entry }
        }
        if ($null -eq $settingsEntry -or $null -eq $publicEntry) { throw 'ZIP must contain update-settings.json and release-public-key.xml directly under ChatGPT-Company.' }
        $settings = Read-CompanyZipText -Entry $settingsEntry | ConvertFrom-Json -ErrorAction Stop
        foreach ($property in @('schema', 'repository', 'version')) {
            if ($null -eq $settings.PSObject.Properties[$property]) { throw ('ZIP updater settings are missing ' + $property + '.') }
        }
        $trustRepository = Get-CompanyTrustRepository $Repository
        if ($settings.schema -ne 1 -or $settings.repository -cne $trustRepository -or $settings.version -cne $Version) {
            throw 'ZIP updater schema, pinned repository, or bundled version does not match this release.'
        }
        $publicKey = New-CompanyRsa
        $publicKey.FromXmlString((Read-CompanyZipText -Entry $publicEntry -MaximumBytes 32768))
        if (-not $publicKey.PublicOnly) { throw 'ZIP public-key file must not contain a private key.' }
        if ($publicKey.ToXmlString($false) -cne $SigningKey.ToXmlString($false)) {
            throw 'ZIP updater public key does not match the publisher signing key.'
        }
        Assert-CompanyPackageManifest -Archive $archive -Version $Version
    } finally {
        if ($null -ne $publicKey) { $publicKey.Dispose() }
        $archive.Dispose()
    }
}
