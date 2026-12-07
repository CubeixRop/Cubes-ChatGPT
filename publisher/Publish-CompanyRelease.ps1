#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Repository,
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
if ($Draft -and $Publish) { throw 'Use -Draft or -Publish, not both. Draft is the default.' }
if ([string]::IsNullOrWhiteSpace($SigningKeyPath)) { $SigningKeyPath = Get-DefaultSigningKeyPath }
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) { $OutputDirectory = Join-Path $PSScriptRoot ('prepared\' + $Version) }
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
    $hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $zipBytes = (Get-Item -LiteralPath $ZipPath).Length
    $assetName = 'ChatGPT-Company-' + $Version + '-win-x64.zip'
    $tag = 'v' + $Version
    $payload = [ordered]@{
        schema = 1
        version = $Version
        repository = $Repository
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
    $releaseBody = 'Windows x64 company edition with a configured provider, verified startup updates and context compaction every 90 completed turns per chat. No chat history, personal sessions or API credentials are included. Extract the entire ZIP and run START-CHATGPT.cmd. Close the app before changing versions.'
    $metadata = [ordered]@{
        tag_name = $tag
        name = 'ChatGPT Company ' + $Version
        body = $releaseBody
        draft = (-not $Publish)
        prerelease = $false
        repository = $Repository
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
    $apiBase = 'https://api.github.com/repos/' + $Repository
    $release = Invoke-CompanyGitHub -Method GET -Url ($apiBase + '/releases/tags/' + [uri]::EscapeDataString($tag)) -AllowNotFound
    if ($null -ne $release) {
        if (-not $release.draft) { throw 'This version is already published. Build a new version; published releases are never replaced.' }
        if (-not $ReplaceExistingDraftAssets) { throw 'A draft already exists for this version. Choose a new version or explicitly pass -ReplaceExistingDraftAssets.' }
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
    $uploadBase = ($release.upload_url -split '\{')[0]
    $uploadUri = [uri]$uploadBase
    if ($uploadUri.Scheme -cne 'https' -or $uploadUri.Host -ine 'uploads.github.com' -or -not [string]::IsNullOrEmpty($uploadUri.UserInfo)) {
        throw 'GitHub returned an unexpected asset upload endpoint.'
    }
    Write-Host ('Streaming ZIP upload (' + $zipBytes + ' bytes).')
    Invoke-CompanyGitHub -Method POST -Url ($uploadBase + '?name=' + [uri]::EscapeDataString($assetName)) -UploadPath $ZipPath -ContentType 'application/zip' | Out-Null
    Invoke-CompanyGitHub -Method POST -Url ($uploadBase + '?name=company-update.json') -UploadPath $manifestPath -ContentType 'application/json' | Out-Null
    $release = Invoke-CompanyGitHub -Method PATCH -Url ($apiBase + '/releases/' + $release.id) -Body @{
        name = $metadata.name; body = $releaseBody; draft = (-not $Publish); prerelease = $false
    }
    if ($Publish) { Write-Host 'Release published after both assets uploaded.' } else { Write-Host 'Draft release uploaded. Review it in GitHub before publishing.' }
    [pscustomobject]@{ ReleaseUrl = $release.html_url; Draft = $release.draft; Version = $Version; ManifestPath = $manifestPath }
} finally {
    if ($null -ne $client) { $client.Dispose() }
    $token = $null
    if ($tokenPointer -ne [IntPtr]::Zero) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer) }
    if ($null -ne $secureToken) { $secureToken.Dispose() }
}
