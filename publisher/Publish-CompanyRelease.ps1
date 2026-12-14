#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Repository = 'CubeixRop/Cubes-ChatGPT',
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string]$ZipPath,
    [string]$SigningKeyPath,
    [string]$OutputDirectory,
    [switch]$PrepareOnly,
    [switch]$Draft,
    [switch]$Publish,
    [switch]$ReplaceExistingDraftAssets,
    [switch]$ReplacePreparedFiles
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Publisher.Common.ps1')
Assert-CompanyVersion -Value $Version
Assert-CompanyRepository -Value $Repository
$trustRepository = Get-CompanyTrustRepository $Repository
$publishRepositories = @(Get-CompanyPublishRepositories $Repository)
if ($Draft -and $Publish) { throw 'Use -Draft or -Publish, not both. Draft is the default.' }
if ([string]::IsNullOrWhiteSpace($SigningKeyPath)) { $SigningKeyPath = Get-DefaultSigningKeyPath }
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $prepareScope = if ($Repository -ceq 'CubeixRop/Cubes-ChatGPT') { 'canonical' } else { 'legacy' }
    $OutputDirectory = Join-Path $PSScriptRoot ('prepared\' + $prepareScope + '\' + $Version)
}
$ZipPath = (Resolve-Path -LiteralPath $ZipPath -ErrorAction Stop).ProviderPath
if (-not [System.IO.File]::Exists($ZipPath)) { throw 'ZipPath must point to an existing ZIP file.' }
if ([System.IO.Path]::GetExtension($ZipPath) -ine '.zip') { throw 'ZipPath must have a .zip extension.' }
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$manifestPath = Join-Path $OutputDirectory 'company-update.json'
$metadataPath = Join-Path $OutputDirectory 'release-metadata.json'
if (-not $ReplacePreparedFiles -and ([System.IO.File]::Exists($manifestPath) -or [System.IO.File]::Exists($metadataPath))) {
    throw 'Prepared release files already exist. Use a new output directory or explicitly pass -ReplacePreparedFiles.'
}

