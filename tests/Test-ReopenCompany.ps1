param([string]$Launcher = (Join-Path $PSScriptRoot '..\client\Start-Company.ps1'))
$ErrorActionPreference = 'Stop'
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
$script:Assertions = 0
function Assert([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
    $script:Assertions++
}
$tokens = $null; $errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile((Resolve-Path -LiteralPath $Launcher).Path, [ref]$tokens, [ref]$errors)
Assert ($errors.Count -eq 0) 'Production launcher must parse'
foreach ($name in @('Get-NormalizedPath', 'Get-BundleManifest', 'Get-CompanyProcessProfile', 'Test-CompanyChildProcess', 'Get-CompanyRunningMainProcess', 'Open-CompanyRunningApp', 'Assert-CompanyClosed')) {
    $function = $ast.Find({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }.GetNewClosure(), $true)
    Assert ($null -ne $function) ('Production function missing: ' + $name)
    . ([scriptblock]::Create($function.Extent.Text))
}
$bundleFixture = Join-Path ([IO.Path]::GetTempPath()) ('Cube-GPT-manifest-test-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory((Join-Path $bundleFixture 'app')) | Out-Null
try {
    $payloadPath = Join-Path (Join-Path $bundleFixture 'app') 'ChatGPT.exe'
    $payloadBytes = [Text.Encoding]::UTF8.GetBytes('fixture')
    [IO.File]::WriteAllBytes($payloadPath, $payloadBytes)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $payloadHash = [BitConverter]::ToString($sha.ComputeHash($payloadBytes)).Replace('-', '').ToLowerInvariant() } finally { $sha.Dispose() }
    $row = [ordered]@{ path='app/ChatGPT.exe'; bytes=$payloadBytes.Length; sha256=$payloadHash }
    $manifest = [ordered]@{ schema=1; package='ChatGPT-Company'; version='1.1.8'; files=@($row) }
    $manifestPath = Join-Path $bundleFixture 'PACKAGE-MANIFEST.json'
    [IO.File]::WriteAllText($manifestPath, (ConvertTo-Json -InputObject $manifest -Depth 6 -Compress), (New-Object Text.UTF8Encoding($false)))
    $validManifest = Get-BundleManifest $bundleFixture
    Assert ($validManifest.version -ceq '1.1.8') 'A complete package with matching file hashes must be accepted'

    $alteredBytes = [Text.Encoding]::UTF8.GetBytes('Fixture')
    [IO.File]::WriteAllBytes($payloadPath, $alteredBytes)
    $blocked = $false
    try { Get-BundleManifest $bundleFixture | Out-Null } catch { $blocked = $_.Exception.Message -like '*SHA-256 check*' }
    Assert $blocked 'A same-size package modification must fail its manifest hash check'
    [IO.File]::WriteAllBytes($payloadPath, $payloadBytes)

    [IO.File]::WriteAllText((Join-Path $bundleFixture 'unlisted.txt'), 'unlisted', (New-Object Text.UTF8Encoding($false)))
    $blocked = $false
    try { Get-BundleManifest $bundleFixture | Out-Null } catch { $blocked = $_.Exception.Message -like '*unlisted application file*' }
    Assert $blocked 'An unlisted package file must be rejected'
    [IO.File]::Delete((Join-Path $bundleFixture 'unlisted.txt'))

    $manifest.files = @($row, $row)
    [IO.File]::WriteAllText($manifestPath, (ConvertTo-Json -InputObject $manifest -Depth 6 -Compress), (New-Object Text.UTF8Encoding($false)))
    $blocked = $false
    try { Get-BundleManifest $bundleFixture | Out-Null } catch { $blocked = $_.Exception.Message -like '*duplicate file paths*' }
    Assert $blocked 'Duplicate manifest paths must be rejected'

    $boolRow = [ordered]@{ path='app/ChatGPT.exe'; bytes=$true; sha256=$payloadHash }
    $manifest.files = @($boolRow)
    [IO.File]::WriteAllText($manifestPath, (ConvertTo-Json -InputObject $manifest -Depth 6 -Compress), (New-Object Text.UTF8Encoding($false)))
    $blocked = $false
    try { Get-BundleManifest $bundleFixture | Out-Null } catch { $blocked = $_.Exception.Message -like '*invalid file record*' }
    Assert $blocked 'Boolean file sizes must be rejected'

    $manifest.files = @($row)
    [IO.File]::WriteAllText($manifestPath, (ConvertTo-Json -InputObject $manifest -Depth 6 -Compress), (New-Object Text.UTF8Encoding($false)))
    [IO.File]::Delete($payloadPath)
    $blocked = $false
    try { Get-BundleManifest $bundleFixture | Out-Null } catch { $blocked = $_.Exception.Message -like '*missing one or more inventoried files*' }
    Assert $blocked 'A missing inventoried package file must be rejected'
} finally { Remove-Item -LiteralPath $bundleFixture -Recurse -Force -ErrorAction SilentlyContinue }
$script:Processes = @()
$script:Forwards = @()
function Get-Process { param($Name, $ErrorAction) if ($script:Processes.Count) { return [pscustomobject]@{ Name = 'ChatGPT' } } }
function Get-CimInstance { param($ClassName, $Filter, $ErrorAction) return $script:Processes }
function Start-Process {
    param($FilePath, $ArgumentList, $WorkingDirectory)
    $script:Forwards += [pscustomobject]@{ File = $FilePath; Arguments = $ArgumentList; Directory = $WorkingDirectory; CompanyData = $env:CUBE_GPT_COMPANY_DATA }
}
$profile = 'C:\Users\Test User\AppData\Local\ChatGPT-Company-Xingchi\Profile'
$app = 'C:\CubeGPT\ChatGPT-Company\app\ChatGPT.exe'
$oldApp = 'C:\Old CubeGPT\app\ChatGPT.exe'
function MockProcess([string]$Exe, [string]$Arguments, [int]$ProcessId = 456) { return [pscustomobject]@{ ProcessId = $ProcessId; ExecutablePath = $Exe; CommandLine = ('"' + $Exe + '" ' + $Arguments) } }
Assert ((Get-CompanyProcessProfile ('"' + $app + '" --user-data-dir="' + $profile + '"')) -ceq $profile) 'Quoted profile with spaces must parse'
Assert ((Get-CompanyProcessProfile ('"' + $app + '" --user-data-dir "' + $profile + '"')) -ceq $profile) 'Separated quoted profile must parse'
Assert ((Get-CompanyProcessProfile ('"' + $app + '" "--user-data-dir=' + $profile + '"')) -ceq $profile) 'Electron relaunch quoting the complete profile argument must parse'
Assert ((Get-CompanyProcessProfile '--user-data-dir=C:\Short\Profile') -ceq 'C:\Short\Profile') 'Unquoted short profile must parse'
Assert ($null -eq (Get-CompanyProcessProfile '--note="C:\Short\Profile"')) 'A path mentioned outside the profile flag must not match'

$script:Processes = @(MockProcess $oldApp ('--user-data-dir="' + $profile + '"'))
Assert (Open-CompanyRunningApp -ProfilePath $profile) 'A normal launch must reopen the running company app'
Assert ($script:Forwards.Count -eq 1) 'A normal launch must forward exactly once'
Assert ($script:Forwards[0].File -ceq $oldApp) 'Forward through the running app executable, including an older cached version'
Assert ($script:Forwards[0].Arguments -ceq ('--user-data-dir="' + $profile + '"')) 'Forward the exact company profile'
Assert ($script:Forwards[0].Directory -ceq 'C:\Old CubeGPT\app') 'Use the running app working directory'
Assert ($script:Forwards[0].CompanyData -ceq ([IO.Path]::GetDirectoryName($profile))) 'A forwarded app must inherit its explicit company directory before native bootstrap'
$savedCompanyData = $env:CUBE_GPT_COMPANY_DATA
$env:CUBE_GPT_COMPANY_DATA = 'C:\Unrelated Company'
$null = Open-CompanyRunningApp -ProfilePath $profile
Assert ($script:Forwards[-1].CompanyData -ceq ([IO.Path]::GetDirectoryName($profile))) 'An inherited unrelated company directory must not redirect script forwarding'
Assert ($env:CUBE_GPT_COMPANY_DATA -ceq 'C:\Unrelated Company') 'Forwarding must restore the calling script environment'
[Environment]::SetEnvironmentVariable('CUBE_GPT_COMPANY_DATA', $savedCompanyData, 'Process')

$script:Forwards = @()
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile -ResetApiKey $true)) 'Key reset must not reopen an active app'
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile -CheckUpdates $true)) 'Forced update must not reopen an active app'
Assert ($script:Forwards.Count -eq 0) 'Maintenance modes must not forward'
$blocked = $false
try { Assert-CompanyClosed -AppPath $app -ProfilePath $profile } catch { $blocked = $_.Exception.Message -like 'Close Cube-GPT completely*' }
Assert $blocked 'Maintenance guard must still block the running company profile from a different version'

