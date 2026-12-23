# Company-only configuration repair. No chat files are read or copied. The bundled
# Python parser validates TOML before and after a narrowly scoped text migration.
# Credentials travel only through process stdin and in-memory SecureStrings.
$script:CompanyProfileParser = @'
import json, re, sys, tomllib
from urllib.parse import urlsplit

def key_path(value):
    parsed = tomllib.loads(value + ' = 0')
    result = []
    while isinstance(parsed, dict) and len(parsed) == 1:
        key, parsed = next(iter(parsed.items()))
        result.append(key)
    if parsed != 0:
        raise ValueError('unsupported key')
    return result

def outside_comment(value):
    quote = None
    escaped = False
    for i, char in enumerate(value):
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and char == '\\':
                escaped = True
            elif char == quote:
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char == '#':
            return value[:i], value[i:]
    return value, ''

def scan_line(line, state):
    # Track strings and composite values so a header-looking line inside a TOML
    # multiline string/array cannot select the provider section accidentally.
    quote, depth = state
    i = 0
    while i < len(line):
        char = line[i]
        if quote in ('"""', "'''"):
            if quote == '"""' and char == '\\':
                i += 2
                continue
            if line.startswith(quote, i):
                i += 3
                quote = None
                continue
        elif quote:
            if quote == '"' and char == '\\':
                i += 2
                continue
            if char == quote:
                quote = None
        else:
            if char == '#':
                break
            if line.startswith('"""', i) or line.startswith("'''", i):
                quote = line[i:i+3]
                i += 3
                continue
            if char in ('"', "'"):
                quote = char
            elif char in '[{':
                depth += 1
            elif char in ']}':
                depth -= 1
        i += 1
    return quote, depth

def rewrite_top_level(text, desired):
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines(keepends=True)
    state = (None, 0)
    assignments = {}
    first_section = None
    for index, line in enumerate(lines):
        at_top = state == (None, 0)
        if at_top:
            header, _ = outside_comment(line.strip())
            if header.startswith('[') and header.rstrip().endswith(']'):
                if first_section is None:
                    first_section = index
            else:
                match = re.match(r'^(\s*(?:[A-Za-z0-9_-]+|"[^"\r\n]+"|\'[^\'\r\n]+\')\s*=)(.*?)(\r?\n)?$', line)
                if match:
                    path = key_path(match.group(1).rsplit('=', 1)[0].strip())
                    if len(path) == 1 and path[0] in desired:
                        key = path[0]
                        if key in assignments:
                            raise ValueError('duplicate access setting')
                        if scan_line(match.group(2), (None, 0)) != (None, 0):
                            raise ValueError('unsupported access setting value')
                        _, comment = outside_comment(match.group(2))
                        suffix = (' ' + comment) if comment else ''
                        lines[index] = match.group(1) + ' ' + desired[key] + suffix + (match.group(3) or '')
                        assignments[key] = index
        state = scan_line(line, state)
    additions = [key + ' = ' + value + newline for key, value in desired.items() if key not in assignments]
    if additions:
        insert_at = first_section if first_section is not None else len(lines)
        if insert_at and lines[insert_at - 1] and not lines[insert_at - 1].endswith(('\n', '\r')):
            lines[insert_at - 1] += newline
        lines[insert_at:insert_at] = additions
    rewritten = ''.join(lines)
    checked = tomllib.loads(rewritten)
    for key, value in desired.items():
        if checked.get(key) != tomllib.loads('v=' + value)['v']:
            raise ValueError('access setting migration verification failed')
    return rewritten

