# Offline signing only. Passwords are entered directly into the Android SDK tool.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Apk,
    [Parameter(Mandatory)][string]$Keystore,
    [Parameter(Mandatory)][string]$KeyAlias,
    [string]$SdkRoot = $env:ANDROID_HOME
)
$ErrorActionPreference = 'Stop'
if (!$SdkRoot) { throw 'Set ANDROID_HOME to your Android SDK.' }
$tools = Join-Path $SdkRoot 'build-tools\35.0.0'
$aapt = Join-Path $tools 'aapt.exe'
$align = Join-Path $tools 'zipalign.exe'
$signer = Join-Path $tools 'apksigner.bat'
foreach ($file in $Apk, $Keystore, $aapt, $align, $signer) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing input: $file" }
}
$inputApk = (Get-Item -LiteralPath $Apk).FullName
$destination = Join-Path (Split-Path $inputApk) 'Cube-GPT-1.2.0-android-arm64.apk'
if (Test-Path -LiteralPath $destination) { throw 'Move the previous signed APK before signing a new candidate.' }
$info = & $aapt dump badging $inputApk
if ($LASTEXITCODE -or !($info -match "^package: name='dev.cube.portable' versionCode='10200' versionName='1\.2\.0'")) { throw 'Wrong app or version.' }
if ($info -match 'application-debuggable|application-testOnly') { throw 'Expected a non-debug release build.' }
if (!($info -match "^native-code: 'arm64-v8a'\s*$")) { throw 'Expected a standalone ARM64 APK.' }
$tmp = New-Item -ItemType Directory -Path (Join-Path (Split-Path $inputApk) ([guid]::NewGuid().ToString()))
try {
    $aligned = Join-Path $tmp.FullName 'aligned.apk'
    $signed = Join-Path $tmp.FullName 'signed.apk'
    & $align -P 16 4 $inputApk $aligned
    if ($LASTEXITCODE) { throw 'Alignment failed.' }
    & $signer sign --ks $Keystore --ks-key-alias $KeyAlias --out $signed $aligned
    if ($LASTEXITCODE) { throw 'Signing failed.' }
    $verified = & $signer verify --verbose --print-certs $signed
    if ($LASTEXITCODE -or !($verified -match 'Verified using v2 scheme .*: true') -or ($verified -match 'CN=Android Debug')) { throw 'Release signature verification failed.' }
    $verified | Select-String 'certificate SHA-256 digest|Verified using v2'
    & $align -c -P 16 4 $signed
    if ($LASTEXITCODE) { throw 'Signed APK alignment failed.' }
    [IO.File]::Move($signed, $destination)
    Get-FileHash -LiteralPath $destination -Algorithm SHA256
} finally {
    Remove-Item -LiteralPath $tmp.FullName -Recurse -Force
}