$rsa = $null
try {
    $rsa = Read-CompanySigningKey -Path $SigningKeyPath
    Assert-CompanyZipSettings -ZipPath $ZipPath -Repository $Repository -Version $Version -SigningKey $rsa
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $releaseArchive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $compactionEntry = $releaseArchive.GetEntry('ChatGPT-Company/compaction-settings.json')
        if ($null -eq $compactionEntry) { throw 'Release ZIP is missing compaction-settings.json.' }
        $compactionSettings = Read-CompanyZipText -Entry $compactionEntry -MaximumBytes 65536 | ConvertFrom-Json -ErrorAction Stop
        if (-not (Test-CompanyManifestInteger $compactionSettings.completedTurnsPerChat) -or $compactionSettings.completedTurnsPerChat -lt 1) {
            throw 'Release ZIP has an invalid completedTurnsPerChat setting.'
        }
        $completedTurnsPerChat = [long]$compactionSettings.completedTurnsPerChat
    } finally {
        $releaseArchive.Dispose()
    }
    $hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $zipBytes = (Get-Item -LiteralPath $ZipPath).Length
    $assetName = 'ChatGPT-Company-' + $Version + '-win-x64.zip'
    $tag = 'v' + $Version
    $payload = [ordered]@{
        schema = 1
        version = $Version
        repository = $trustRepository
        tag = $tag
        asset = $assetName
        sha256 = $hash
        bytes = [long]$zipBytes
        rootFolder = 'ChatGPT-Company'
        minUpdaterVersion = 1
    }
    $payloadBytes = [System.Text.Encoding]::UTF8.GetBytes(($payload | ConvertTo-Json -Compress))
    $sha256Oid = [System.Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256')
    $signature = $rsa.SignData($payloadBytes, $sha256Oid)
    if (-not $rsa.VerifyData($payloadBytes, $sha256Oid, $signature)) { throw 'Generated manifest signature did not verify.' }
    $envelope = [ordered]@{
        schema = 1
        payload = [Convert]::ToBase64String($payloadBytes)
        signature = [Convert]::ToBase64String($signature)
    }
    $releaseBody = @"
Cube-GPT for Windows x64 includes the ChatGPT app, local API key manager, bundled CLI, signed automatic updates, and per-chat context compaction every $completedTurnsPerChat completed turns. The package contains no chat history, personal sessions, API credentials, or GitHub publisher token.

**Set up your API key:** Open Cube-GPT, click the model name beside the message box, choose **Manage API keys**, then **Add API key**. Name the key, paste your Xingchi API key, save it, and assign it as **Primary** for the model. Select a listed model and send a message. Each colleague supplies their own provider key.

[Picture guide](https://github.com/CubeixRop/Cubes-ChatGPT/blob/v$Version/README.md#set-up-astra-and-your-api-key)

Download the one-app EXE and open it. After first setup, launch **ChatGPT.exe** directly. For the full ZIP, extract the complete folder and open **app/ChatGPT.exe**. The bundled CLI is already included.
"@
    $metadata = [ordered]@{
        tag_name = $tag
        name = 'Cube-GPT ' + $Version
        body = $releaseBody
        draft = (-not $Publish)
        prerelease = $false
        repository = $Repository
        publishRepositories = $publishRepositories
        assets = @($assetName, 'company-update.json')
        sha256 = $hash
        bytes = [long]$zipBytes
    }
    Write-CompanyAtomicText -Path $manifestPath -Text ($envelope | ConvertTo-Json -Compress) -Replace:$ReplacePreparedFiles
    Write-CompanyAtomicText -Path $metadataPath -Text ($metadata | ConvertTo-Json -Depth 5) -Replace:$ReplacePreparedFiles
} finally {
    if ($null -ne $rsa) { $rsa.Dispose() }
}
Write-Host ('Prepared signed release ' + $tag + '.')
if ($PrepareOnly) {
    Write-Host 'PrepareOnly: no GitHub connection was made and no token was requested.'
    [pscustomobject]@{ ManifestPath = $manifestPath; MetadataPath = $metadataPath; ZipPath = $ZipPath; AssetName = $assetName; Sha256 = $hash; Bytes = $zipBytes }
    return
}

Add-Type -AssemblyName System.Net.Http
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$token = $env:GH_TOKEN
$secureToken = $null
$tokenPointer = [IntPtr]::Zero
$client = $null

function Invoke-CompanyGitHub {
    param([string]$Method, [string]$Url, $Body, [switch]$AllowNotFound, [string]$UploadPath, [string]$ContentType = 'application/octet-stream')
    $request = New-Object System.Net.Http.HttpRequestMessage
    $request.Method = New-Object System.Net.Http.HttpMethod($Method)
    $request.RequestUri = [uri]$Url
    $response = $null
    $stream = $null
    try {
        if ($UploadPath) {
            $stream = [System.IO.File]::Open($UploadPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
            $request.Content = New-Object System.Net.Http.StreamContent($stream)
            $request.Content.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue($ContentType)
            $request.Content.Headers.ContentLength = $stream.Length
        } elseif ($null -ne $Body) {
            $request.Content = New-Object System.Net.Http.StringContent(($Body | ConvertTo-Json -Depth 8 -Compress), [System.Text.Encoding]::UTF8, 'application/json')
        }
        $response = $client.SendAsync($request, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        if ($AllowNotFound -and [int]$response.StatusCode -eq 404) { return $null }
        if (-not $response.IsSuccessStatusCode) {
            throw ('GitHub ' + $Method + ' request failed: HTTP ' + [int]$response.StatusCode + ' (' + $response.ReasonPhrase + '). The release remains a draft if it was newly created.')
        }
        $text = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        if (-not [string]::IsNullOrWhiteSpace($text)) { return $text | ConvertFrom-Json -ErrorAction Stop }
    } finally {
        if ($null -ne $response) { $response.Dispose() }
        $request.Dispose()
        if ($null -ne $stream) { $stream.Dispose() }
    }
}

try {
    if ([string]::IsNullOrWhiteSpace($token)) {
        $secureToken = Read-Host 'GitHub token (hidden; used for this run only)' -AsSecureString
        $tokenPointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
        $token = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
    }
    if ([string]::IsNullOrWhiteSpace($token)) { throw 'A GitHub token is required to upload a release.' }
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromHours(2)
    $client.DefaultRequestHeaders.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue('Bearer', $token)
    $client.DefaultRequestHeaders.UserAgent.ParseAdd('ChatGPT-Company-Publisher/1')
    $client.DefaultRequestHeaders.Accept.ParseAdd('application/vnd.github+json')
    $client.DefaultRequestHeaders.Add('X-GitHub-Api-Version', '2022-11-28')
    $targets = @()
    # Resolve every destination before the first mutation. A published or
    # ambiguous destination must not leave a newly created draft elsewhere.
    foreach ($targetRepository in $publishRepositories) {
        $apiBase = 'https://api.github.com/repos/' + $targetRepository
        $release = Get-CompanyReusableDraft -ApiBase $apiBase -Tag $tag -ReplaceExistingDraftAssets:$ReplaceExistingDraftAssets
        $targets += [pscustomobject]@{ Repository=$targetRepository; ApiBase=$apiBase; Release=$release }
    }
    $manifestHash = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $manifestBytes = (Get-Item -LiteralPath $manifestPath).Length
    foreach ($target in $targets) {
        $apiBase = $target.ApiBase
        $release = $target.Release
        if ($null -ne $release) {
            foreach ($asset in @($release.assets)) {
                if ($asset.name -in @($assetName, 'company-update.json')) {
                    Invoke-CompanyGitHub -Method DELETE -Url ($apiBase + '/releases/assets/' + $asset.id) | Out-Null
                }
            }
        } else {
            $release = Invoke-CompanyGitHub -Method POST -Url ($apiBase + '/releases') -Body @{
                tag_name = $tag; name = $metadata.name; body = $releaseBody; draft = $true; prerelease = $false
            }
        }
        $target.Release = $release
        $uploadBase = ($release.upload_url -split '\{')[0]
        $uploadUri = [uri]$uploadBase
        if ($uploadUri.Scheme -cne 'https' -or $uploadUri.Host -cne 'uploads.github.com' -or $uploadUri.Port -ne 443 -or $uploadUri.AbsolutePath -cne ('/repos/' + $target.Repository + '/releases/' + $release.id + '/assets') -or -not [string]::IsNullOrEmpty($uploadUri.UserInfo) -or $uploadUri.Query -or $uploadUri.Fragment) {
            throw 'GitHub returned an unexpected asset upload endpoint.'
        }
        Write-Host ('Streaming ZIP upload to ' + $target.Repository + ' (' + $zipBytes + ' bytes).')
        $uploaded = Invoke-CompanyGitHub -Method POST -Url ($uploadBase + '?name=' + [uri]::EscapeDataString($assetName)) -UploadPath $ZipPath -ContentType 'application/zip'
        Assert-CompanyUploadedAsset $uploaded $assetName $zipBytes $hash
        $uploaded = Invoke-CompanyGitHub -Method POST -Url ($uploadBase + '?name=company-update.json') -UploadPath $manifestPath -ContentType 'application/json'
        Assert-CompanyUploadedAsset $uploaded 'company-update.json' $manifestBytes $manifestHash
    }
    # No feed is published until all required destinations have both exact
    # assets. Publication across two repositories cannot be atomic; if a later
    # PATCH fails, inspect the feeds and finish only the still-draft destination.
    foreach ($target in $targets) {
        $release = Set-CompanyReleaseState -ApiBase $target.ApiBase -ReleaseId $target.Release.id -Tag $tag -Name $metadata.name -ReleaseBody $releaseBody -Publish:$Publish
        [pscustomobject]@{ ReleaseUrl = $release.html_url; Repository=$target.Repository; Draft = $release.draft; Version = $Version; ManifestPath = $manifestPath }
    }
    if ($Publish) { Write-Host 'Required release feeds published after all assets verified.' } else { Write-Host 'Required draft feeds uploaded. Review them in GitHub before publishing.' }
} finally {
    if ($null -ne $client) { $client.Dispose() }
    $token = $null
    if ($tokenPointer -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer) }
    if ($null -ne $secureToken) { $secureToken.Dispose() }
}