$script:Processes = @(
    (MockProcess $app ('--user-data-dir="' + $profile + '-other"')),
    (MockProcess $app ('--type=renderer --user-data-dir="' + $profile + '"'))
)
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile)) 'Unrelated profiles and Electron children must not be reopened'
Assert ($script:Forwards.Count -eq 0) 'Unrelated profiles must not receive a forwarding launch'
Assert-CompanyClosed -AppPath $app -ProfilePath $profile
Assert $true 'Explicit other profile on the same executable must not block company startup'

$script:Processes = @((MockProcess $app '--type=gpu-process'), (MockProcess $app '--type=utility'))
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile)) 'Orphaned child processes must not be reopened'
Assert-CompanyClosed -AppPath $app -ProfilePath $profile
Assert $true 'Orphaned children must not trigger the main-app guard'

$script:Processes = @(MockProcess $app '')
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile)) 'An unidentified profile must not be guessed'
$blocked = $false
try { Assert-CompanyClosed -AppPath $app -ProfilePath $profile } catch { $blocked = $true }
Assert $blocked 'Same executable with an unreadable profile must retain the conservative guard'

$OwnerProcessId = 456
$script:DirectLaunchBootstrap = $true
$script:Processes = @(MockProcess $app '')
Assert-CompanyClosed -AppPath $app -ProfilePath $profile
Assert $true 'Direct bootstrap may retain its validated current app process while preparing the broker'
$script:Processes = @(MockProcess $oldApp '')
$blocked = $false
try { Assert-CompanyClosed -AppPath $app -ProfilePath $profile } catch { $blocked = $true }
Assert $blocked 'Direct bootstrap may not exempt a different app path with the owner process id'
$script:DirectLaunchBootstrap = $false
$OwnerProcessId = 0

