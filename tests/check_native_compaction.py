"""Native app-server compaction and credential-pinned file portability fixture.

Runs the bundled 1.1.7/1.1.8 CLI/runtime and broker against localhost only. It keeps
synthetic prompts, the fixture key, broker state, and app-server history in a
temporary directory and exports only boolean request metadata.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MODEL = 'gpt-6.1-sol'
ASTRA = 'gpt-6.3-astra'
PRIMARY_KEY = 'fixture-native-compaction-primary'
FALLBACK_KEY = 'fixture-native-compaction-fallback'
PRECOMPACT = 'SYNTHETIC_NATIVE_COMPACTION_CONTEXT'
CONTINUATION = 'SYNTHETIC_NATIVE_COMPACTION_CONTINUATION'
OPAQUE = 'SYNTHETIC_OPAQUE_COMPACTED_CONTEXT'
FILE_ID = 'file_fixture_native_compaction'
FILE_BYTES = b'SYNTHETIC_REMOTE_FILE_BYTES'
observed = []


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def response_sse(seq, answer, sse_format='standard'):
    item_id = 'msg_native_fixture_' + str(seq)
    item = {'type': 'message', 'role': 'assistant', 'id': item_id,
            'content': [{'type': 'output_text', 'text': answer, 'annotations': []}]}
    reasoning = {'type': 'reasoning', 'id': 'rs_native_fixture_' + str(seq),
                 'summary': [], 'encrypted_content': OPAQUE} if seq == 2 else None
    message_index = 1 if reasoning else 0
    events = [
        {'type': 'response.created', 'response': {'id': 'resp_native_fixture_' + str(seq), 'status': 'in_progress'}},
    ]
    if reasoning:
        events.extend([
            {'type': 'response.output_item.added', 'output_index': 0,
             'item': {'type': 'reasoning', 'id': reasoning['id'], 'summary': []}},
            {'type': 'response.output_item.done', 'output_index': 0, 'item': reasoning},
        ])
    events.extend([
        {'type': 'response.output_item.added', 'output_index': message_index,
         'item': {'type': 'message', 'role': 'assistant', 'id': item_id, 'content': []}},
        {'type': 'response.output_text.delta', 'item_id': item_id, 'output_index': message_index,
         'content_index': 0, 'delta': answer},
        {'type': 'response.output_item.done', 'output_index': message_index, 'item': item},
        {'type': 'response.completed', 'response': {'id': 'resp_native_fixture_' + str(seq),
         'status': 'completed', 'output': ([reasoning] if reasoning else []) + [item], 'usage': {'input_tokens': 2,
         'output_tokens': 2, 'total_tokens': 4}}},
    ])
    if sse_format == 'multiline-crlf':
        return ''.join('event: ' + event['type'] + '\r\n' +
                       '\r\n'.join('data:' + line for line in json.dumps(event, indent=2).splitlines()) + '\r\n\r\n'
                       for event in events).encode()
    prefix = 'data:' if sse_format == 'no-space' else 'data: '
    return ''.join('event: ' + event['type'] + '\n' + prefix + json.dumps(event) + '\n\n'
                   for event in events).encode()


class Fixture(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        is_json = self.headers.get('Content-Type', '').lower().startswith('application/json')
        body = json.loads(raw) if raw and is_json else {}
        body_text = json.dumps(body, ensure_ascii=True)
        authorization = self.headers.get('Authorization')
        if authorization == 'Bearer ' + PRIMARY_KEY:
            key_slot = 'primary'
        elif authorization == 'Bearer ' + FALLBACK_KEY:
            key_slot = 'fallback'
        else:
            key_slot = 'unknown'
        row = {'path': self.path, 'model': body.get('model'),
               'persistentInstructions': '<persistent_mode>' in str(body.get('input')),
               'persistentMetadata': 'persistent' in str((body.get('client_metadata') or {}).get('x-codex-turn-metadata', '')),
               'credentialCorrect': key_slot in ('primary', 'fallback'), 'keySlot': key_slot,
               'precompactionContext': PRECOMPACT in body_text,
               'continuationPrompt': CONTINUATION in body_text,
               'opaqueContext': OPAQUE in body_text,
               'opaqueProbe': body.get('metadata', {}).get('fixture') == 'opaque-portability-probe',
               'previousResponseIdPresent': bool(body.get('previous_response_id'))}
        observed.append(row)
        if self.path == '/v1/responses' and self.server.next_gateway_failure:
            self.server.next_gateway_failure = False
            row['gatewayFailure'] = True
            data = json.dumps({'error': {'code': 'synthetic_gateway_error',
                'message': 'SYNTHETIC_PRIVATE_GATEWAY_DIAGNOSTIC ' + PRIMARY_KEY}}).encode()
            self.send_response(502)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(data)
            self.close_connection = True
            return
        if self.path == '/v1/responses' and row['opaqueProbe'] and key_slot == 'primary':
            data = b'{"error":{"code":"fixture_compaction_capacity","message":"Synthetic capacity fixture"}}'
            self.send_response(429)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(data)
            self.close_connection = True
            return
        if self.path == '/v1/responses/compact':
            result = {'id': 'resp_compact_fixture', 'object': 'response', 'status': 'completed',
                      'output': [{'type': 'reasoning', 'id': 'rs_compact_fixture',
                                  'summary': [], 'encrypted_content': OPAQUE}],
                      'usage': {'input_tokens': 8, 'output_tokens': 1, 'total_tokens': 9}}
            data = json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
        elif self.path == '/v1/files':
            data = json.dumps({'id': FILE_ID, 'object': 'file', 'filename': 'fixture.txt'}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
        elif self.path == '/v1/responses':
            if row['opaqueProbe']:
                data = json.dumps({'id': 'resp_opaque_portability_fixture', 'output': [],
                                   'status': 'completed'}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
            else:
                seq = sum(item['path'] == '/v1/responses' and not item['opaqueProbe'] for item in observed)
                data = response_sse(seq, 'Synthetic fixture response.', self.server.sse_format)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
        else:
            data = b'{"error":{"message":"Unexpected synthetic fixture path"}}'
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):
        authorization = self.headers.get('Authorization')
        key_slot = 'primary' if authorization == 'Bearer ' + PRIMARY_KEY else (
            'fallback' if authorization == 'Bearer ' + FALLBACK_KEY else 'unknown')
        observed.append({'path': self.path, 'model': None,
                         'credentialCorrect': key_slot in ('primary', 'fallback'), 'keySlot': key_slot,
                         'precompactionContext': False, 'continuationPrompt': False,
                         'opaqueContext': False, 'opaqueProbe': False,
                         'previousResponseIdPresent': False})
        if urllib.parse.urlsplit(self.path).path == '/v1/models':
            data = json.dumps({'data': [
                {'id': 'gpt-6.1-sol', 'object': 'model', 'created': 1765580400, 'owned_by': 'fixture'},
                {'id': ASTRA, 'object': 'model', 'created': 1765580400, 'owned_by': 'fixture'},
                {'id': 'fixture-native-model', 'object': 'model', 'created': 1765580400, 'owned_by': 'fixture'},
            ]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
        elif self.path == '/v1/files/' + FILE_ID + '/content':
            data = FILE_BYTES
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
        else:
            data = b'{"error":{"message":"Unexpected synthetic fixture path"}}'
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True


class NativeSession:
    def __init__(self, bundle, home, session_file, cwd, state_dir, label, cli_path=None):
        self.label = label
        self.events = []
        self.stderr_flags = {'bridgeUnexpectedStop': False, 'nativeErrorLogged': False}
        self.messages = queue.Queue()
        self.serial = 0
        env = dict(os.environ, CODEX_HOME=str(home),
                   COMPANY_REAL_CODEX=str(bundle / 'app/resources/codex.exe'),
                   CUBE_GPT_BROKER_SESSION=str(session_file), CUBE_GPT_PROVIDER_ID='OpenAI',
                   COMPANY_COMPACTION_STATE_DIR=str(state_dir))
        self.process = subprocess.Popen([str(cli_path or bundle / 'company-cli.exe'), 'app-server', '--listen', 'stdio://'],
            cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding='utf8')

        def read_output():
            for line in self.process.stdout:
                try:
                    self.messages.put(json.loads(line))
                except ValueError:
                    pass
        self.output_reader = threading.Thread(target=read_output, daemon=True)
        self.output_reader.start()
        def read_errors():
            for line in self.process.stderr:
                # Export booleans only. Runtime diagnostics may contain prompts
                # or provider errors, so never persist or print their contents.
                if 'command-line bridge stopped unexpectedly' in line:
                    self.stderr_flags['bridgeUnexpectedStop'] = True
                if ' ERROR ' in line or 'error:' in line.lower():
                    self.stderr_flags['nativeErrorLogged'] = True
        self.error_reader = threading.Thread(target=read_errors, daemon=True)
        self.error_reader.start()
        self.rpc('initialize', {'clientInfo': {'name': 'native-compaction-fixture', 'version': label},
                                'capabilities': {'experimentalApi': True}})
        self.send({'method': 'initialized', 'params': {}})

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + '\n')
        self.process.stdin.flush()

    def wait(self, predicate, timeout=45):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                message = self.messages.get(timeout=max(.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            self.events.append(message)
            if predicate(message):
                return message
        raise RuntimeError('Timed out in ' + self.label + '; app-server exit=' + str(self.process.poll()) +
                           '; recent methods=' + str([item.get('method') for item in self.events[-8:]]))

    def rpc(self, method, params):
        self.serial += 1
        request_id = self.label + '-' + str(self.serial)
        self.send({'id': request_id, 'method': method, 'params': params})
        message = self.wait(lambda item: item.get('id') == request_id)
        if 'error' in message:
            raise RuntimeError('RPC ' + method + ' failed with code ' +
                               str(message['error'].get('code')))
        return message['result']

    def turn(self, thread_id, text, *, effort=None):
        params = {'threadId': thread_id, 'input': [{'type': 'text', 'text': text, 'text_elements': []}]}
        if effort is not None:
            params['effort'] = effort
        self.rpc('turn/start', params)
        message = self.wait(lambda item: item.get('method') == 'turn/completed' and
                            item['params'].get('threadId') == thread_id)
        if message['params']['turn'].get('status') != 'completed':
            raise RuntimeError('Synthetic turn did not complete: ' + str(message['params']['turn'].get('status')))

    def compact(self, thread_id):
        self.rpc('thread/compact/start', {'threadId': thread_id})
        message = self.wait(lambda item: item.get('method') == 'turn/completed' and
                            item['params'].get('threadId') == thread_id)
        turn = message['params']['turn']
        if turn.get('status') != 'completed':
            raise RuntimeError('Native compaction turn did not complete: ' + str(turn.get('status')))
        if not any(item.get('type') == 'contextCompaction' for item in turn.get('items', [])):
            # Some runtime versions deliver the compaction item as a separate event.
            seen = any(item.get('method') == 'item/completed' and
                       item.get('params', {}).get('threadId') == thread_id and
                       item['params'].get('item', {}).get('type') == 'contextCompaction'
                       for item in self.events)
            if not seen:
                raise RuntimeError('Native compaction did not expose a contextCompaction item')

    def close(self):
        started = time.monotonic()
        terminated_after_timeout = False
        self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            terminated_after_timeout = True
            self.process.terminate()
            self.process.wait(timeout=5)
        self.output_reader.join(timeout=1)
        self.error_reader.join(timeout=1)
        if self.process.returncode:
            raise RuntimeError('Native app-server exit ' + str(self.process.returncode) +
                               '; terminatedAfterInputCloseTimeout=' + str(terminated_after_timeout) +
                               '; closeSeconds=' + str(round(time.monotonic() - started, 3)) +
                               '; diagnostic flags=' + str(self.stderr_flags))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True,
                        help='Prepared 1.1.7, 1.1.8, or 1.1.9 ChatGPT-Company folder containing CLI, broker, and app/resources/codex.exe')
    parser.add_argument('--broker', type=Path,
                        help='Optional candidate company-broker.exe; defaults to the bundle broker')
    parser.add_argument('--cli', type=Path,
                        help='Optional candidate company-cli.exe; defaults to the bundle CLI')
    parser.add_argument('--sse-format', choices=['standard', 'no-space', 'multiline-crlf'], default='standard',
                        help='Provider SSE field formatting exercised by the actual native runtime')
    parser.add_argument('--output', type=Path, required=True,
                        help='New evidence directory; retains only sanitized result JSON')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('The bundled native Windows app-server is required')
    bundle = args.bundle.resolve()
    broker_path = (args.broker.resolve() if args.broker else bundle / 'company-broker.exe')
    cli_path = (args.cli.resolve() if args.cli else bundle / 'company-cli.exe')
    output = args.output.resolve()
    required = [cli_path, broker_path, bundle / 'app/resources/codex.exe']
    if any(not item.is_file() for item in required):
        parser.error('Bundle is missing company-cli.exe, company-broker.exe, or app/resources/codex.exe')
    try:
        manifest = json.loads((bundle / 'PACKAGE-MANIFEST.json').read_text(encoding='utf-8-sig'))
        rows = {item['path']: item for item in manifest['files']}
        if manifest['version'] not in ('1.1.7', '1.1.8', '1.1.9'):
            raise ValueError('expected version 1.1.7, 1.1.8, or 1.1.9')
        for name in ('company-cli.exe', 'app/resources/codex.exe'):
            path = bundle / name
            if path.stat().st_size != rows[name]['bytes']:
                raise ValueError('inventory size mismatch: ' + name)
    except (OSError, ValueError, KeyError) as error:
        parser.error('Bundle inventory verification failed: ' + str(error))
    output.mkdir(parents=True, exist_ok=False)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
    server.sse_format = args.sse_format
    server.next_gateway_failure = False
    threading.Thread(target=server.serve_forever, daemon=True).start()
    temp = Path(tempfile.mkdtemp(prefix='native-compaction-', dir=output))
    broker = None
    session1 = session2 = None
    try:
        profile = temp / 'profile'
        profile.mkdir()
        home = temp / 'codex-home'
        home.mkdir()
        counter_dir = temp / 'compaction'
        counter_dir.mkdir()
        working = temp / 'working'
        working.mkdir()
        capacity_policy = temp / 'capacity-policy.json'
        capacity_policy.write_text(json.dumps([{'code': 'fixture_compaction_capacity', 'scope': 'credential'}]), encoding='utf8')
        session_file = profile / 'broker-session.json'
        endpoint = 'http://127.0.0.1:' + str(server.server_port) + '/v1'
        (home / 'config.toml').write_text('''model="gpt-6.1-sol"
model_provider="OpenAI"
model_reasoning_effort="low"
approval_policy="never"
sandbox_mode="read-only"
web_search="disabled"
[model_providers.OpenAI]
name="Synthetic native compaction fixture"
base_url="ENDPOINT"
wire_api="responses"
env_key="OPENAI_API_KEY"
requires_openai_auth=false
supports_websockets=false
model_catalog_url="ENDPOINT/models"
request_max_retries=0
stream_max_retries=0
[features]
api_key_model_discovery=true
[analytics]
enabled=false
'''.replace('ENDPOINT', endpoint), encoding='utf8')
        broker = subprocess.Popen([str(broker_path), '--profile', str(profile),
            '--provider', endpoint, '--model', MODEL, '--session', str(session_file),
            '--owner-pid', str(os.getpid()), '--test-upstream-http',
            '--capacity-policy', str(capacity_policy)], stdout=subprocess.DEVNULL,
            stderr=(output / 'broker-diagnostics.txt').open('w', encoding='utf8'))
        deadline = time.monotonic() + 12
        while not session_file.exists() and time.monotonic() < deadline:
            if broker.poll() is not None:
                raise RuntimeError('Broker exited during isolated fixture startup')
            time.sleep(.05)
        if not session_file.exists():
            raise RuntimeError('Broker did not publish its isolated session')
        broker_session = json.loads(session_file.read_text(encoding='utf8'))

        def admin(operation, **values):
            request = urllib.request.Request(broker_session['adminUrl'],
                data=json.dumps({'op': operation, **values}).encode(),
                headers={'Authorization': 'Bearer ' + broker_session['token'],
                         'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.load(response)
        primary = admin('add', name='Synthetic native Primary', key=PRIMARY_KEY, model=MODEL)['keys'][0]['id']
        fallback = admin('add', name='Synthetic native Fallback', key=FALLBACK_KEY, model=MODEL)['keys'][1]['id']
        admin('assign', id=primary, model=MODEL)
        admin('assign', id=fallback, model=MODEL)
        admin('primary', id=primary, model=MODEL)

        session1 = NativeSession(bundle, home, session_file, working, counter_dir, 'compact-first-session', cli_path)
        admin('remove', id=primary, model=MODEL)
        admin('remove', id=fallback, model=MODEL)
        catalog_probe = urllib.request.Request(broker_session['baseUrl'] + '/model-catalog',
            headers={'Authorization': 'Bearer ' + broker_session['token']})
        with urllib.request.urlopen(catalog_probe, timeout=15) as response:
            broker_catalog = json.load(response)
        broker_catalog_items = broker_catalog.get('models', broker_catalog.get('data', []))
        broker_catalog_ids = [item.get('slug') or item.get('id') for item in broker_catalog_items]
        native_catalog = session1.rpc('model/list', {})
        native_catalog_items = native_catalog.get('models', native_catalog.get('data', []))
        native_catalog_ids = [item.get('slug') or item.get('id') for item in native_catalog_items]
        efforts = {model: [level['reasoningEffort'] for level in item.get('supportedReasoningEfforts', [])]
                   for model, item in zip(native_catalog_ids, native_catalog_items)}
        if 'persistent' not in efforts.get(ASTRA, []) or 'persistent' in efforts.get(MODEL, []):
            raise RuntimeError('Expected native Persistent support only on Astra in this fixture')
        if native_catalog_ids != [MODEL, ASTRA, 'fixture-native-model']:
            raise RuntimeError('Actual bundled model/list did not expose the local OpenAI-style model catalog; keys=' +
                               str(sorted(native_catalog.keys())) + '; ids=' + str(native_catalog_ids) +
                               '; itemShapes=' + str([{'type': type(item).__name__,
                                   'keys': sorted(item.keys()) if isinstance(item, dict) else [],
                                   'labels': {key: item[key] for key in ('id', 'slug', 'name', 'displayName', 'display_name') if isinstance(item, dict) and key in item}}
                                   for item in native_catalog_items[:10]]) +
                               '; brokerCatalogKeys=' + str(sorted(broker_catalog.keys())) +
                               '; brokerCatalogIds=' + str(broker_catalog_ids) +
                               '; brokerCatalogItemShapes=' + str([{'keys': sorted(item.keys()),
                                   'labels': {key: item[key] for key in ('slug', 'display_name', 'visibility', 'supported_in_api', 'shell_type', 'support_verbosity', 'truncation_policy') if key in item}}
                                   for item in broker_catalog_items[:10]]) +
                               '; providerPaths=' + str([row['path'] for row in observed]))
        if not any(urllib.parse.urlsplit(row['path']).path == '/v1/models' and row['credentialCorrect'] for row in observed):
            raise RuntimeError('Native model/list did not use a saved library credential without per-model assignments')
        admin('assign', id=primary, model=MODEL)
        admin('assign', id=fallback, model=MODEL)
        admin('primary', id=primary, model=MODEL)
        thread_id = session1.rpc('thread/start', {'cwd': str(working), 'approvalPolicy': 'never',
            'sandbox': 'read-only', 'model': MODEL})['thread']['id']
        session1.turn(thread_id, PRECOMPACT)
        session1.compact(thread_id)
        session1.close()
        session1 = None

        # Resume in a fresh native app-server process to cover continuation after compaction.
        session2 = NativeSession(bundle, home, session_file, working, counter_dir, 'compact-resume-session', cli_path)
        resumed = session2.rpc('thread/resume', {'threadId': thread_id, 'cwd': str(working),
            'approvalPolicy': 'never', 'sandbox': 'read-only', 'model': MODEL})
        if resumed.get('thread', {}).get('id') != thread_id:
            raise RuntimeError('Native thread/resume returned a different thread')
        session2.turn(thread_id, CONTINUATION)

        # Exercise the actual native app-server's error notification path, not
        # the CLI's raw exec passthrough. A one-shot failure exposes accidental
        # native replay as either an unexpected success or a second POST.
        gateway_thread = session2.rpc('thread/start', {'cwd': str(working),
            'approvalPolicy': 'never', 'sandbox': 'read-only', 'model': MODEL})['thread']['id']
        event_cursor, provider_cursor = len(session2.events), len(observed)
        server.next_gateway_failure = True
        session2.rpc('turn/start', {'threadId': gateway_thread,
            'input': [{'type': 'text', 'text': 'SYNTHETIC_NATIVE_GATEWAY_FAILURE', 'text_elements': []}]})
        terminal_match = lambda item: item.get('method') == 'turn/completed' and item.get('params', {}).get('threadId') == gateway_thread
        terminal = next((item for item in session2.events[event_cursor:] if terminal_match(item)), None)
        if terminal is None:
            terminal = session2.wait(terminal_match)
        if terminal['params']['turn'].get('status') != 'failed':
            raise RuntimeError('Expected native gateway turn did not fail')
        error_texts = []
        for item in session2.events[event_cursor:]:
            params = item.get('params', {})
            if params.get('threadId') != gateway_thread:
                continue
            error = params.get('error') if item.get('method') == 'error' else params.get('turn', {}).get('error') if item.get('method') == 'turn/completed' else None
            if error:
                error_texts.append(json.dumps(error))
        gateway_actionable = bool(error_texts) and all(
            'gateway failed (502)' in text and 'Execution status is unknown' in text and
            all(private not in text for private in ('127.0.0.1', PRIMARY_KEY, 'SYNTHETIC_PRIVATE_GATEWAY_DIAGNOSTIC', 'provider_rejected'))
            for text in error_texts)
        gateway_posts = [row for row in observed[provider_cursor:] if row['path'] == '/v1/responses']
        gateway_not_replayed = len(gateway_posts) == 1 and gateway_posts[0]['keySlot'] == 'primary'
        gateway_state = admin('state', model=MODEL)
        gateway_key_unchanged = not gateway_state['requests'] and all(key['status'] == 'Ready' for key in gateway_state['keys'])
        retry_cursor = len(observed)
        session2.turn(gateway_thread, 'SYNTHETIC_NATIVE_GATEWAY_EXPLICIT_RETRY')
        retry_posts = [row for row in observed[retry_cursor:] if row['path'] == '/v1/responses']
        gateway_explicit_retry = len(retry_posts) == 1 and retry_posts[0]['keySlot'] == 'primary'
        # Select Astra in a separate thread and give it a different Primary.
        # Prove the actual runtime sent the selected model and credential together.
        admin('assign', id=fallback, model=ASTRA)
        admin('primary', id=fallback, model=ASTRA)
        astra_thread = session2.rpc('thread/start', {'cwd': str(working),
            'approvalPolicy': 'never', 'sandbox': 'read-only', 'model': ASTRA})['thread']['id']
        astra_cursor = len(observed)
        session2.turn(astra_thread, 'SYNTHETIC_NATIVE_ASTRA_SELECTION', effort='persistent')
        astra_posts = [row for row in observed[astra_cursor:] if row['path'] == '/v1/responses']
        if (len(astra_posts) != 1 or astra_posts[0]['model'] != ASTRA or astra_posts[0]['keySlot'] != 'fallback'
                or admin('state', model=MODEL)['pool']['primaryId'] != primary):
            raise RuntimeError('Astra selection did not preserve independent per-model routing')
        # The native runtime encodes Persistent in instructions and turn metadata,
        # independently of the underlying provider's reasoning.effort field.
        if not astra_posts[0]['persistentInstructions'] or not astra_posts[0]['persistentMetadata']:
            raise RuntimeError('Persistent mode did not reach the provider request')
        astra_cursor = len(observed)
        session2.turn(astra_thread, 'SYNTHETIC_NATIVE_ASTRA_STANDARD', effort='medium')
        standard = [row for row in observed[astra_cursor:] if row['path'] == '/v1/responses']
        if len(standard) != 1 or standard[0]['persistentMetadata'] or standard[0]['model'] != ASTRA:
            raise RuntimeError('Switching off Persistent did not restore standard Astra routing')
        session2.close()
        session2 = None

        # The native compaction response above carried synthetic opaque state.
        # Its creator is known, but cross-account portability is unverified.
        # A scoped capacity rejection must therefore preserve the context and
        # report the original credential requirement without Fallback replay.
        opaque_request = urllib.request.Request(broker_session['baseUrl'] + '/responses',
            data=json.dumps({'model': MODEL, 'stream': False,
                'metadata': {'fixture': 'opaque-portability-probe'},
                'input': [{'type': 'reasoning', 'id': 'rs_portable_fixture',
                           'summary': [], 'encrypted_content': OPAQUE}]}).encode(),
            headers={'Authorization': 'Bearer ' + broker_session['token'],
                     'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(opaque_request, timeout=15) as response:
                opaque_status, opaque_response = response.status, json.load(response)
        except urllib.error.HTTPError as error:
            opaque_status, opaque_response = error.code, json.load(error)
        opaque_attempts = [row for row in observed if row['opaqueProbe']]
        opaque_binding_verified = (opaque_status == 409 and opaque_response.get('error', {}).get('code') == 'context_credential_required' and
            len(opaque_attempts) == 1 and [row['keySlot'] for row in opaque_attempts] == ['primary'] and
            all(row['opaqueContext'] and row['credentialCorrect'] for row in opaque_attempts))
        unknown_request = urllib.request.Request(broker_session['baseUrl'] + '/responses',
            data=json.dumps({'model': MODEL, 'input': [{'type': 'compaction',
                'encrypted_content': 'SYNTHETIC_UNKNOWN_LEGACY_OPAQUE'}]}).encode(),
            headers={'Authorization': 'Bearer ' + broker_session['token'], 'Content-Type': 'application/json'})
        count_before_unknown = len(observed)
        try:
            with urllib.request.urlopen(unknown_request, timeout=15) as response:
                unknown_status, unknown_response = response.status, json.load(response)
        except urllib.error.HTTPError as error:
            unknown_status, unknown_response = error.code, json.load(error)
        unknown_context_rejected = (unknown_status == 409 and
            unknown_response.get('error', {}).get('code') == 'opaque_context_credential_unknown' and
            len(observed) == count_before_unknown)

        # Exercise upload and content-download routing with synthetic bytes. The
        # uploaded object id is returned by the fixture and ownership is indexed
        # before the app-side client receives it.
        boundary = 'fixture-native-boundary'
        multipart = ('--' + boundary + '\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nassistants\r\n' +
                     '--' + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="fixture.txt"\r\n' +
                     'Content-Type: text/plain\r\n\r\n').encode() + FILE_BYTES + ('\r\n--' + boundary + '--\r\n').encode()
        upload = urllib.request.Request(broker_session['baseUrl'] + '/files', data=multipart,
            headers={'Authorization': 'Bearer ' + broker_session['token'],
                     'Content-Type': 'multipart/form-data; boundary=' + boundary})
        with urllib.request.urlopen(upload, timeout=15) as response:
            uploaded = json.load(response)
        if uploaded.get('id') != FILE_ID:
            raise RuntimeError('Broker did not return the synthetic uploaded file id')
        upload_row = next(row for row in observed if row['path'] == '/v1/files')

        # Restart to clear the fixture capacity cooldown while retaining the
        # profile's object-owner index. The next file GET would naturally select
        # Primary without ownership pinning, so Fallback proves the persisted pin.
        broker.terminate()
        broker.wait(timeout=10)
        broker = None
        resumed_session_file = profile / 'broker-session-after-restart.json'
        broker = subprocess.Popen([str(broker_path), '--profile', str(profile), '--provider', endpoint,
            '--model', MODEL, '--session', str(resumed_session_file), '--owner-pid', str(os.getpid()),
            '--test-upstream-http', '--capacity-policy', str(capacity_policy)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 12
        while not resumed_session_file.exists() and time.monotonic() < deadline:
            if broker.poll() is not None:
                raise RuntimeError('Restarted broker exited during fixture startup')
            time.sleep(.05)
        if not resumed_session_file.exists():
            raise RuntimeError('Restarted broker did not publish its isolated session')
        broker_session = json.loads(resumed_session_file.read_text(encoding='utf8'))
        download = urllib.request.Request(broker_session['baseUrl'] + '/files/' + FILE_ID + '/content',
            headers={'Authorization': 'Bearer ' + broker_session['token']})
        with urllib.request.urlopen(download, timeout=15) as response:
            file_data = response.read()
        content_row = next(row for row in observed if row['path'] == '/v1/files/' + FILE_ID + '/content')
        remote_file_verified = (file_data == FILE_BYTES and upload_row['credentialCorrect'] and
                                content_row['credentialCorrect'] and upload_row['keySlot'] == content_row['keySlot'] == 'fallback')

        result = {'check': 'actual bundled native app-server 1.1.7/1.1.8 model/list catalog, compact, restart/resume, continue via bundled broker',
            'liveProvider': False, 'provider': 'loopback fixture',
            'providerSseFormat': args.sse_format,
            'nativeModelCatalogVerified': True,
            'nativeModelCatalogResponseKeys': sorted(native_catalog.keys()),
            'brokerModelCatalogResponseKeys': sorted(broker_catalog.keys()),
            'brokerModelCatalogIds': broker_catalog_ids,
            'nativeModelCatalogIds': native_catalog_ids,
            'nativeAstraRequestModel': astra_posts[0]['model'],
            'nativeAstraPersistentEnabledAndDisabled': True,
            'independentAstraPrimaryVerified': True,
            'candidateOverrides': {'cli': args.cli is not None, 'broker': args.broker is not None},
            'bundleHashes': {name: sha256(path) for name, path in zip(
                ('company-cli.exe', 'company-broker.exe', 'app/resources/codex.exe'), required)},
            'nativeThreadResumed': True,
            'nativeGatewayErrorActionable': gateway_actionable,
            'nativeGatewayErrorPresentation': [{'hasGatewayHelp': 'gateway failed (502)' in text,
                'hasUnknownExecutionHelp': 'Execution status is unknown' in text,
                'hasLoopbackUrl': '127.0.0.1' in text, 'hasRawDiagnostic': 'SYNTHETIC_PRIVATE_GATEWAY_DIAGNOSTIC' in text,
                'hasFixtureKey': PRIMARY_KEY in text, 'hasGenericRejection': 'provider_rejected' in text}
                for text in error_texts],
            'nativeGatewayFailureNotReplayed': gateway_not_replayed,
            'nativeGatewayFailureDidNotInvalidateKey': gateway_key_unchanged,
            'nativeGatewayExplicitRetrySucceeded': gateway_explicit_retry,
            'nativeCompactionUsedResponsesEndpoint': sum(row['path'] == '/v1/responses' and not row['opaqueProbe'] for row in observed) >= 3,
            'nativeCompactEndpointCalls': sum(row['path'] == '/v1/responses/compact' for row in observed),
            'precompactionMarkerReachedNativeProvider': any(row['precompactionContext'] for row in observed),
            'continuationReachedProvider': any(row['path'] == '/v1/responses' and row['continuationPrompt'] for row in observed),
            'opaqueEncryptedContentReturnedInNativeContinuation': any(row['path'] == '/v1/responses' and row['continuationPrompt'] and row['opaqueContext'] for row in observed),
            'knownOpaqueContextPinsCreatorAfterCapacityRejection': opaque_binding_verified,
            'unknownOpaqueContextRejectedBeforeProvider': unknown_context_rejected,
            'opaqueEncryptedContentForwardedOnFallback': any(row['opaqueProbe'] and row['keySlot'] == 'fallback' for row in observed),
            'responseRequests': sum(row['path'] == '/v1/responses' for row in observed),
            'allFixtureRequestsUsedIsolatedCredentials': bool(observed) and all(row['credentialCorrect'] for row in observed),
            'sanitizedProviderRequests': [{key: row[key] for key in ('path', 'keySlot', 'precompactionContext',
                'continuationPrompt', 'opaqueContext', 'opaqueProbe', 'previousResponseIdPresent')}
                for row in observed],
            'remoteFilePath': {'tested': remote_file_verified, 'uploadAndContentBytesExact': file_data == FILE_BYTES,
                'ownerRecoveredAfterBrokerRestart': content_row['keySlot'] == 'fallback'},
            'providerPaths': [row['path'] for row in observed],
            'limitations': ['Synthetic fixture only; no user chat or live provider data.',
                            'Opaque encrypted_content contents are not decoded or treated as portable bytes.']}
        result_path = output / 'native-compaction-result.json'
        result_path.write_text(json.dumps(result, indent=2), encoding='utf8')
        print(json.dumps(result, indent=2))
        if not result['nativeCompactionUsedResponsesEndpoint'] or not result['continuationReachedProvider']:
            raise RuntimeError('Native compact operation did not reach the expected local fixture paths')
        if not result['allFixtureRequestsUsedIsolatedCredentials']:
            raise RuntimeError('A fixture provider request did not use an isolated fixture credential')
        if not all((gateway_actionable, gateway_not_replayed, gateway_key_unchanged, gateway_explicit_retry)):
            raise RuntimeError('Native gateway failure did not preserve actionable, private, no-replay recovery')
        if not opaque_binding_verified or not unknown_context_rejected:
            raise RuntimeError('Opaque context ownership was not safely enforced before cross-credential replay')
        if not remote_file_verified:
            raise RuntimeError('Credential-pinned synthetic remote file did not retain its owner through broker restart')
    finally:
        failures = []
        for native in (session1, session2):
            if native:
                for event in native.events:
                    if event.get('method') == 'error' or (event.get('method') == 'turn/completed' and event.get('params', {}).get('turn', {}).get('status') == 'failed'):
                        detail = event.get('params', {}).get('error') or event.get('params', {}).get('turn', {}).get('error')
                        text = json.dumps(detail)[:4000].replace(PRIMARY_KEY, '[fixture-key]').replace(FALLBACK_KEY, '[fixture-key]')
                        failures.append({'method': event.get('method'), 'detail': text})
        if failures:
            (output / 'native-failures.json').write_text(json.dumps(failures, indent=2), encoding='utf8')
        if session1:
            try: session1.close()
            except Exception: pass
        if session2:
            try: session2.close()
            except Exception: pass
        if broker:
            broker.terminate()
            try: broker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                broker.kill()
                broker.wait(timeout=5)
        server.shutdown()
        server.server_close()
        import shutil
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == '__main__':
    main()