def add_missing_table_fields(text, path, desired):
    """Add defaults only in an absent or explicit table, leaving custom forms intact."""
    data = tomllib.loads(text)
    current = data
    for part in path:
        if not isinstance(current, dict):
            return text
        current = current.get(part, {})
    if not isinstance(current, dict):
        return text
    missing = {key: value for key, value in desired.items() if key not in current}
    if path == ['agents'] and 'max_threads' in current:
        missing.pop('max_concurrent_threads_per_session', None)
    if not missing:
        return text
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines(keepends=True)
    state = (None, 0)
    insert_at = None
    for index, line in enumerate(lines):
        header, _ = outside_comment(line.strip())
        header = header.rstrip()
        if state == (None, 0) and header.startswith('[') and header.endswith(']'):
            array = header.startswith('[[')
            if not array and key_path(header[1:-1]) == path:
                insert_at = index + 1
                break
            continue
        state = scan_line(line, state)
    additions = ''.join(key + ' = ' + value + newline for key, value in missing.items())
    if insert_at is None:
        # Existing inline/dotted tables may be sealed by TOML. Do not rewrite or
        # redeclare them. Explicit custom configuration remains authoritative.
        if current:
            return text
        candidate = text + (newline if text and not text.endswith(('\n', '\r')) else '') + newline + '[' + '.'.join(path) + ']' + newline + additions
    else:
        if insert_at and not lines[insert_at - 1].endswith(('\n', '\r')):
            lines[insert_at - 1] += newline
        lines[insert_at:insert_at] = [additions]
        candidate = ''.join(lines)
    try:
        checked = tomllib.loads(candidate)
    except tomllib.TOMLDecodeError:
        return text
    expected = tomllib.loads(text)
    target = expected
    for part in path:
        target = target.setdefault(part, {})
    target.update({key: tomllib.loads('v=' + value)['v'] for key, value in missing.items()})
    if checked != expected:
        raise ValueError('agent default migration verification failed')
    return candidate

def add_agent_defaults(text):
    data = tomllib.loads(text)
    agents = data.get('agents', {})
    features = data.get('features', {})
    v2 = features.get('multi_agent_v2') if isinstance(features, dict) else None
    if not isinstance(agents, dict) or agents.get('enabled') is False or (isinstance(features, dict) and features.get('multi_agent') is False) or v2 is False or (isinstance(v2, dict) and v2.get('enabled') is False):
        return text
    if any(key in agents for key in ('max_concurrent_threads_per_session', 'max_threads')) or (isinstance(v2, dict) and 'max_concurrent_threads_per_session' in v2):
        return text
    text = add_missing_table_fields(text, ['agents'], {'enabled': 'true', 'max_concurrent_threads_per_session': '10'})
    # V2 includes the coordinator in its total: 11 slots allow ten children.
    # Inherit the selected model/effort instead of forcing a global model.
    return add_missing_table_fields(text, ['features', 'multi_agent_v2'], {
        'enabled': 'true', 'max_concurrent_threads_per_session': '11',
        'expose_spawn_agent_model_overrides': 'true'})