$script:Processes = @(MockProcess 'C:\Other\OtherApp.exe' ('--user-data-dir="' + $profile + '"'))
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile)) 'A non-ChatGPT executable must not receive a forwarding launch'
$script:Processes = @()
Assert (-not (Open-CompanyRunningApp -ProfilePath $profile)) 'Cold startup must continue normally'

# Run the complete production launcher in a fresh PS5.1 process. Only process
# discovery and Start-Process are mocked; the updater sentinel fails if the
# normal reopening path reaches update or later setup work.
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('Cube-GPT-reopen-test-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($fixture) | Out-Null
$fixtureLauncher = Join-Path $fixture 'Start-Company.ps1'
Copy-Item -LiteralPath $Launcher -Destination $fixtureLauncher
$utf8 = New-Object Text.UTF8Encoding($false)
[IO.File]::WriteAllText((Join-Path $fixture 'Company-Update.ps1'), "[IO.File]::WriteAllText((Join-Path `$env:CUBE_REOPEN_FIXTURE 'mutation.txt'), 'updater reached'); throw 'Reopening must not update'", $utf8)
$harness = @'
param([string]$Mode = 'Normal')
$ErrorActionPreference = 'Stop'
$fixture = $env:CUBE_REOPEN_FIXTURE
$env:LOCALAPPDATA = Join-Path $fixture 'data'
$profile = Join-Path $env:LOCALAPPDATA 'ChatGPT-Company-Xingchi\Profile'
function Get-Process { param($Name, $ErrorAction) return [pscustomobject]@{ Name='ChatGPT' } }
function Get-CimInstance {
    param($ClassName, $Filter, $ErrorAction)
    return [pscustomobject]@{ ExecutablePath='C:\Existing CubeGPT\app\ChatGPT.exe'; CommandLine=('"C:\Existing CubeGPT\app\ChatGPT.exe" --user-data-dir="' + $profile + '"') }
}
function Start-Process {
    param($FilePath, $ArgumentList, $WorkingDirectory)
    $call = [pscustomobject]@{File=$FilePath;Arguments=$ArgumentList;Directory=$WorkingDirectory}
    $callsPath = Join-Path $fixture ('forward-' + $Mode + '.json')
    if ([IO.File]::Exists($callsPath)) { throw 'Duplicate forward' }
    [IO.File]::WriteAllText($callsPath, ($call | ConvertTo-Json -Compress))
}
$launch = @{}
if ($Mode -eq 'ResetApiKey') { $launch.ResetApiKey = $true }
if ($Mode -eq 'CheckUpdates') { $launch.CheckUpdates = $true }
& (Join-Path $fixture 'Start-Company.ps1') @launch
exit $LASTEXITCODE
'@
$harnessPath = Join-Path $fixture 'Run.ps1'
[IO.File]::WriteAllText($harnessPath, $harness, $utf8)
$oldFixture = $env:CUBE_REOPEN_FIXTURE
try {
    $env:CUBE_REOPEN_FIXTURE = $fixture
    $result = & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File $harnessPath 2>&1
    Assert ($LASTEXITCODE -eq 0) ('Complete launcher must exit successfully on reopen: ' + ($result -join ' '))
    Assert ([IO.File]::Exists((Join-Path $fixture 'forward-Normal.json'))) 'Complete launcher must forward to the existing app'
    Assert (-not [IO.File]::Exists((Join-Path $fixture 'mutation.txt'))) 'Reopening must finish before the updater runs'
    Assert (-not [IO.Directory]::Exists((Join-Path $fixture 'data'))) 'Reopening must not write runtime, configuration, credentials or profile directories'
    foreach ($mode in @('ResetApiKey', 'CheckUpdates')) {
        $result = & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File $harnessPath -Mode $mode 2>&1
        Assert ($LASTEXITCODE -eq 1) ($mode + ' must fail while the company app is open')
        Assert (($result -join ' ') -like '*Close Cube-GPT completely*') ($mode + ' must explain that the company app must close')
        Assert (-not [IO.File]::Exists((Join-Path $fixture ('forward-' + $mode + '.json')))) ($mode + ' must not reopen or start another app')
        Assert (-not [IO.File]::Exists((Join-Path $fixture 'mutation.txt'))) ($mode + ' must not run the updater while open')
        Assert (-not [IO.Directory]::Exists((Join-Path $fixture 'data'))) ($mode + ' must not mutate runtime, configuration or credentials while open')
    }
} finally { $env:CUBE_REOPEN_FIXTURE = $oldFixture }
[pscustomobject]@{ result = 'passed'; assertions = $script:Assertions; fixture = $fixture; productionLauncher = (Resolve-Path -LiteralPath $Launcher).Path } | ConvertTo-Json
