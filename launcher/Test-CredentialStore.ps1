param([string]$LibraryPath = (Join-Path $PSScriptRoot 'CredentialStore.test.dll'))
$ErrorActionPreference = 'Stop'
Add-Type -Path $LibraryPath
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ('CubeGptCredentialTest-' + [Guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($testRoot) | Out-Null
$keyPath = Join-Path $testRoot 'synthetic.dpapi'
$counter = 0
function Assert-Test([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
    $script:counter++
}
function Read-SyntheticSecret([string]$Path) {
    $secure = ConvertTo-SecureString ([IO.File]::ReadAllText($Path).Trim())
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer); $secure.Dispose() }
}
try {
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'Missing file accepted'
    $synthetic = 'synthetic-only-CubeGpt-credential-12345'
    [CubeGpt.CredentialStore]::Save($keyPath, $synthetic)
    Assert-Test ([CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'C# write not readable'
    Assert-Test ((Read-SyntheticSecret $keyPath) -ceq $synthetic) 'PowerShell could not decrypt C# output'
    $stored = [IO.File]::ReadAllBytes($keyPath)
    Assert-Test (-not ($stored.Length -ge 3 -and $stored[0] -eq 239 -and $stored[1] -eq 187 -and $stored[2] -eq 191)) 'Unexpected BOM'
    Assert-Test (-not [Text.Encoding]::UTF8.GetString($stored).Contains($synthetic)) 'Unencrypted secret in file'
    Assert-Test ([IO.File]::ReadAllText($keyPath) -cmatch '^[0-9a-f]+$') 'Unexpected ciphertext format'
    $before = [Convert]::ToBase64String($stored)
    foreach ($bad in @('', ' ', "bad key", "bad`nkey", "bad`tkey", ('a' * 8193), ("bad" + [char]0 + 'key'))) {
        $rejected = $false
        try { [CubeGpt.CredentialStore]::Save($keyPath, $bad) } catch { $rejected = $true }
        Assert-Test $rejected 'Invalid input accepted'
        Assert-Test ([Convert]::ToBase64String([IO.File]::ReadAllBytes($keyPath)) -ceq $before) 'Invalid input changed saved key'
    }
    $synthetic = 'synthetic-only-replacement-67890'
    [CubeGpt.CredentialStore]::Save($keyPath, $synthetic)
    Assert-Test ((Read-SyntheticSecret $keyPath) -ceq $synthetic) 'Atomic replacement not readable by PowerShell'
    Assert-Test (@([IO.Directory]::GetFiles($testRoot, '*.tmp')).Count -eq 0) 'Temporary encrypted file remains'
    $synthetic = 'synthetic-only-written-by-PowerShell-13579'
    $secure = ConvertTo-SecureString $synthetic -AsPlainText -Force
    try { $psCipher = ConvertFrom-SecureString $secure } finally { $secure.Dispose() }
    [IO.File]::WriteAllText($keyPath, $psCipher + "`r`n", (New-Object Text.UTF8Encoding($false)))
    Assert-Test ([CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'C# could not read PowerShell ciphertext with legacy newline'
    Assert-Test ((Read-SyntheticSecret $keyPath) -ceq $synthetic) 'PowerShell fixture mismatch'
    [IO.File]::WriteAllText($keyPath, '01000000')
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'Invalid DPAPI data accepted'
    [IO.File]::WriteAllText($keyPath, 'not-hex')
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'Invalid hex accepted'
    [IO.File]::WriteAllText($keyPath, '')
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'Empty file accepted'
    [IO.File]::WriteAllText($keyPath, ('a' * 131073))
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($keyPath)) 'Oversized ciphertext accepted'
    $directoryRejected = $false
    try { [CubeGpt.CredentialStore]::Save($testRoot, $synthetic) } catch { $directoryRejected = $true }
    Assert-Test $directoryRejected 'Directory accepted as credential file'
    Assert-Test (-not [CubeGpt.CredentialStore]::HasUsableKey($testRoot)) 'Directory accepted as existing key'
    [pscustomobject]@{ Result = 'passed'; Assertions = $counter; PowerShellVersion = $PSVersionTable.PSVersion.ToString(); RealCredentialsAccessed = $false; CiphertextFormat = 'PowerShell-compatible DPAPI CurrentUser UTF-16LE hex'; PlaintextOutput = $false } | ConvertTo-Json
} finally {
    $synthetic = $null; $psCipher = $null; $before = $null; $stored = $null
    # Delete only explicitly-created individual test files and the empty test folder.
    if ([IO.File]::Exists($keyPath)) { [IO.File]::Delete($keyPath) }
    if ([IO.Directory]::Exists($testRoot)) { [IO.Directory]::Delete($testRoot, $false) }
}
