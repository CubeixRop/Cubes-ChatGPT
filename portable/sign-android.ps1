# Offline signing only. Use a protected local password file or the Android SDK prompt.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Apk,
    [Parameter(Mandatory)][string]$Keystore,
    [Parameter(Mandatory)][string]$KeyAlias,
    [string]$PasswordFile,
    [string]$SdkRoot = $env:ANDROID_HOME
)
$ErrorActionPreference = 'Stop'
$certificatePin = '6e4eb00029b4420b886ec954f9071c186eba2a96dd7d02dd8dea30e78fbce251'
if (!$SdkRoot) { throw 'Set ANDROID_HOME to your Android SDK.' }
$tools = Join-Path $SdkRoot 'build-tools\35.0.0'
$aapt = Join-Path $tools 'aapt.exe'
$align = Join-Path $tools 'zipalign.exe'
$signer = Join-Path $tools 'apksigner.bat'
foreach ($file in $Apk, $Keystore, $aapt, $align, $signer) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing input: $file" }
}
$inputApk = (Get-Item -LiteralPath $Apk).FullName
$destination = Join-Path (Split-Path $inputApk) 'Cube-GPT-1.2.3-android-arm64.apk'
if (Test-Path -LiteralPath $destination) { throw 'Move the previous signed APK before signing a new candidate.' }
$info = & $aapt dump badging $inputApk
if ($LASTEXITCODE -or !($info -match "^package: name='dev.cube.portable' versionCode='10203' versionName='1\.2\.3'")) { throw 'Wrong app or version.' }
if ($info -match 'application-debuggable|application-testOnly') { throw 'Expected a non-debug release build.' }
if (!($info -match "^native-code: 'arm64-v8a'\s*$")) { throw 'Expected a standalone ARM64 APK.' }
$tmp = New-Item -ItemType Directory -Path (Join-Path (Split-Path $inputApk) ([guid]::NewGuid().ToString()))
try {
    $aligned = Join-Path $tmp.FullName 'aligned.apk'
    $signed = Join-Path $tmp.FullName 'signed.apk'
    & $align -P 16 4 $inputApk $aligned
    if ($LASTEXITCODE) { throw 'Alignment failed.' }
    $signArgs = @('sign', '--ks', $Keystore, '--ks-key-alias', $KeyAlias, '--out', $signed)
    if ($PasswordFile) {
        # Only the signer reads the password from stdin. Never pass it as a command argument.
        $secret = ConvertTo-SecureString (Get-Content -LiteralPath $PasswordFile -Raw)
        try {
            [Net.NetworkCredential]::new('', $secret).Password | & $signer @signArgs --ks-pass stdin $aligned
        } finally {
            $secret.Dispose()
        }
    } else {
        & $signer @signArgs $aligned
    }
    if ($LASTEXITCODE) { throw 'Signing failed.' }
    $verified = & $signer verify --verbose --print-certs $signed
    if ($LASTEXITCODE -or !($verified -match 'Verified using v2 scheme .*: true') -or ($verified -match 'CN=Android Debug')) { throw 'Release signature verification failed.' }
    $digests = @($verified | ForEach-Object {
        if ($_ -match ' certificate SHA-256 digest: ([0-9a-f]{64})$') { $Matches[1] }
    } | Sort-Object -Unique)
    if (!($verified -match '^Number of signers: 1$') -or $digests.Count -ne 1 -or $digests[0] -ine $certificatePin) {
        throw 'Wrong Android signing certificate. The APK would not update existing installations.'
    }
    $verified | Select-String 'certificate SHA-256 digest|Verified using v2'
    & $align -c -P 16 4 $signed
    if ($LASTEXITCODE) { throw 'Signed APK alignment failed.' }
    [IO.File]::Move($signed, $destination)
    Get-FileHash -LiteralPath $destination -Algorithm SHA256
} finally {
    Remove-Item -LiteralPath $tmp.FullName -Recurse -Force
}