def migrate(payload):
    text = payload['text']
    original_text = text
    access_mode = payload.get('access_mode') or ''
    if access_mode not in ('', 'full', 'standard'):
        raise ValueError('invalid access mode')
    data = tomllib.loads(text)
    provider_id = data.get('model_provider', 'openai')
    if not isinstance(provider_id, str):
        raise ValueError('model_provider must be a string')
    provider = data.get('model_providers', {}).get(provider_id, {})
    if not isinstance(provider, dict):
        raise ValueError('invalid provider table')
    base = provider.get('base_url', '')
    parsed = urlsplit(base) if isinstance(base, str) else None
    broker_eligible = bool(parsed and parsed.scheme == 'https' and parsed.hostname and parsed.port in (None, 443)
                           and parsed.path.rstrip('/') == '/v1' and not parsed.username and not parsed.password
                           and not parsed.query and not parsed.fragment)
    # Exact managed provider table shipped by the authenticated 1.1.6 release.
    # The company administrator requested correction of this known bad default.
    # Extra/custom provider fields, credentials, catalogs and models do not match.
    legacy_116_fields = {
        'name': 'OpenAI', 'base_url': 'https://api.openai.com/v1',
        'model_catalog_url': 'https://api.openai.com/v1/models', 'wire_api': 'responses',
        'requires_openai_auth': False, 'env_key': 'OPENAI_API_KEY',
        'request_max_retries': 4, 'stream_max_retries': 8, 'stream_idle_timeout_ms': 600000,
        'http_headers': {'x-openai-actor-authorization': 'local-image-extension'},
    }
    legacy_116 = (provider_id == 'OpenAI' and data.get('model') == 'gpt-6.1-sol'
                  and data.get('review_model') == 'gpt-6.1-sol' and provider == legacy_116_fields
                  and all(type(provider[k]) is type(v) for k, v in legacy_116_fields.items()))
    metadata = {'base_url': base if broker_eligible else '', 'default_model': data.get('model', ''),
                'model_catalog_url': provider.get('model_catalog_url', ''),
                'broker_eligible': broker_eligible, 'legacy_116_provider': legacy_116}
    applies = bool(parsed and parsed.scheme == 'https' and parsed.hostname in ('api.openai.com', 'api.xingchiapi.com')
                   and parsed.port in (None, 443) and parsed.path.rstrip('/') == '/v1'
                   and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment)
    if payload.get('repair_xingchi') and not applies:
        raise ValueError('Xingchi repair is limited to the company endpoints')
    if not applies:
        access_status = ''
        if access_mode:
            values = {'sandbox_mode': '"danger-full-access"', 'approval_policy': '"on-request"'} if access_mode == 'full' else {'sandbox_mode': '"workspace-write"', 'approval_policy': '"on-request"'}
            text = rewrite_top_level(text, values)
            access_status = 'FullAccess' if access_mode == 'full' else 'StandardAccess'
        return {'text': text, 'applies': False, 'changed': text != original_text, 'provider_id': provider_id,
                'env_key': '', 'auth_kind': 'OtherProvider', 'inline_key': '', 'access_mode_status': access_status, **metadata}

    # Connection repair must not rewrite the user's model or reasoning effort.
    desired = {}
    if payload.get('repair_xingchi'):
        # Explicit recovery for the released 1.1.6 company-provider bug. That
        # launcher rewrote Xingchi to OpenAI on each launch. Ordinary migration
        # must still preserve the configured provider, including real OpenAI use.
        if parsed.hostname == 'api.openai.com':
            desired['base_url'] = '"https://api.xingchiapi.com/v1"'
        catalog = provider.get('model_catalog_url')
        if catalog in (None, '', 'https://api.openai.com/v1/models', 'https://api.openai.com/v1/models/'):
            desired['model_catalog_url'] = '"https://api.xingchiapi.com/v1/models"'
        elif catalog not in ('https://api.xingchiapi.com/v1/models', 'https://api.xingchiapi.com/v1/models/'):
            raise ValueError('custom model catalogs require manual configuration')
        if provider.get('name') == 'OpenAI':
            desired['name'] = '"Xingchi"'
    if payload.get('migrate'):
        # Preserve the explicitly configured upstream. Broker routing is a
        # process-only override and must never silently switch providers.
        for key, minimum in [('request_max_retries', 4), ('stream_max_retries', 8), ('stream_idle_timeout_ms', 600000)]:
            current = provider.get(key)
            if current is not None and (not isinstance(current, int) or isinstance(current, bool) or current < 0):
                raise ValueError('invalid retry setting')
            if current is None or current < minimum:
                desired[key] = str(minimum)

    env_key = provider.get('env_key', '')
    inline_key = provider.get('experimental_bearer_token', '')
    headers = provider.get('http_headers', {})
    if not isinstance(env_key, str) or not isinstance(inline_key, str) or not isinstance(headers, dict):
        raise ValueError('invalid provider authentication settings')
    env_key = env_key.strip()
    if payload.get('migrate') and payload.get('managed_auth') and env_key == 'XINGCHI_API_KEY':
        desired['env_key'] = '"OPENAI_API_KEY"'
        env_key = 'OPENAI_API_KEY'
    if env_key and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', env_key):
        raise ValueError('invalid key environment variable name')
    auth_headers = {str(k).lower(): v for k, v in headers.items()
                    if str(k).lower() in ('authorization', 'x-api-key', 'x-goog-api-key')}
    env_headers = provider.get('env_http_headers', {})
    if not isinstance(env_headers, dict):
        raise ValueError('invalid provider header environment settings')
    auth_env_headers = {str(k).lower(): v for k, v in env_headers.items()
                        if str(k).lower() in ('authorization', 'x-api-key', 'x-goog-api-key')}
    command_auth = provider.get('auth', {})
    if not isinstance(command_auth, dict):
        raise ValueError('invalid provider auth command settings')
    if payload.get('migrate') and payload.get('managed_auth'):
        if provider.get('requires_openai_auth') is not False:
            desired['requires_openai_auth'] = 'false'
        # Keep explicit custom credentials intact. Only a profile with no usable
        # authentication mechanism receives the launcher's DPAPI-backed env key.
        if not env_key and not inline_key.strip() and not auth_headers and not auth_env_headers and not command_auth:
            desired['env_key'] = '"OPENAI_API_KEY"'
            env_key = 'OPENAI_API_KEY'

    if desired:
        newline = '\r\n' if '\r\n' in text else '\n'
        lines = text.splitlines(keepends=True)
        state = (None, 0)
        active = False
        start = None
        end = len(lines)
        assignments = {}
        for index, line in enumerate(lines):
            at_top = state == (None, 0)
            stripped = line.strip()
            header, _ = outside_comment(stripped)
            if at_top and header.startswith('[') and header.rstrip().endswith(']'):
                raw = header.rstrip()
                array = raw.startswith('[[')
                path = key_path(raw[2:-2] if array else raw[1:-1])
                if active:
                    end = index
                    active = False
                if path == ['model_providers', provider_id] and not array:
                    if start is not None:
                        raise ValueError('duplicate provider section')
                    start = index + 1
                    active = True
                # Table delimiters do not belong to a composite assignment value.
                continue
            if active and at_top:
                match = re.match(r'^(\s*(?:[A-Za-z0-9_-]+|"[^"\r\n]+"|\'[^\'\r\n]+\')\s*=)(.*?)(\r?\n)?$', line)
                if match:
                    path = key_path(match.group(1).rsplit('=', 1)[0].strip())
                    if len(path) == 1 and path[0] in desired:
                        key = path[0]
                        if key in assignments:
                            raise ValueError('duplicate managed key')
                        value, comment = outside_comment(match.group(2))
                        # Managed keys have scalar values. Replacing composite or
                        # multiline values would be an ambiguous migration.
                        if scan_line(match.group(2), (None, 0)) != (None, 0):
                            raise ValueError('unsupported managed value')
                        suffix = (' ' + comment) if comment else ''
                        lines[index] = match.group(1) + ' ' + desired[key] + suffix + (match.group(3) or '')
                        assignments[key] = index
            state = scan_line(line, state)
        if start is None:
            # Inline/dotted provider definitions are legal TOML, but rewriting
            # them safely would require changing unrelated formatting. Stop
            # without a backup or mutation instead of adding duplicate tables.
            raise ValueError('provider needs an explicit TOML table')
        additions = [key + ' = ' + value + newline for key, value in desired.items() if key not in assignments]
        if additions:
            if end and lines[end-1] and not lines[end-1].endswith(('\n', '\r')):
                lines[end-1] += newline
            lines[end:end] = additions
        text = ''.join(lines)
        checked = tomllib.loads(text)
        patched = checked['model_providers'][provider_id]
        for key, value in desired.items():
            if patched.get(key) != tomllib.loads('v=' + value)['v']:
                raise ValueError('migration verification failed')

    access_status = ''
    if access_mode:
        values = {'sandbox_mode': '"danger-full-access"', 'approval_policy': '"on-request"'} if access_mode == 'full' else {'sandbox_mode': '"workspace-write"', 'approval_policy': '"on-request"'}
        text = rewrite_top_level(text, values)
        access_status = 'FullAccess' if access_mode == 'full' else 'StandardAccess'
    mechanisms = int(bool(env_key)) + int(bool(inline_key.strip())) + int(bool(auth_headers)) + int(bool(auth_env_headers)) + int(bool(command_auth))
    kind = 'Missing'
    selected_inline = ''
    if mechanisms > 1:
        kind = 'Multiple'
    elif env_key:
        kind = 'Environment'
    elif inline_key.strip():
        kind = 'InlineBearer'
        selected_inline = inline_key
    elif auth_headers:
        value = auth_headers.get('authorization', '')
        if isinstance(value, str) and value.lower().startswith('bearer '):
            kind = 'HeaderBearer'
            selected_inline = value[7:].strip()
        else:
            kind = 'CustomHeader'
    elif auth_env_headers:
        kind = 'CustomHeaderEnvironment'
    elif command_auth:
        kind = 'Command'
    if payload.get('migrate') and payload.get('managed_auth') and kind == 'Environment':
        text = add_agent_defaults(text)
    return {'text': text, 'applies': True, 'changed': text != original_text, 'provider_id': provider_id,
            'env_key': env_key, 'auth_kind': kind, 'inline_key': selected_inline, 'access_mode_status': access_status, **metadata}

