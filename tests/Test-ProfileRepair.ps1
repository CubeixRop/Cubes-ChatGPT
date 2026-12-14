param([string]$PythonPath = (Get-Command python -ErrorAction Stop).Source)
$ErrorActionPreference = 'Stop'
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
$clientRoot = Join-Path $PSScriptRoot '..\client'
. (Join-Path $clientRoot 'Company-ProfileRepair.ps1')
$script:checks = 0
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ('company-profile-test-' + [Guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($testRoot) | Out-Null
$utf8 = New-Object Text.UTF8Encoding($false)
function Assert-Repair([bool]$Condition, [string]$Name) {
    if (-not $Condition) { throw ('FAILED: ' + $Name) }
    $script:checks++
}
function New-TestProfile([string]$Name, [string]$Text) {
    $path = Join-Path $testRoot ($Name + '.toml')
    [IO.File]::WriteAllText($path, $Text, $utf8)
    return $path
}
function Invoke-TestRepair([string]$Path, [bool]$Managed = $false) {
    return Update-CompanyProfileConfig -ConfigPath $Path -PythonPath $PythonPath -ManagedAuth:$Managed
}
function Assert-FailedUnchanged([string]$Path, [string]$Label) {
    $original = [IO.File]::ReadAllText($Path)
    $failed = $false
    try { Invoke-TestRepair $Path $true | Out-Null } catch {
        $failed = $true
        Assert-Repair ($_.Exception.Message -notmatch 'fixture-private-value|sk-test') ($Label + ' fixed diagnostic')
    }
    Assert-Repair $failed ($Label + ' rejected')
    Assert-Repair ([IO.File]::ReadAllText($Path) -ceq $original) ($Label + ' did not mutate')
    Assert-Repair (@(Get-ChildItem -LiteralPath $testRoot -Filter ((Split-Path $Path -Leaf) + '*.dpapi')).Count -eq 0) ($Label + ' no backup needed')
}
try {
    # A new installation copies this exact shipped template. Validate its parsed
    # destination through the production parser; do not read a user's profile.
    $template = [IO.File]::ReadAllText((Join-Path $clientRoot 'company-config.toml'))
    $path = New-TestProfile 'fresh-xingchi' $template
    $freshInfo = Get-CompanyProfileProvider -ConfigPath $path -PythonPath $PythonPath
    Assert-Repair ($freshInfo.Applies -and $freshInfo.BrokerEligible) 'fresh Xingchi profile uses managed broker configuration'
    Assert-Repair ($freshInfo.BaseUrl -ceq 'https://api.xingchiapi.com/v1') 'fresh installation targets Xingchi'
    Assert-Repair ($freshInfo.AuthKind -eq 'Environment' -and $freshInfo.EnvKey -ceq 'OPENAI_API_KEY' -and -not $freshInfo.SecureKey) 'fresh installation contains no credential'
    Assert-Repair ($template.Contains('name = "Xingchi"') -and $template.Contains('model_catalog_url = "https://api.xingchiapi.com/v1/models"')) 'fresh display name and catalog match Xingchi endpoint'
    $result = Invoke-TestRepair $path $true
    Assert-Repair (-not $result.Changed -and [IO.File]::ReadAllText($path) -ceq $template) 'fresh managed setup preserves exact Xingchi defaults'

    # An upgrade must not redirect an explicitly configured provider to the new
    # default. Force a real supported migration while retaining both URLs.
    $upstream = $template.Replace('api.xingchiapi.com', 'api.openai.com').Replace('name = "Xingchi"', 'name = "Existing provider"').Replace('request_max_retries = 4', 'request_max_retries = 1')
    $path = New-TestProfile 'existing-openai' $upstream
    $result = Invoke-TestRepair $path $true
    $upgradedInfo = Get-CompanyProfileProvider -ConfigPath $path -PythonPath $PythonPath
    $upgradedText = [IO.File]::ReadAllText($path)
    Assert-Repair $result.Changed 'existing provider fixture actually migrated'
    Assert-Repair ($upgradedInfo.BaseUrl -ceq 'https://api.openai.com/v1') 'upgrade preserves existing nondefault provider endpoint'
    Assert-Repair ($upgradedText.Contains('model_catalog_url = "https://api.openai.com/v1/models"') -and $upgradedText.Contains('name = "Existing provider"')) 'upgrade preserves existing catalog and provider name'

    # Recovery is explicitly requested; normal upgrades above preserve OpenAI.
    # A 1.1.6 config-only edit is insufficient because its launcher helper
    # rewrites Xingchi back to OpenAI. The repair is run from verified 1.1.7.
    $companyRoot = Join-Path $testRoot 'company-116'
    $companyConfig = Join-Path $companyRoot 'Home\.codex\config.toml'
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($companyConfig)) | Out-Null
    $faulty116 = $template.Replace('api.xingchiapi.com','api.openai.com').Replace('name = "Xingchi"','name = "OpenAI"')
    $faulty116 = [regex]::Replace($faulty116, '(?m)^supports_websockets = false\r?\n', '')
    [IO.File]::WriteAllText($companyConfig,$faulty116,$utf8)
    $known116 = Get-CompanyProfileProvider -ConfigPath $companyConfig -PythonPath $PythonPath
    Assert-Repair $known116.Legacy116Provider 'exact released 1.1.6 provider default is recognized for automatic correction'
    foreach ($custom116Text in @($faulty116.Replace('env_key = "OPENAI_API_KEY"','env_key = "MY_COMPANY_KEY"'), $faulty116.Replace('name = "OpenAI"','name = "Other provider"'), $faulty116.Replace('model = "gpt-6.1-sol"','model = "another-model"'), $faulty116.Replace('wire_api = "responses"',('wire_api = "responses"'+"`n"+'custom_field = "preserve"')))) {
        $custom116Path = New-TestProfile ('not-116-'+[Guid]::NewGuid().ToString('N')) $custom116Text
        $custom116Info = Get-CompanyProfileProvider -ConfigPath $custom116Path -PythonPath $PythonPath
        Assert-Repair (-not $custom116Info.Legacy116Provider) 'custom authentication, name, model or provider fields do not match automatic correction'
    }
    $historyPath = Join-Path $companyRoot 'Home\.codex\fixture-history.jsonl'
    [IO.File]::WriteAllText($historyPath,'synthetic history must stay byte-identical',$utf8)
    $keyPath = Join-Path $companyRoot 'openai-api-key.dpapi'
    [IO.File]::WriteAllBytes($keyPath,[byte[]](1,2,3,4))
    $result = Repair-CompanyXingchiProvider -CompanyDataDirectory $companyRoot -PythonPath $PythonPath
    $fixed116 = [IO.File]::ReadAllText($companyConfig)
    Assert-Repair ($result.Changed -and $fixed116.Contains('base_url = "https://api.xingchiapi.com/v1"') -and $fixed116.Contains('model_catalog_url = "https://api.xingchiapi.com/v1/models"')) 'explicit 1.1.6 repair corrects both provider URLs'
    Assert-Repair ($fixed116.Contains('name = "Xingchi"') -and $fixed116.Contains('model_provider = "OpenAI"')) 'repair corrects display name and preserves provider identifier'
    Assert-Repair ($fixed116.Contains('sandbox_mode = "danger-full-access"') -and $fixed116.Contains('model = "gpt-6.1-sol"')) 'repair preserves model and full access'
    Assert-Repair ([IO.File]::ReadAllText($historyPath) -ceq 'synthetic history must stay byte-identical' -and [Convert]::ToBase64String([IO.File]::ReadAllBytes($keyPath)) -ceq 'AQIDBA==') 'repair leaves history and encrypted legacy credential bytes untouched'
    $restoredBytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($result.BackupPath),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    try { Assert-Repair ([Text.Encoding]::UTF8.GetString($restoredBytes) -ceq $faulty116) 'explicit repair retains an exact CurrentUser DPAPI backup' }
    finally { [Array]::Clear($restoredBytes,0,$restoredBytes.Length) }
    $repeat = Repair-CompanyXingchiProvider -CompanyDataDirectory $companyRoot -PythonPath $PythonPath
    Assert-Repair (-not $repeat.Changed -and [IO.File]::ReadAllText($companyConfig) -ceq $fixed116) 'repeated Xingchi repair is idempotent'
    # A post-1.1.7 library has endpoint-bound credentials and remote objects.
    [IO.File]::WriteAllText($companyConfig,$faulty116,$utf8)
    $libraryPath = Join-Path $companyRoot 'api-keys.dpapi'
    [IO.File]::WriteAllBytes($libraryPath,[byte[]](4,3,2,1))
    $failed = $false
    try { Repair-CompanyXingchiProvider -CompanyDataDirectory $companyRoot -PythonPath $PythonPath | Out-Null } catch { $failed = $true }
    Assert-Repair ($failed -and [IO.File]::ReadAllText($companyConfig) -ceq $faulty116 -and [Convert]::ToBase64String([IO.File]::ReadAllBytes($libraryPath)) -ceq 'BAMCAQ==') 'repair refuses to rebind an existing library and preserves all bytes'
    [IO.File]::Delete($libraryPath)
    $customCatalog = $faulty116.Replace('https://api.openai.com/v1/models','https://catalog.example/models')
    [IO.File]::WriteAllText($companyConfig,$customCatalog,$utf8)
    $custom116 = Get-CompanyProfileProvider -ConfigPath $companyConfig -PythonPath $PythonPath
    Assert-Repair (-not $custom116.Legacy116Provider) 'custom catalog does not match automatic 1.1.6 correction'
    $failed = $false
    try { Repair-CompanyXingchiProvider -CompanyDataDirectory $companyRoot -PythonPath $PythonPath | Out-Null } catch { $failed = $true }
    Assert-Repair ($failed -and [IO.File]::ReadAllText($companyConfig) -ceq $customCatalog) 'repair refuses a custom catalog instead of guessing'
    $customEndpoint = $faulty116.Replace('https://api.openai.com/v1','https://other.example/v1')
    [IO.File]::WriteAllText($companyConfig,$customEndpoint,$utf8)
    $custom116 = Get-CompanyProfileProvider -ConfigPath $companyConfig -PythonPath $PythonPath
    Assert-Repair (-not $custom116.Legacy116Provider) 'custom endpoint does not match automatic 1.1.6 correction'
    $failed = $false
    try { Repair-CompanyXingchiProvider -CompanyDataDirectory $companyRoot -PythonPath $PythonPath | Out-Null } catch { $failed = $true }
    Assert-Repair ($failed -and [IO.File]::ReadAllText($companyConfig) -ceq $customEndpoint) 'repair refuses unrelated endpoints instead of redirecting credentials'

    $legacy = @'
# preference and credential fixture; never a real provider credential
model = "gpt-6.1-sol"
model_provider = "OpenAI"
model_reasoning_effort = "ultra"
custom_note = """
[model_providers.Wrong]
stream_max_retries = 999
"""
[model_providers.OpenAI]
name = "Company"
base_url = "https://api.xingchiapi.com/v1"
wire_api = "responses"
http_headers = { "x-openai-actor-authorization" = "local-image-extension" }

[desktop]
appearanceTheme = "light"
'@
    $path = New-TestProfile 'legacy' $legacy
    $result = Invoke-TestRepair $path $true
    $changed = [IO.File]::ReadAllText($path)
    Assert-Repair ($result.Changed -and $result.Applies) 'legacy profile migrated'
    $legacyInfo = Get-CompanyProfileProvider -ConfigPath $path -PythonPath $PythonPath
    Assert-Repair ($legacyInfo.BaseUrl -ceq 'https://api.xingchiapi.com/v1') 'upgrade preserves existing Xingchi endpoint'
    Assert-Repair ($changed.Contains('model_reasoning_effort = "ultra"') -and $changed.Contains('appearanceTheme = "light"')) 'personal preferences retained'
    $astraPath = New-TestProfile 'astra-persistent' ($legacy.Replace('gpt-6.1-sol','gpt-6.3-astra').Replace('"ultra"','"persistent"'))
    $astraResult = Invoke-TestRepair $astraPath $true
    $astraText = [IO.File]::ReadAllText($astraPath)
    Assert-Repair ($astraResult.Changed -and $astraText.Contains('model = "gpt-6.3-astra"') -and $astraText.Contains('model_reasoning_effort = "persistent"')) 'profile migration retains Astra Persistent'
    Assert-Repair ($changed.Contains('[model_providers.Wrong]') -and $changed.Contains('stream_max_retries = 999')) 'header-looking multiline text retained'
    foreach ($expected in @('request_max_retries = 4', 'stream_max_retries = 8', 'stream_idle_timeout_ms = 600000', 'requires_openai_auth = false', 'env_key = "OPENAI_API_KEY"')) {
        Assert-Repair ($changed.Contains($expected)) ('managed field ' + $expected.Split('=')[0].Trim())
    }
    Assert-Repair ([IO.File]::Exists($result.BackupPath)) 'encrypted backup created'
    $backupBytes = [IO.File]::ReadAllBytes($result.BackupPath)
    $restoredBytes = [Security.Cryptography.ProtectedData]::Unprotect($backupBytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    try {
        Assert-Repair ([Text.Encoding]::UTF8.GetString($restoredBytes) -ceq $legacy) 'DPAPI backup restores exact original'
        Assert-Repair (-not [Text.Encoding]::UTF8.GetString($backupBytes).Contains('model_provider')) 'backup is not plaintext'
    } finally { [Array]::Clear($restoredBytes, 0, $restoredBytes.Length) }
    $again = Invoke-TestRepair $path $true
    Assert-Repair (-not $again.Changed -and -not $again.BackupPath) 'migration is idempotent'
    Assert-Repair (@(Get-ChildItem -LiteralPath $testRoot -Filter 'legacy.toml*.dpapi').Count -eq 1) 'no repeated backups'

    $personal = @'
model_provider = "OpenAI"
model_reasoning_effort = "max"
[model_providers.OpenAI]
base_url = "https://api.xingchiapi.com/v1"
requires_openai_auth = true
experimental_bearer_token = "fixture-private-value"
request_max_retries = 12 # keep this generous value
stream_max_retries = 16
stream_idle_timeout_ms = 900000
[projects."C:/private/work"]
trust_level = "trusted"
'@
    $path = New-TestProfile 'personal' $personal
    $result = Invoke-TestRepair $path
    Assert-Repair (-not $result.Changed) 'personal generous retry settings unchanged'
    Assert-Repair ([IO.File]::ReadAllText($path) -ceq $personal) 'personal credentials and auth preserved byte-for-byte'
    $result = Invoke-TestRepair $path $true
    $text = [IO.File]::ReadAllText($path)
    Assert-Repair ($text.Contains('experimental_bearer_token = "fixture-private-value"')) 'managed migration retains explicit inline key'
    Assert-Repair (-not $text.Contains('env_key =')) 'no competing env key added to inline credentials'
    Assert-Repair ($text.Contains('requires_openai_auth = false')) 'managed provider does not require unrelated account sign-in'
    Assert-Repair ($text.Contains('request_max_retries = 12 # keep this generous value')) 'generous value and comment preserved'

    $low = $personal.Replace('request_max_retries = 12', 'request_max_retries = 1').Replace('stream_max_retries = 16','stream_max_retries = 2').Replace('stream_idle_timeout_ms = 900000','stream_idle_timeout_ms = 2000')
    $path = New-TestProfile 'low-values' $low
    Invoke-TestRepair $path | Out-Null
    $text = [IO.File]::ReadAllText($path)
    Assert-Repair ($text.Contains('request_max_retries = 4 # keep this generous value')) 'low retry upgraded while comment retained'
    Assert-Repair ($text.Contains('requires_openai_auth = true') -and $text.Contains('fixture-private-value')) 'nonmanaged migration does not change auth'
    $info = Get-CompanyProfileProvider -ConfigPath $path -PythonPath $PythonPath
    Assert-Repair ($info.AuthKind -eq 'InlineBearer' -and $info.SecureKey -is [Security.SecureString]) 'inline credential exposed only as SecureString'
    $selected = Get-CompanyPreflightKey -ProviderInfo $info
    Assert-Repair ($selected -is [Security.SecureString]) 'inline preflight key selected'
    $selected.Dispose(); $info.SecureKey.Dispose()

    foreach ($other in @('https://other.example/v1','http://api.xingchiapi.com/v1','https://api.xingchiapi.com.evil.example/v1','https://api.xingchiapi.com/v1?forward=1','https://wrong@api.xingchiapi.com/v1','https://api.xingchiapi.com:444/v1')) {
        $source = $legacy.Replace('https://api.xingchiapi.com/v1', $other)
        $path = New-TestProfile ('other-' + [Guid]::NewGuid().ToString('N')) $source
        $result = Invoke-TestRepair $path $true
        Assert-Repair (-not $result.Applies -and -not $result.Changed -and [IO.File]::ReadAllText($path) -ceq $source) 'other destination stays untouched'
    }
    $quoted = @'
model_provider = "Company.Custom"
[ model_providers . "Company.Custom" ] # explicit quoted table
base_url = "https://api.xingchiapi.com/v1/"
env_key = "MY_COMPANY_KEY"
requires_openai_auth = false
"stream_max_retries" = 2 # preserve quoted key
[unrelated]
env_key = "ANOTHER_KEY"
'@
    $path = New-TestProfile 'quoted' ($quoted.Replace("`r`n","`n").Replace("`n","`r`n"))
    $result = Invoke-TestRepair $path $true
    $text = [IO.File]::ReadAllText($path)
    Assert-Repair ($result.Changed -and $text.Contains('"stream_max_retries" = 8 # preserve quoted key')) 'quoted table and managed key supported'
    Assert-Repair ($text.Contains('env_key = "MY_COMPANY_KEY"') -and $text.Contains('env_key = "ANOTHER_KEY"')) 'custom environment key and unrelated table preserved'
    Assert-Repair (-not [regex]::IsMatch($text, '(?<!\r)\n')) 'CRLF preserved'

    $commandAuth = @'
model_provider = "OpenAI"
[model_providers.OpenAI]
base_url = "https://api.xingchiapi.com/v1"
[model_providers.OpenAI.auth]
command = "company-key-helper.exe"
args = ["get-key", "--quiet"]
[desktop]
appearanceTheme = "light"
'@
    $path = New-TestProfile 'command-auth' $commandAuth
    $result = Invoke-TestRepair $path $true
    $text = [IO.File]::ReadAllText($path)
    Assert-Repair ($result.AuthKind -eq 'Command' -and -not $text.Contains('env_key =')) 'command-based authentication remains exclusive'
    Assert-Repair ($text.Contains('command = "company-key-helper.exe"') -and $text.Contains('args = ["get-key", "--quiet"]')) 'auth command and args retained without execution'
    $unicodeText = $legacy.Replace('appearanceTheme = "light"', ('appearanceTheme = "light"' + "`n" + 'customLabel = "' + [char]0x4f1a + [char]0x8bdd + '"'))
    $path = New-TestProfile 'unicode' $unicodeText
    Invoke-TestRepair $path $true | Out-Null
    Assert-Repair ([IO.File]::ReadAllText($path).Contains(([string][char]0x4f1a + [char]0x8bdd))) 'UTF-8 preferences survive Windows PowerShell stdin encoding'

    $duplicate = $legacy.Replace('wire_api = "responses"', "wire_api = `"responses`"`nwire_api = `"responses`"")
    Assert-FailedUnchanged (New-TestProfile 'duplicate' $duplicate) 'duplicate TOML key'
    $invalid = $legacy.Replace('wire_api = "responses"', "wire_api = `"responses`"`nstream_max_retries = `"fixture-private-value`"")
    Assert-FailedUnchanged (New-TestProfile 'invalid-retry' $invalid) 'invalid retry type'
    $inline = 'model_provider = "OpenAI"' + "`n" + '[model_providers]' + "`n" + 'OpenAI = { base_url = "https://api.xingchiapi.com/v1", experimental_bearer_token = "fixture-private-value" }'
    Assert-FailedUnchanged (New-TestProfile 'inline-table' $inline) 'ambiguous inline provider migration'

    $headerAuth = $legacy.Replace('http_headers = { "x-openai-actor-authorization" = "local-image-extension" }', 'http_headers = { "Authorization" = "Bearer fixture-private-value" }')
    $path = New-TestProfile 'header-auth' $headerAuth
    $result = Invoke-TestRepair $path $true
    $info = Get-CompanyProfileProvider -ConfigPath $path -PythonPath $PythonPath
    Assert-Repair ($info.AuthKind -eq 'HeaderBearer' -and -not [IO.File]::ReadAllText($path).Contains('env_key =')) 'explicit Authorization header retained without competing key'
    $key = Get-CompanyPreflightKey -ProviderInfo $info
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
    try { Assert-Repair ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) -ceq 'fixture-private-value') 'preflight strips Bearer scheme from header credentials' }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr); $key.Dispose(); $info.SecureKey.Dispose() }

    $parserImplementation = (Get-Command Invoke-CompanyProfileParser).ScriptBlock
    try {
        function Invoke-CompanyProfileParser {
            param([string]$ConfigPath,[string]$PythonPath,[bool]$Migrate,[bool]$ManagedAuth)
            return [PSCustomObject]@{ changed=$true; applies=$true; text='not the current document'; inline_key=''; OriginalSha256='mismatched-source-hash'; provider_id='OpenAI'; env_key=''; auth_kind='Missing' }
        }
        Assert-FailedUnchanged (New-TestProfile 'concurrent-edit' $legacy) 'configuration changed during validation'
    } finally { Set-Item -Path Function:Invoke-CompanyProfileParser -Value $parserImplementation }

    $blockedDestination = $false
    try { Invoke-CompanyPreflightRequest -Uri ([uri]'https://evil.example/v1/models') -BearerKey 'probe-fixture' -TimeoutMilliseconds 1 | Out-Null }
    catch { $blockedDestination = $true }
    Assert-Repair $blockedDestination 'transport refuses credential forwarding to another host before network access'

    # Source credentials are selected from the configuration actually in use,
    # rather than sending a saved company key for a custom environment provider.
    $savedXingchi = [Environment]::GetEnvironmentVariable('XINGCHI_API_KEY','Process')
    $savedCustom = [Environment]::GetEnvironmentVariable('MY_COMPANY_KEY','Process')
    $managed = ConvertTo-SecureString 'managed-fixture' -AsPlainText -Force
    try {
        [Environment]::SetEnvironmentVariable('XINGCHI_API_KEY','stale-fixture','Process')
        [Environment]::SetEnvironmentVariable('MY_COMPANY_KEY','custom-fixture','Process')
        $managedInfo = [PSCustomObject]@{ Applies=$true; AuthKind='Environment'; EnvKey='OPENAI_API_KEY'; SecureKey=$null }
        $key = Get-CompanyPreflightKey -ProviderInfo $managedInfo -ManagedSecureKey $managed
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
        try { Assert-Repair ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) -ceq 'managed-fixture') 'saved managed key wins inherited key' }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr); $key.Dispose() }
        $customInfo = [PSCustomObject]@{ Applies=$true; AuthKind='Environment'; EnvKey='MY_COMPANY_KEY'; SecureKey=$null }
        $key = Get-CompanyPreflightKey -ProviderInfo $customInfo -ManagedSecureKey $managed
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
        try { Assert-Repair ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) -ceq 'custom-fixture') 'custom key selected from its own env variable' }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr); $key.Dispose() }
        [Environment]::SetEnvironmentVariable('MY_COMPANY_KEY',$null,'Process')
        Assert-Repair ($null -eq (Get-CompanyPreflightKey -ProviderInfo $customInfo -ManagedSecureKey $managed)) 'missing custom key does not fall back to different credentials'
        $multi = [PSCustomObject]@{ Applies=$true; AuthKind='Multiple'; EnvKey='MY_COMPANY_KEY'; SecureKey=$null }
        Assert-Repair ($null -eq (Get-CompanyPreflightKey -ProviderInfo $multi -ManagedSecureKey $managed)) 'ambiguous auth is not probed with guessed credentials'
    } finally {
        [Environment]::SetEnvironmentVariable('XINGCHI_API_KEY',$savedXingchi,'Process')
        [Environment]::SetEnvironmentVariable('MY_COMPANY_KEY',$savedCustom,'Process')
        $managed.Dispose()
    }

    $script:requestCount = 0
    $script:mockStatus = 200
    function Invoke-CompanyPreflightRequest {
        param([uri]$Uri, [string]$BearerKey, [int]$TimeoutMilliseconds)
        $script:requestCount++
        Assert-Repair ($Uri.AbsoluteUri -ceq 'https://api.openai.com/v1/models') 'preflight uses only free models endpoint on pinned host'
        Assert-Repair ($BearerKey -ceq 'probe-fixture' -and $TimeoutMilliseconds -eq 12000) 'preflight correct key and bounded timeout'
        return $script:mockStatus
    }
    $probe = ConvertTo-SecureString 'probe-fixture' -AsPlainText -Force
    try {
        foreach ($case in @(@(200,'Valid'),@(401,'Unauthorized'),@(403,'Forbidden'),@(503,'Unavailable'),@(0,'Unavailable'),@(302,'Unavailable'))) {
            $script:mockStatus = $case[0]
            $result = Test-CompanyProviderKey -SecureKey $probe
            Assert-Repair ($result.Status -ceq $case[1]) ('preflight HTTP outcome ' + $case[0])
            Assert-Repair ($result.Message -notmatch 'probe-fixture|fixture-private-value') 'diagnostic contains no key or provider error body'
        }
        $before = $script:requestCount
        $result = Test-CompanyProviderKey
        Assert-Repair ($result.Status -eq 'Missing' -and $script:requestCount -eq $before) 'missing key diagnosed without network request'
        $bad = ConvertTo-SecureString "probe fixture`n" -AsPlainText -Force
        try { $result = Test-CompanyProviderKey -SecureKey $bad }
        finally { $bad.Dispose() }
        Assert-Repair ($result.Status -eq 'Missing' -and $script:requestCount -eq $before) 'invalid key rejected before network request'
    } finally { $probe.Dispose() }

    foreach ($file in @('Company-ProfileRepair.ps1','Start-Company.ps1')) {
        $parseErrors = $null; $tokens = $null
        [void][Management.Automation.Language.Parser]::ParseFile((Join-Path $clientRoot $file), [ref]$tokens, [ref]$parseErrors)
        Assert-Repair ($parseErrors.Count -eq 0) ($file + ' PowerShell syntax')
    }
    $launcher = [IO.File]::ReadAllText((Join-Path $clientRoot 'Start-Company.ps1'))
    Assert-Repair ($launcher.Contains("'Company-ProfileRepair.ps1'")) 'repair helper is required by launcher manifest checks'
    Assert-Repair ($launcher.Contains('Update-CompanyProfileConfig -ConfigPath $config -PythonPath $validatorPython -ManagedAuth')) 'launcher migrates existing company profile'
    Assert-Repair ($launcher.Contains('Start-CompanyBroker $bundle $companyData $providerInfo')) 'launcher starts the request-level manager'
    Assert-Repair (-not $launcher.Contains('Test-CompanyProviderKey -SecureKey $preflightKey')) 'single-key model-list checks do not block pool management at startup'
    Assert-Repair (-not [regex]::IsMatch($launcher, '(?im)^\s*[^#\r\n]*\bRead-Host\b')) 'startup never asks for an API key; managed entry is in the app'
    Write-Output ('PASS: ' + $script:checks + ' offline profile repair assertions; no provider requests or model completions sent.')
} finally {
    # Delete only the isolated directory created by this test, never a profile.
    if ($testRoot.StartsWith([IO.Path]::GetTempPath(),[StringComparison]::OrdinalIgnoreCase) -and (Split-Path $testRoot -Leaf).StartsWith('company-profile-test-')) {
        Remove-Item -LiteralPath $testRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