try:
    print(json.dumps(migrate(json.load(sys.stdin.buffer)), ensure_ascii=True))
except Exception:
    # TOML parser exceptions can contain credential-bearing source lines.
    # Return a fixed diagnostic; never echo the document or parser exception.
    sys.stderr.write('The provider configuration could not be validated or safely migrated. No settings were changed.\n')
    sys.exit(2)
'@

function Invoke-CompanyProfileParser([string]$ConfigPath, [string]$PythonPath, [bool]$Migrate, [bool]$ManagedAuth, [string]$AccessMode, [bool]$RepairXingchi = $false) {
    if (-not [IO.File]::Exists($ConfigPath)) { throw 'The profile configuration file is missing.' }
    if (-not [IO.File]::Exists($PythonPath)) { throw 'The bundled configuration validator is missing. Extract the entire ZIP again.' }
    $inputBytes = [IO.File]::ReadAllBytes($ConfigPath)
    $text = [Text.Encoding]::UTF8.GetString($inputBytes).TrimStart([char]0xfeff)
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { $inputHash = [BitConverter]::ToString($hasher.ComputeHash($inputBytes)) }
    finally { $hasher.Dispose(); [Array]::Clear($inputBytes, 0, $inputBytes.Length) }
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $PythonPath
    # The code is static and contains no profile values or credentials. All data
    # is sent through redirected stdin; no secret is put on a process command line.
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script:CompanyProfileParser))
    $start.Arguments = '-I -c "import base64;exec(base64.b64decode(''' + $encoded + '''))"'
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = New-Object Text.UTF8Encoding($false)
    $start.StandardErrorEncoding = New-Object Text.UTF8Encoding($false)
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $start
    try {
        $payload = @{ text = $text; migrate = $Migrate; managed_auth = $ManagedAuth; access_mode = $AccessMode; repair_xingchi = $RepairXingchi } | ConvertTo-Json -Compress
        [void]$process.Start()
        $payloadBytes = [Text.Encoding]::UTF8.GetBytes($payload)
        $process.StandardInput.BaseStream.Write($payloadBytes, 0, $payloadBytes.Length)
        $process.StandardInput.BaseStream.Flush()
        $process.StandardInput.Close()
        # Drain both streams asynchronously to avoid blocking on a large config.
        $outputTask = $process.StandardOutput.ReadToEndAsync()
        $errorTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(20000)) {
            try { $process.Kill() } catch { }
            throw 'Configuration validation timed out. No settings were changed.'
        }
        $output = $outputTask.GetAwaiter().GetResult()
        [void]$errorTask.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) { throw 'The provider configuration could not be validated or safely migrated. No settings were changed.' }
        try {
            $parsedResult = $output | ConvertFrom-Json
            $parsedResult | Add-Member -NotePropertyName OriginalSha256 -NotePropertyValue $inputHash
            return $parsedResult
        }
        catch { throw 'The configuration validator returned an invalid result. No settings were changed.' }
    } finally {
        $text = $null; $payload = $null; $output = $null
        if ($payloadBytes) { [Array]::Clear($payloadBytes, 0, $payloadBytes.Length) }
        $process.Dispose()
    }
}

function Update-CompanyProfileConfig {
    param([Parameter(Mandatory=$true)][string]$ConfigPath, [Parameter(Mandatory=$true)][string]$PythonPath, [switch]$ManagedAuth, [ValidateSet('full','standard')][string]$AccessMode, [switch]$RepairXingchiProvider)
    $result = Invoke-CompanyProfileParser $ConfigPath $PythonPath $true ([bool]$ManagedAuth) $AccessMode ([bool]$RepairXingchiProvider)
    $backup = $null
    $temporary = $null
    if ($result.changed) {
        Add-Type -AssemblyName System.Security
        $originalBytes = [IO.File]::ReadAllBytes($ConfigPath)
        $protected = $null
        try {
            $hasher = [Security.Cryptography.SHA256]::Create()
            try { $currentHash = [BitConverter]::ToString($hasher.ComputeHash($originalBytes)) }
            finally { $hasher.Dispose() }
            if ($currentHash -cne $result.OriginalSha256) { throw 'The configuration changed during validation. Close the app and try again; no settings were changed.' }
            $protected = [Security.Cryptography.ProtectedData]::Protect($originalBytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
            $backup = $ConfigPath + '.company-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss') + '-' + [Guid]::NewGuid().ToString('N') + '.dpapi'
            [IO.File]::WriteAllBytes($backup, $protected)
            $temporary = $ConfigPath + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
            [IO.File]::WriteAllText($temporary, [string]$result.text, (New-Object Text.UTF8Encoding($false)))
            $hasher = [Security.Cryptography.SHA256]::Create()
            $latestBytes = [IO.File]::ReadAllBytes($ConfigPath)
            try { $latestHash = [BitConverter]::ToString($hasher.ComputeHash($latestBytes)) }
            finally { $hasher.Dispose(); [Array]::Clear($latestBytes, 0, $latestBytes.Length) }
            if ($latestHash -cne $result.OriginalSha256) { throw 'The configuration changed while the encrypted backup was prepared. No settings were changed.' }
            # Keep the encrypted original only. File.Replace never creates an
            # unencrypted backup of the profile's inline credentials.
            [IO.File]::Replace($temporary, $ConfigPath, [Management.Automation.Language.NullString]::Value)
        } finally {
            if ($originalBytes) { [Array]::Clear($originalBytes, 0, $originalBytes.Length) }
            if ($protected) { [Array]::Clear($protected, 0, $protected.Length) }
            if ($temporary -and [IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
            $result.text = $null; $result.inline_key = $null
        }
    }
    $result.text = $null; $result.inline_key = $null
    return [PSCustomObject]@{ Changed = [bool]$result.changed; Applies = [bool]$result.applies; BackupPath = $backup; ProviderId = [string]$result.provider_id; EnvKey = [string]$result.env_key; AuthKind = [string]$result.auth_kind; AccessModeStatus = [string]$result.access_mode_status }
}

function Get-CompanyProfileProvider {
    param([Parameter(Mandatory=$true)][string]$ConfigPath, [Parameter(Mandatory=$true)][string]$PythonPath)
    $result = Invoke-CompanyProfileParser $ConfigPath $PythonPath $false $false
    $secureKey = $null
    try {
        if ($result.inline_key) { $secureKey = ConvertTo-SecureString -String ([string]$result.inline_key) -AsPlainText -Force }
        return [PSCustomObject]@{ Applies = [bool]$result.applies; ProviderId = [string]$result.provider_id; EnvKey = [string]$result.env_key; AuthKind = [string]$result.auth_kind; SecureKey = $secureKey; BaseUrl = [string]$result.base_url; DefaultModel = [string]$result.default_model; SensitiveModelCatalogUrl = [string]$result.model_catalog_url; BrokerEligible = [bool]$result.broker_eligible; Legacy116Provider = [bool]$result.legacy_116_provider }
    } finally { $result.text = $null; $result.inline_key = $null }
}

function Repair-CompanyXingchiProvider {
    param([Parameter(Mandatory=$true)][string]$CompanyDataDirectory, [Parameter(Mandatory=$true)][string]$PythonPath)
    # Only the isolated Cube-GPT profile is eligible. Never inspect or change
    # the installed/personal app profile. The caller must first close Cube-GPT.
    if (-not [IO.Path]::IsPathRooted($CompanyDataDirectory)) { throw 'The company data directory must be absolute.' }
    $root = [IO.Path]::GetFullPath($CompanyDataDirectory).TrimEnd('\')
    if ($root -ieq [IO.Path]::GetPathRoot($root).TrimEnd('\')) { throw 'The company data directory cannot be a drive root.' }
    $config = Join-Path $root 'Home\.codex\config.toml'
    for ($path = $config; $path; $path = [IO.Path]::GetDirectoryName($path)) {
        if (([IO.File]::Exists($path) -or [IO.Directory]::Exists($path)) -and (([IO.File]::GetAttributes($path) -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { throw 'The company provider repair cannot follow links.' }
    }
    $info = Get-CompanyProfileProvider -ConfigPath $config -PythonPath $PythonPath
    try {
        if ($info.BaseUrl -and ([uri]$info.BaseUrl).Host -ieq 'api.openai.com' -and [IO.File]::Exists((Join-Path $root 'api-keys.dpapi'))) {
            # An existing 1.1.7 library is bound to its endpoint and remote-state
            # ownership. Never reinterpret those keys as another provider's keys.
            throw 'This profile already has an OpenAI-bound API key library. Its provider and keys were not changed. Use a separate Xingchi company profile and add Xingchi credentials from Manage API keys.'
        }
    } finally { if ($info.SecureKey) { $info.SecureKey.Dispose() } }
    return Update-CompanyProfileConfig -ConfigPath $config -PythonPath $PythonPath -ManagedAuth -RepairXingchiProvider
}

function Get-CompanyPreflightKey {
    param([Parameter(Mandatory=$true)]$ProviderInfo, [Security.SecureString]$ManagedSecureKey)
    if (-not $ProviderInfo.Applies) { return $null }
    if ($ProviderInfo.AuthKind -eq 'Environment') {
        if ($ProviderInfo.EnvKey -ceq 'OPENAI_API_KEY' -and $ManagedSecureKey) { return $ManagedSecureKey.Copy() }
        $value = [Environment]::GetEnvironmentVariable([string]$ProviderInfo.EnvKey, 'Process')
        try {
            if (-not [string]::IsNullOrWhiteSpace($value)) { return ConvertTo-SecureString -String $value -AsPlainText -Force }
        } finally { $value = $null }
        return $null
    }
    if ($ProviderInfo.AuthKind -in @('InlineBearer', 'HeaderBearer') -and $ProviderInfo.SecureKey) { return $ProviderInfo.SecureKey.Copy() }
    return $null
}

function Invoke-CompanyPreflightRequest {
    param([uri]$Uri, [string]$BearerKey, [int]$TimeoutMilliseconds)
    # This exact host is the sole credential destination. Redirects are disabled
    # so a provider response cannot forward a recipient's key to another host.
    if ($Uri.AbsoluteUri -cne 'https://api.openai.com/v1/models') { throw 'The API key check destination is invalid.' }
    $response = $null
    $request = [Net.HttpWebRequest]::Create($Uri)
    $request.Method = 'GET'
    $request.AllowAutoRedirect = $false
    $request.Timeout = $TimeoutMilliseconds
    $request.ReadWriteTimeout = $TimeoutMilliseconds
    $request.Accept = 'application/json'
    $request.Headers['Authorization'] = 'Bearer ' + $BearerKey
    try {
        $response = $request.GetResponse()
        return [int]$response.StatusCode
    } catch [Net.WebException] {
        $response = $_.Exception.Response
        if ($response) { return [int]$response.StatusCode }
        return 0
    } finally {
        if ($response) { $response.Close() }
        $request.Headers.Remove('Authorization')
        $request.Abort()
    }
}

function Test-CompanyProviderKey {
    param([Security.SecureString]$SecureKey, [ValidateRange(1,30)][int]$RequestTimeoutSeconds = 12)
    if (-not $SecureKey -or $SecureKey.Length -eq 0) {
        return [PSCustomObject]@{ Status = 'Missing'; Message = 'No API key is available for the selected provider.' }
    }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureKey)
    $key = $null
    try {
        $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        if ([string]::IsNullOrWhiteSpace($key) -or [regex]::IsMatch($key, '\s')) {
            return [PSCustomObject]@{ Status = 'Missing'; Message = 'The API key must contain no spaces or line breaks.' }
        }
        try { $status = Invoke-CompanyPreflightRequest -Uri ([uri]'https://api.openai.com/v1/models') -BearerKey $key -TimeoutMilliseconds ($RequestTimeoutSeconds * 1000) }
        catch { $status = 0 }
        switch ($status) {
            200 { return [PSCustomObject]@{ Status = 'Valid'; Message = 'API key accepted.' } }
            401 { return [PSCustomObject]@{ Status = 'Unauthorized'; Message = 'The provider rejected this API key. Check the key or run CHANGE-API-KEY.cmd.' } }
            # A key can have Responses access while /models discovery is denied.
            # Keep this diagnostic nonblocking; it does not prove chat is denied.
            403 { return [PSCustomObject]@{ Status = 'Forbidden'; Message = 'The provider denied the model-list check. Starting with the existing key; check its permissions if chat also fails.' } }
            default { return [PSCustomObject]@{ Status = 'Unavailable'; Message = 'The provider key check is unavailable. Starting with the existing settings; check your connection if a response fails.' } }
        }
    } finally {
        $key = $null
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}
