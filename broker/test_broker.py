"""Executable-level, isolated local-provider protocol checks. No live API calls."""
import concurrent.futures
import ctypes
import base64
import hashlib
import gzip
import http.client
import http.server
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parent
EXE = pathlib.Path(os.environ.get('COMPANY_BROKER_TEST_OUTPUT', str(ROOT / 'build' / 'company-broker.exe')))


class Fixture(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def handle_request(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        key = self.headers.get('Authorization', '').removeprefix('Bearer ')
        try:
            payload = json.loads(body) if body else {}
        except ValueError:
            payload = {}
        with self.server.lock:
            self.server.calls.append((key, self.path, payload))
            if hasattr(self.server, 'request_bodies'): self.server.request_bodies.append(body)
            self.server.request_headers.append({name.lower(): value for name, value in self.headers.items()})
            behaviour = self.server.behaviours.get(key)
            denied = getattr(self.server, 'deny_unknown', False) and key not in self.server.behaviours
        if denied:
            return self.reply(401, {'error': {'code': 'invalid_api_key', 'message': 'fixture-private-diagnostic'}})
        if callable(behaviour):
            return behaviour(self, payload)
        if isinstance(behaviour, str):
            return self.reply(429, {'error': {'code': behaviour}}, {'Retry-After': '2'})
        if self.path == '/v1/models':
            return self.reply(200, {'data': [{'id': 'fixture-model'}, {'id': 'fixture-model-2'}]})
        return self.reply(200, {'id': 'resp_' + key, 'output': [{'text': 'fixture result'}]})

    do_GET = do_POST = do_DELETE = handle_request

    def reply(self, status, value, headers=None):
        raw = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Connection', 'close')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True


class BrokerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(['python', str(ROOT / 'build_broker.py'), '--output', str(EXE)], check=True)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='cube-gpt-broker-fixture-')
        self.root = pathlib.Path(self.temp.name)
        self.profile = self.root / 'profile'
        self.profile.mkdir()
        self.session_path = self.root / 'session.json'
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.daemon_threads = True
        self.server.behaviours = {}
        self.server.calls = []
        self.server.request_bodies = []
        self.server.request_headers = []
        self.server.lock = threading.Lock()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.policy = self.root / 'fixture-capacity-policy.json'
        self.policy.write_text(json.dumps([
            {'code': 'fixture_concurrency_full', 'scope': 'credential'},
            {'code': 'fixture_shared_capacity', 'scope': 'endpoint'},
            {'code': 'fixture_model_capacity', 'scope': 'model'},
        ]))
        self.process = None
        self.start()

    def start(self, *extra, default_model='fixture-model', catalog_url=None):
        self.session_path.unlink(missing_ok=True)
        settings_file = None
        if catalog_url is not None:
            settings_file = self.profile / ('.provider-start-' + uuid.uuid4().hex + '.dpapi')
            settings_file.write_bytes(self.fixture_dpapi(json.dumps({'modelCatalogUrl': catalog_url}).encode(), protect=True))
        self.process = subprocess.Popen([
            str(EXE), '--profile', str(self.profile), '--provider',
            f'http://127.0.0.1:{self.server.server_port}/v1',
            *(['--model', default_model] if default_model is not None else []), '--session', str(self.session_path),
            '--test-upstream-http', '--capacity-policy', str(self.policy),
            '--test-recovery-seconds', '2', *extra,
            *(['--provider-settings-file', str(settings_file)] if settings_file else []),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if self.session_path.exists():
                try:
                    self.session = json.loads(self.session_path.read_text())
                except PermissionError:
                    # The private metadata file may be visible before its
                    # exclusive creation handle closes. Keep the same process.
                    time.sleep(.025)
                    continue
                if settings_file:
                    settings_file.unlink()
                return
            if self.process.poll() is not None:
                raise RuntimeError(self.process.communicate())
            time.sleep(.025)
        raise TimeoutError('Manager did not produce session metadata.')

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.communicate(timeout=5)
            self.process = None

    def tearDown(self):
        self.stop()
        self.server.shutdown()
        self.server.server_close()
        # Long ownership fixtures also require extended paths during cleanup.
        if getattr(self, 'long_path_fixture', False):
            self.temp.name = chr(92) * 2 + '?' + chr(92) + str(self.root.resolve())
        self.temp.cleanup()

    def call(self, path, payload=None, token=True, headers=None):
        h = {'Content-Type': 'application/json', **(headers or {})}
        if token:
            h['Authorization'] = 'Bearer ' + self.session['token']
        request = urllib.request.Request(
            self.session['baseUrl'].removesuffix('/v1') + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers=h)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def admin(self, op, **kwargs):
        status, result = self.call('/admin', {'op': op, **kwargs})
        self.assertEqual(status, 200, result)
        return result

    def add(self, name, secret):
        result = self.admin('add', name=name, key=secret)
        return next(k['id'] for k in result['keys'] if k['name'] == name)

    def request(self, **kwargs):
        return self.call('/v1/responses', {'model': 'fixture-model', 'input': 'fixture input', **kwargs})

    def wait_for_retry(self, timeout=4):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            request = next((item for item in self.admin('state')['requests'] if item.get('canRetry')), None)
            if request:
                return request
            time.sleep(.025)
        self.fail('Capacity deadline did not expose Retry and preserved waiting work.')

    def raw(self, suffix, body=b'', method='POST', path='/v1/responses'):
        port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
        connection = socket.create_connection(('127.0.0.1', port), timeout=4)
        prefix = (f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
                  f'Authorization: Bearer {self.session["token"]}\r\n').encode()
        connection.sendall(prefix + suffix + body)
        result = b''
        try:
            while chunk := connection.recv(16384):
                result += chunk
        except ConnectionResetError:
            pass
        finally:
            connection.close()
        return int(result.split(b' ', 2)[1]), result

    def lock_store(self):
        create = ctypes.windll.kernel32.CreateFileW
        create.restype = ctypes.c_void_p
        create.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
        handle = create(str(self.profile / 'api-keys.dpapi'), 0x80000000, 1, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        return handle

    def unlock_store(self, handle):
        close = ctypes.windll.kernel32.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        self.assertTrue(close(handle))

    def fixture_dpapi(self, value, protect=False):
        """Read/write only this test's synthetic encrypted profile fixture."""
        class Blob(ctypes.Structure):
            _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
        raw = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
        source, target = Blob(len(value), raw), Blob()
        if protect:
            ok = ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target))
        else:
            ok = ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target))
        self.assertTrue(ok)
        try:
            return ctypes.string_at(target.data, target.size)
        finally:
            ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
            ctypes.windll.kernel32.LocalFree(target.data)

    def keys(self):
        return self.add('Main', 'fixture-primary'), self.add('Fallback', 'fixture-fallback')

    def write_legacy_fixture(self, secret):
        # Exact PowerShell-compatible legacy format, with synthetic values only.
        encrypted = self.fixture_dpapi(secret.encode('utf-16le'), protect=True)
        (self.profile / 'openai-api-key.dpapi').write_text(encrypted.hex())

    def migrate_legacy_fixture(self, secret='fixture-migrated-a', default_model='fixture-model'):
        self.stop()
        (self.profile / 'api-keys.dpapi').unlink()
        self.write_legacy_fixture(secret)
        self.start(default_model=default_model)

    def saved_library_fixture(self):
        return json.loads(self.fixture_dpapi((self.profile / 'api-keys.dpapi').read_bytes()))

    def test_long_profile_paths_keep_response_ownership_through_restart(self):
        self.stop()
        self.long_path_fixture = True
        self.profile = self.root / ('long-profile-' + 'x' * 115)
        self.profile.mkdir()
        self.start()
        primary, fallback = self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        status, response = self.request()
        if status != 200:
            self.process.terminate()
            _, diagnostic = self.process.communicate(timeout=5)
            self.process = None
            self.fail(str(response) + diagnostic.decode(errors='replace'))
        self.assertEqual(status, 200, response)
        self.wait_for_idle()
        self.stop()
        self.start()
        self.server.calls.clear()
        self.assertEqual(self.request(previous_response_id=response['id'])[0], 200)
        self.assertEqual([row[0] for row in self.server.calls], ['fixture-fallback'])
        self.assertEqual(self.admin('state')['pool']['primaryId'], primary)

    def test_masks_persists_encrypts_and_never_returns_saved_plaintext(self):
        first, second = self.keys()
        state = self.admin('state')
        self.assertEqual(state['pool']['primaryId'], first)
        self.assertEqual(state['pool']['fallbackIds'], [second])
        self.assertTrue(state['pool']['automaticFallback'])
        serialized = json.dumps(state)
        self.assertNotIn('fixture-primary', serialized)
        self.assertNotIn('fixture-fallback', serialized)
        self.assertNotIn(b'fixture-primary', (self.profile / 'api-keys.dpapi').read_bytes())
        self.admin('enable', id=second, enabled=False)
        self.stop()
        self.start()
        self.assertFalse(self.admin('state')['pool']['assignments'][1]['enabled'])

    def test_failed_storage_does_not_apply_credential_or_assignment_mutations(self):
        first, second = self.keys()
        handle = self.lock_store()
        try:
            for op, args in [('replace', {'id': first, 'key': 'fixture-uncommitted', 'confirm': True}),
                             ('enable', {'id': first, 'enabled': False}),
                             ('rename', {'id': first, 'name': 'Uncommitted'}),
                             ('delete', {'id': first, 'confirm': True})]:
                status, result = self.call('/admin', {'op': op, **args})
                self.assertEqual(status, 503, result)
                self.assertEqual(result['error']['code'], 'credential_storage_failed')
            state = self.admin('state')
            self.assertEqual(state['keys'][0]['name'], 'Main')
            self.assertTrue(state['pool']['assignments'][0]['enabled'])
            self.assertEqual(state['pool']['primaryId'], first)
        finally:
            self.unlock_store(handle)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_remote_object_is_not_returned_when_ownership_cannot_be_saved(self):
        self.keys()
        blocked = self.profile / 'remote-object-owners'
        blocked.write_text('synthetic storage obstruction')
        try:
            status, result = self.request()
            self.assertEqual(status, 503, result)
            self.assertEqual(result['error']['code'], 'credential_storage_failed')
            self.assertNotIn('resp_fixture-primary', json.dumps(result))
            self.assertEqual(len(self.server.calls), 1)
        finally:
            blocked.unlink()

    def test_full_legacy_ownership_index_allows_new_chats_and_keeps_ownership_after_restart(self):
        first, second = self.keys()
        self.stop()
        library = self.profile / 'api-keys.dpapi'
        state = json.loads(self.fixture_dpapi(library.read_bytes()))
        owner = first + '@' + next(k['revision'] for k in state['keys'] if k['id'] == first)
        state['objects'] = {
            base64.b64encode(hashlib.sha256(f'resp_legacy_{i}'.encode()).digest()).decode(): owner
            for i in range(10000)
        }
        library.write_bytes(self.fixture_dpapi(json.dumps(state).encode(), protect=True))
        self.start()
        status, response = self.request()
        self.assertEqual(status, 200, response)
        self.assertEqual(response['id'], 'resp_fixture-primary')
        records = list((self.profile / 'remote-object-owners').rglob('*.dpapi'))
        self.assertEqual(len(records), 1)
        self.assertNotIn(b'resp_fixture-primary', records[0].read_bytes())
        self.stop()
        saved = json.loads(self.fixture_dpapi(library.read_bytes()))
        self.assertEqual(len(saved['objects']), 10000)
        self.start()
        self.admin('primary', id=second)
        for remote in ['resp_fixture-primary', 'resp_legacy_9999']:
            status, response = self.request(previous_response_id=remote)
            self.assertEqual(status, 200, response)
            self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_corrupt_durable_ownership_does_not_guess_or_send_required_context(self):
        first, second = self.keys()
        self.assertEqual(self.request()[0], 200)
        self.stop()
        record = next((self.profile / 'remote-object-owners').rglob('*.dpapi'))
        record.write_bytes(b'synthetic corrupt record')
        self.start()
        self.admin('primary', id=second)
        status, response = self.request(previous_response_id='resp_fixture-primary')
        self.assertEqual((status, response['error']['code']), (503, 'remote_ownership_storage_failed'))
        self.assertEqual(len(self.server.calls), 1)

    def test_same_remote_identifier_from_two_keys_does_not_establish_portability(self):
        first, second = self.keys()
        for key in ['fixture-primary', 'fixture-fallback']:
            self.server.behaviours[key] = lambda h, p: h.reply(200, {'id': 'resp_reused_across_accounts', 'output': []})
        self.assertEqual(self.request()[0], 200)
        self.admin('primary', id=second)
        self.assertEqual(self.request()[0], 200)
        self.stop()
        self.start()
        status, result = self.request(previous_response_id='resp_reused_across_accounts')
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_unavailable'))
        self.assertEqual(len(self.server.calls), 2)

    def test_http_framing_is_strict_and_admin_limit_is_applied_before_reading_body(self):
        self.keys()
        for invalid in [b'Content-Length: 0\r\nTransfer-Encoding: chunked\r\n\r\n',
                        b'Content-Length: 0\r\nContent-Length: 0\r\n\r\n',
                        b'Content-Length : 0\r\n\r\n', b'Content-Length: +0\r\n\r\n',
                        b'Transfer-Encoding: chunked, identity\r\n\r\n',
                        b'Content-Length: 0\n\n']:
            self.assertEqual(self.raw(invalid)[0], 400)
        self.assertEqual(self.raw(b'Content-Length: 131073\r\n\r\n', path='/admin')[0], 413)
        self.assertEqual(self.raw(b'Content-Length: 67108865\r\n\r\n')[0], 413)
        self.assertEqual(self.server.calls, [])

    def test_duplicate_json_members_are_rejected_before_provider_interpretation(self):
        self.keys()
        for body in [b'{"model":"fixture-model","model":"other"}',
                     b'{"model":"fixture-model","mo\\u0064el":"other"}',
                     b'{"model":"fixture-model","input":[{"file_id":"one","file_id":"two"}]}']:
            status, result = self.raw(f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n'.encode(), body)
            self.assertEqual(status, 400, result)
            self.assertIn(b'duplicate_json_member', result)
        self.assertEqual(self.server.calls, [])

    def test_chunked_provider_body_has_same_semantics(self):
        self.keys()
        payload = b'{"model":"fixture-model","input":"chunked fixture"}'
        chunks = b''.join(f'{len(part):x}\r\n'.encode() + part + b'\r\n' for part in [payload[:10], payload[10:]]) + b'0\r\n\r\n'
        status, result = self.raw(b'Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n', chunks)
        self.assertEqual(status, 200, result)
        self.assertEqual(self.server.calls[-1][2], {'model': 'fixture-model', 'input': 'chunked fixture'})

    def test_capacity_rejection_uses_ordered_fallback_same_payload(self):
        self.keys()
        third = self.add('Fallback 2', 'fixture-fallback2')
        self.server.behaviours.update({'fixture-primary': 'fixture_concurrency_full', 'fixture-fallback': 'fixture_concurrency_full'})
        payload = {
            'model': 'fixture-model',
            'input': [
                {'type': 'message', 'role': 'user', 'content': [
                    {'type': 'input_text', 'text': 'Describe this fixture and retain the task context.'},
                    {'type': 'input_image', 'image_url': 'data:image/png;base64,aW1hZ2UtZml4dHVyZQ=='},
                ]},
                {'type': 'message', 'role': 'assistant', 'content': [
                    {'type': 'output_text', 'text': 'Compaction summary: the fixture is a small blue square; the user asked for a concise description.'},
                ]},
                {'type': 'function_call', 'call_id': 'call_fixture_lookup', 'name': 'lookup_fixture', 'arguments': '{"item":"blue square"}'},
                {'type': 'function_call_output', 'call_id': 'call_fixture_lookup', 'output': '{"matches":["blue square"],"count":1}'},
            ],
            'tools': [{
                'type': 'function', 'name': 'lookup_fixture',
                'description': 'Look up an item in the synthetic fixture catalog.',
                'parameters': {'type': 'object', 'properties': {'item': {'type': 'string'}}, 'required': ['item'], 'additionalProperties': False},
                'strict': True,
            }],
            'tool_choice': 'auto',
            'reasoning': {'effort': 'high', 'summary': 'auto'},
            'metadata': {'fixture': 'portable-context-fallback'},
        }
        status, result = self.call('/v1/responses', payload)
        self.assertEqual(status, 200, result)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-fallback', 'fixture-fallback2'])
        self.assertEqual([x[2] for x in self.server.calls], [payload, payload, payload])
        self.assertEqual(self.admin('state')['pool']['fallbackIds'][-1], third)

    def test_fallback_off_waits_once_then_times_out_without_using_fallback(self):
        self.keys()
        self.admin('fallback', enabled=False)
        attempts = 0
        payload = {'model': 'fixture-model', 'input': [{'type': 'message', 'role': 'user', 'content': [
            {'type': 'input_text', 'text': 'Keep this user turn while waiting.'},
            {'type': 'input_image', 'image_url': 'data:image/png;base64,aW1hZ2UtZml4dHVyZQ=='},
        ]}]}
        def primary(h, body):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return h.reply(429, {'error': {'code': 'fixture_concurrency_full'}}, {'Retry-After': '2'})
            return h.reply(200, {'id': 'resp_after_user_retry', 'output': [{'text': 'fixture result'}]})
        self.server.behaviours['fixture-primary'] = primary
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.call, '/v1/responses', payload)
            deadline = time.monotonic() + 4
            timed_out = None
            while time.monotonic() < deadline:
                requests = self.admin('state')['requests']
                timed_out = next((item for item in requests if item.get('canRetry')), None)
                if timed_out:
                    break
                time.sleep(.025)
            self.assertIsNotNone(timed_out, 'The deadline must expose a user-controlled retry.')
            self.assertTrue(timed_out['canCancel'])
            self.assertIn('message', timed_out)
            self.assertEqual(len(self.server.calls), 1, 'Automatic attempts must stop at the single deadline.')
            self.admin('retry', requestId=timed_out['requestId'])
            status, result = pending.result(timeout=5)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['id'], 'resp_after_user_retry')
        self.assertEqual([x[2] for x in self.server.calls], [payload, payload])

    def test_missing_disabled_and_deleted_primary_never_promotes_fallback(self):
        first, second = self.keys()
        self.admin('enable', id=first, enabled=False)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')
        self.admin('fallback', enabled=False)
        self.assertEqual(self.request()[1]['error']['code'], 'no_enabled_keys')
        self.admin('remove', id=first)
        self.assertIsNone(self.admin('state')['pool']['primaryId'])
        self.admin('delete', id=second, confirm=True)
        new = self.add('New fallback', 'fixture-new')
        self.assertIsNone(self.admin('state')['pool']['primaryId'])
        self.assertIn(new, self.admin('state')['pool']['fallbackIds'])

    def test_assignment_scope_and_delete_scope(self):
        first, second = self.keys()
        self.admin('assign', id=first, model='fixture-model-2')
        self.admin('primary', id=first, model='fixture-model-2')
        self.admin('enable', id=first, enabled=False, model='fixture-model-2')
        self.assertTrue(self.admin('state')['pool']['assignments'][0]['enabled'])
        state = self.admin('delete', id=first, confirm=True)
        self.assertIsNone(state['pool']['primaryId'])
        self.assertEqual(state['pool']['fallbackIds'], [second])
        self.assertEqual(self.admin('state', model='fixture-model-2')['pool']['assignments'], [])

    def test_model_cooldown_is_shared_between_credentials_but_not_other_models(self):
        first, second = self.keys()
        self.admin('assign', id=first, model='fixture-model-2')
        self.admin('primary', id=first, model='fixture-model-2')
        def scoped(h, p):
            if p.get('model') == 'fixture-model':
                return h.reply(429, {'error': {'code': 'fixture_model_capacity'}}, {'Retry-After': '4'})
            return h.reply(200, {'output': 'other model'})
        self.server.behaviours['fixture-primary'] = scoped
        with concurrent.futures.ThreadPoolExecutor() as executor:
            blocked = executor.submit(self.request)
            deadline = time.monotonic() + 2
            while not self.server.calls and time.monotonic() < deadline:
                time.sleep(.025)
            status, result = self.call('/v1/responses', {'model': 'fixture-model-2', 'input': 'fixture'})
            self.assertEqual(status, 200, result)
            expired = self.wait_for_retry()
            self.admin('cancel', requestId=expired['requestId'])
            self.assertEqual(blocked.result(timeout=2)[0], 499)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-primary'])

    def test_model_denial_is_separate_from_tool_policy_failure(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(403, {'error': {'code': 'content_policy_violation'}})
        self.assertEqual(self.request()[0], 403)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(404, {'error': {'code': 'model_not_found'}})
        self.assertEqual(self.request()[0], 404)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Unavailable for this model')
        self.assertEqual(len(self.server.calls), 2)

    def test_cooling_down_primary_is_not_probed_and_recovers_for_new_requests(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-fallback', 'fixture-fallback'])
        time.sleep(2.05)
        self.server.behaviours.pop('fixture-primary')
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_concurrent_requests_fall_back_after_shared_primary_cooldown(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        # Establish the provider's credential-scoped cooldown before simultaneous work.
        self.assertEqual(self.request()[0], 200)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(lambda _: self.request(), range(4)))
        self.assertTrue(all(status == 200 for status, _ in results))
        self.assertEqual([x[0] for x in self.server.calls].count('fixture-primary'), 1)
        self.assertEqual([x[0] for x in self.server.calls].count('fixture-fallback'), 5)

    def wait_for_idle(self):
        # Completion bytes can arrive before the handler's finally blocks run.
        deadline = time.monotonic() + 3
        while True:
            state = self.admin('state')
            if not state['requests'] and all(k['status'] != 'In use' for k in state['keys']):
                return state
            if time.monotonic() >= deadline:
                self.fail('Broker allocations did not drain: ' + json.dumps(state))
            time.sleep(.025)

    def held_parallel_requests(self, count, expected_keys, **request_fields):
        """Observe real simultaneous broker requests before allowing any to finish."""
        entered = []; condition = threading.Condition(); release = threading.Event()
        def held(handler, payload):
            with condition:
                entered.append(handler.headers['Authorization'].removeprefix('Bearer '))
                condition.notify_all()
            release.wait(6)
            handler.reply(200, {'id': 'resp_' + uuid.uuid4().hex, 'output': []})
        for key in expected_keys:
            self.server.behaviours[key] = held
        with concurrent.futures.ThreadPoolExecutor(max_workers=count) as executor:
            futures = []
            try:
                for i in range(count):
                    futures.append(executor.submit(self.request, input='parallel fixture ' + str(i), **request_fields))
                    with condition:
                        self.assertTrue(condition.wait_for(lambda: len(entered) >= i + 1, timeout=4), entered)
                self.assertEqual(entered, expected_keys)
                self.assertTrue(all(not f.done() for f in futures), 'Every request must overlap before the latch opens')
            finally:
                release.set()
            self.assertTrue(all(f.result(timeout=8)[0] == 200 for f in futures))
        self.wait_for_idle()

    def test_parallel_ten_real_requests_share_enabled_keys_and_keep_tie_order(self):
        self.keys(); self.add('Fallback 2', 'fixture-fallback2')
        off = self.add('Off', 'fixture-off'); self.admin('enable', id=off, enabled=False)
        other = self.add('Other model', 'fixture-other'); self.admin('remove', id=other)
        self.admin('parallel', enabled=True)
        expected = ['fixture-primary', 'fixture-fallback', 'fixture-fallback2'] * 3 + ['fixture-primary']
        self.held_parallel_requests(10, expected)
        self.assertFalse(any(x[0] in ('fixture-off', 'fixture-other') for x in self.server.calls))

    def test_parallel_default_off_and_fallback_off_do_not_spread_requests(self):
        self.keys(); self.assertFalse(self.admin('state')['pool']['parallelKeys'])
        self.held_parallel_requests(3, ['fixture-primary'] * 3)
        self.admin('parallel', enabled=True); self.admin('fallback', enabled=False)
        self.held_parallel_requests(3, ['fixture-primary'] * 3)

    def test_parallel_flag_persists_per_model_and_can_be_disabled(self):
        self.keys(); self.admin('parallel', enabled=True)
        self.assertFalse(self.admin('state', model='fixture-model-2')['pool']['parallelKeys'])
        self.stop(); self.start()
        self.assertTrue(self.admin('state')['pool']['parallelKeys'])
        self.admin('parallel', enabled=False)
        self.held_parallel_requests(2, ['fixture-primary'] * 2)

    def test_parallel_does_not_bypass_invalid_primary_or_unrelated_invalid_spare(self):
        primary, fallback = self.keys(); self.admin('parallel', enabled=True)
        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key'}})
        status, _ = self.call('/admin', {'op': 'discover', 'id': fallback, 'model': 'fixture-model'})
        self.assertEqual(status, 401)
        self.held_parallel_requests(2, ['fixture-primary'] * 2)
        self.add('Healthy spare', 'fixture-healthy-spare')
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key'}})
        self.assertEqual(self.request()[0], 401)
        before = len(self.server.calls)
        status, body = self.request()
        self.assertEqual((status, body['error']['code']), (401, 'credential_needs_attention'))
        self.assertEqual(len(self.server.calls), before)

    def test_parallel_never_moves_observed_response_context_to_spare(self):
        self.keys(); self.admin('parallel', enabled=True)
        status, response = self.request(); self.assertEqual(status, 200)
        self.held_parallel_requests(3, ['fixture-primary'] * 3, previous_response_id=response['id'])

    def test_parallel_compaction_stays_on_ordered_primary(self):
        self.keys(); self.admin('parallel', enabled=True)
        entered = threading.Event(); release = threading.Event()
        def held(handler, payload):
            if handler.path == '/v1/responses':
                entered.set(); release.wait(5)
            handler.reply(200, {'output': []})
        self.server.behaviours['fixture-primary'] = held
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            first = executor.submit(self.request)
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.call('/v1/responses/compact', {'model': 'fixture-model', 'input': []})[0], 200)
                self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-primary'])
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5)[0], 200)

    def test_parallel_off_changes_future_requests_while_accepted_keys_finish(self):
        self.keys(); self.admin('parallel', enabled=True)
        entered = []; release = threading.Event(); condition = threading.Condition()
        def held(handler, payload):
            raw = json.dumps({"output": []}).encode()
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(raw)))
            handler.send_header("Connection", "close")
            handler.end_headers(); handler.wfile.flush()
            with condition:
                entered.append(handler.headers['Authorization'].removeprefix('Bearer ')); condition.notify_all()
            if payload['input'] != 'after-off': release.wait(5)
            handler.wfile.write(raw); handler.close_connection = True
        self.server.behaviours.update({'fixture-primary': held, 'fixture-fallback': held})
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            tasks = []
            try:
                for i in range(2):
                    tasks.append(executor.submit(self.request, input='accepted-' + str(i)))
                    with condition: self.assertTrue(condition.wait_for(lambda: len(entered) == i + 1, timeout=3))
                self.assertEqual(entered, ['fixture-primary', 'fixture-fallback'])
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    active = self.admin("state")["requests"]
                    if len(active) == 2 and all(r["status"] == "Response accepted" for r in active): break
                    time.sleep(.025)
                self.assertEqual(len(active), 2)
                self.assertTrue(all(r["status"] == "Response accepted" for r in active), active)
                self.admin('parallel', enabled=False)
                self.assertEqual(self.request(input='after-off')[0], 200)
                self.assertEqual(entered, ['fixture-primary', 'fixture-fallback', 'fixture-primary'])
                self.assertTrue(all(not task.done() for task in tasks))
            finally: release.set()
            self.assertTrue(all(task.result(timeout=5)[0] == 200 for task in tasks))
        self.assertEqual(len(self.server.calls), 3)
        self.assertEqual(self.admin('state')['requests'], [])

    def test_parallel_fallback_cancel_and_disconnect_release_only_its_allocation(self):
        primary, fallback = self.keys(); self.admin('parallel', enabled=True)
        for close_client in (False, True):
            with self.subTest(close_client=close_client):
                anchor_entered, release = threading.Event(), threading.Event()
                entered, disconnected = threading.Event(), threading.Event()
                def anchor(h, p):
                    anchor_entered.set(); release.wait(6)
                    h.reply(200, {'output': []})
                def idle(h, p):
                    h.send_response(200); h.send_header('Content-Type', 'text/event-stream')
                    h.send_header('Transfer-Encoding', 'chunked'); h.end_headers()
                    h.wfile.write(b'3\r\n:\n\n\r\n'); h.wfile.flush(); entered.set()
                    h.connection.settimeout(5)
                    try:
                        if h.connection.recv(1) == b'': disconnected.set()
                    except OSError: pass
                self.server.behaviours.update({'fixture-primary': anchor, 'fixture-fallback': idle})
                before = len(self.server.calls)
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(self.request, input='anchor')
                    connection = None
                    try:
                        self.assertTrue(anchor_entered.wait(3))
                        port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
                        connection = socket.create_connection(('127.0.0.1', port), timeout=5)
                        body = json.dumps({'model': 'fixture-model', 'input': 'cancel fallback'}).encode()
                        connection.sendall((f'POST /v1/responses HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {self.session["token"]}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode() + body)
                        self.assertTrue(entered.wait(3))
                        deadline = time.monotonic() + 3; selected = None
                        while time.monotonic() < deadline:
                            selected = next((r for r in self.admin('state')['requests'] if r.get('keyId') == fallback), None)
                            if selected and selected['status'] == 'Response accepted': break
                            time.sleep(.025)
                        self.assertIsNotNone(selected)
                        self.assertEqual(selected['status'], 'Response accepted')
                        if close_client: connection.close()
                        else: self.admin('cancel', requestId=selected['requestId'])
                        self.assertTrue(disconnected.wait(3), 'Fallback upstream was not aborted')
                        deadline = time.monotonic() + 3
                        while time.monotonic() < deadline:
                            state = self.admin('state')
                            if not any(r['requestId'] == selected['requestId'] for r in state['requests']): break
                            time.sleep(.025)
                        self.assertEqual([r['keyId'] for r in state['requests']], [primary])
                        self.assertFalse(future.done())
                        self.assertEqual(next(k for k in state['keys'] if k['id'] == primary)['status'], 'In use')
                        self.assertNotEqual(next(k for k in state['keys'] if k['id'] == fallback)['status'], 'In use')
                        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'output': []})
                        self.assertEqual(self.request(input='after cancellation')[0], 200)
                        self.assertEqual([c[0] for c in self.server.calls[before:]], ['fixture-primary', 'fixture-fallback', 'fixture-fallback'])
                    finally:
                        if connection: connection.close()
                        release.set()
                    self.assertEqual(future.result(timeout=4)[0], 200)
                self.wait_for_idle()

    def test_parallel_fallback_response_and_opaque_ownership_survives_off_and_rejects_key_changes(self):
        primary = self.add('Primary', 'fixture-primary')
        for change in ('disable', 'replace', 'delete'):
            with self.subTest(change=change):
                secret = 'fixture-fallback-' + change
                fallback = self.add('Fallback ' + change, secret)
                self.admin('parallel', enabled=True)
                entered, release = threading.Event(), threading.Event()
                response_id = 'resp_parallel_' + change
                compact = {'type': 'compaction', 'encrypted_content': 'opaque_parallel_' + change}
                def anchor(h, p):
                    entered.set(); release.wait(5); h.reply(200, {'output': []})
                self.server.behaviours['fixture-primary'] = anchor
                self.server.behaviours[secret] = lambda h, p: h.reply(200, {'id': response_id, 'output': [compact]})
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(self.request, input='anchor ' + change)
                    try:
                        self.assertTrue(entered.wait(3))
                        self.assertEqual(self.request(input='seed ' + change)[0], 200)
                        self.assertEqual(self.server.calls[-1][0], secret)
                        self.assertFalse(future.done())
                    finally: release.set()
                    self.assertEqual(future.result(timeout=4)[0], 200)
                self.server.behaviours.pop('fixture-primary')
                self.admin('parallel', enabled=False); self.stop(); self.start()
                probes = [{'previous_response_id': response_id}, {'input': [compact]}]
                for probe in probes:
                    self.assertEqual(self.request(**probe)[0], 200)
                    self.assertEqual(self.server.calls[-1][0], secret)
                    for k, v in probe.items(): self.assertEqual(self.server.calls[-1][2][k], v)
                if change == 'disable': self.admin('enable', id=fallback, enabled=False)
                elif change == 'replace': self.admin('replace', id=fallback, key=secret + '-replacement', confirm=True)
                else: self.admin('delete', id=fallback, confirm=True)
                expected = 'context_credential_required' if change == 'disable' else 'context_credential_unavailable'
                for restarted in (False, True):
                    if restarted: self.stop(); self.start()
                    before = len(self.server.calls)
                    for probe in probes:
                        status, result = self.request(**probe)
                        self.assertEqual((status, result['error']['code']), (409, expected))
                    self.assertEqual(len(self.server.calls), before)
                if change == 'disable':
                    self.admin('enable', id=fallback, enabled=True)
                    for probe in probes:
                        self.assertEqual(self.request(**probe)[0], 200)
                        self.assertEqual(self.server.calls[-1][0], secret)
                if change != 'delete': self.admin('delete', id=fallback, confirm=True)


    def test_file_id_arrays_preserve_owner_and_pin_unknown_context(self):
        primary, fallback = self.keys(); self.admin('parallel', enabled=True)
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'id': 'file-array-owned'})
        self.assertEqual(self.call('/v1/files', {'purpose': 'assistants'})[0], 200)
        entered, release = threading.Event(), threading.Event()
        def primary_request(h, p):
            if p.get('input') == 'hold primary': entered.set(); release.wait(5)
            h.reply(200, {'output': []})
        self.server.behaviours['fixture-primary'] = primary_request
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            anchor = executor.submit(self.request, input='hold primary')
            try:
                self.assertTrue(entered.wait(3))
                for file_id in ('file-array-owned', 'file-array-unknown'):
                    tools = [{'type': 'code_interpreter', 'container': {'type': 'auto', 'file_ids': [file_id]}}]
                    self.assertEqual(self.request(tools=tools)[0], 200)
                    self.assertEqual(self.server.calls[-1][0], 'fixture-primary')
                    self.assertEqual(self.server.calls[-1][2]['tools'], tools)
                    self.assertFalse(anchor.done())
                self.admin('enable', id=primary, enabled=False)
                before = len(self.server.calls)
                status, result = self.request(tools=[{'type': 'code_interpreter', 'container': {'type': 'auto', 'file_ids': ['file-array-owned']}}])
                self.assertEqual((status, result['error']['code']), (409, 'context_credential_required'))
                self.assertEqual(len(self.server.calls), before)
            finally: release.set()
            self.assertEqual(anchor.result(timeout=4)[0], 200)

    def test_fallback_returned_container_reuse_is_pinned_after_restart(self):
        primary, fallback = self.keys(); self.admin('parallel', enabled=True)
        entered, release = threading.Event(), threading.Event()
        def anchor(h, p): entered.set(); release.wait(5); h.reply(200, {'output': []})
        self.server.behaviours['fixture-primary'] = anchor
        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'id': 'resp_container_seed', 'output': [{'type': 'code_interpreter_call', 'container_id': 'container_fallback_fixture'}]})
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            task = executor.submit(self.request)
            try:
                self.assertTrue(entered.wait(3)); self.assertEqual(self.request(input='create container')[0], 200)
                self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')
                self.assertFalse(task.done())
            finally: release.set()
            self.assertEqual(task.result(timeout=4)[0], 200)
        self.server.behaviours.pop('fixture-primary'); self.admin('parallel', enabled=False)
        self.stop(); self.start()
        tools = [{'type': 'code_interpreter', 'container': 'container_fallback_fixture'}]
        self.assertEqual(self.request(tools=tools)[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')
        self.assertEqual(self.server.calls[-1][2]['tools'], tools)
        self.admin('enable', id=fallback, enabled=False); before = len(self.server.calls)
        status, result = self.request(tools=tools)
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_required'))
        self.assertEqual(len(self.server.calls), before)

    def test_unquoted_multipart_model_uses_correct_pool_and_preserves_bytes(self):
        self.keys(); image = self.add('Image key', 'fixture-image')
        self.admin('assign', id=image, model='image-model'); self.admin('primary', id=image, model='image-model')
        for spelling in ('model', '"model"'):
            with self.subTest(spelling=spelling):
                body = ('--fixtureBoundary\r\nContent-Disposition: form-data; name=' + spelling + '\r\n\r\nimage-model\r\n--fixtureBoundary\r\nContent-Disposition: form-data; name="image"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n').encode() + b'\x89PNG\x00\xff\r\n--fixtureBoundary--\r\n'
                seen = []
                def accept(h, p):
                    seen.append(h.headers['Authorization']); h.reply(200, {'data': []})
                self.server.behaviours['fixture-image'] = accept
                req = urllib.request.Request(self.session['baseUrl'] + '/images/edits', data=body, headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': 'multipart/form-data; boundary=fixtureBoundary'})
                with urllib.request.urlopen(req, timeout=5) as response: self.assertEqual(response.status, 200); response.read()
                self.assertEqual(self.server.calls[-1][0], 'fixture-image')
                self.assertEqual(seen, ['Bearer fixture-image'])
                self.assertEqual(self.server.request_bodies[-1], body)


    def test_multipart_uses_real_part_model_not_file_contents_and_rejects_ambiguous_forms(self):
        self.keys(); image = self.add('Image', 'fixture-image')
        self.admin('assign', id=image, model='image-model'); self.admin('primary', id=image, model='image-model')
        body = (b'--fixtureB\r\nContent-Disposition: form-data; name="image"; filename="fixture.png"\r\n\r\n'
                b'\x89PNG\r\nContent-Disposition: form-data; name=model\r\n\r\nfixture-model\r\n'
                b'--fixtureB\r\nContent-Disposition: form-data; name=model\r\n\r\nimage-model\r\n--fixtureB--\r\n')
        def send(raw, content_type):
            req = urllib.request.Request(self.session['baseUrl'] + '/images/edits', data=raw, headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': content_type})
            try:
                with urllib.request.urlopen(req, timeout=5) as response: response.read(); return response.status
            except urllib.error.HTTPError as error: error.read(); return error.code
        self.assertEqual(send(body, 'multipart/form-data; boundary="fixtureB"'), 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-image')
        self.assertEqual(self.server.request_bodies[-1], body)
        before = len(self.server.calls)
        duplicate = body.replace(b'--fixtureB--', b'--fixtureB\r\nContent-Disposition: form-data; name=model\r\n\r\nfixture-model\r\n--fixtureB--')
        self.assertEqual(send(duplicate, 'multipart/form-data; boundary=fixtureB'), 400)
        self.assertEqual(send(body, 'multipart/form-data'), 400)
        self.assertEqual(send(body, 'multipart/form-data; boundary=wrong'), 400)
        self.assertEqual(len(self.server.calls), before)

    def test_multipart_quoted_filename_cannot_spoof_the_model_field(self):
        self.keys(); image = self.add('Image', 'fixture-image')
        self.admin('assign', id=image, model='image-model'); self.admin('primary', id=image, model='image-model')
        body = (b'--fixtureB\r\nContent-Disposition: form-data; filename="x; name=model; y.png"; name="image"\r\n'
                b'Content-Type: image/png\r\n\r\nimage-model\r\n'
                b'--fixtureB\r\nContent-Disposition: form-data; name="model"\r\n\r\nimage-model\r\n'
                b'--fixtureB--\r\n')
        req = urllib.request.Request(self.session['baseUrl'] + '/images/edits', data=body,
            headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': 'multipart/form-data; boundary=fixtureB'})
        with urllib.request.urlopen(req, timeout=5) as response:
            self.assertEqual(response.status, 200); response.read()
        self.assertEqual(self.server.calls[-1][0], 'fixture-image')
        self.assertEqual(self.server.request_bodies[-1], body)

    def test_multipart_rejects_duplicate_boundary_and_malformed_close(self):
        self.keys(); image = self.add('Image', 'fixture-image')
        self.admin('assign', id=image, model='image-model'); self.admin('primary', id=image, model='image-model')
        body = (b'--fixtureB\r\nContent-Disposition: form-data; name="model"\r\n\r\nimage-model\r\n'
                b'--fixtureB--\r\n')
        def send(content_type, raw):
            req = urllib.request.Request(self.session['baseUrl'] + '/images/edits', data=raw,
                headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': content_type})
            try:
                with urllib.request.urlopen(req, timeout=5) as response:
                    response.read(); return response.status
            except urllib.error.HTTPError as error:
                error.read(); return error.code
        before = len(self.server.calls)
        self.assertEqual(send('multipart/form-data; boundary=fixtureB; boundary=other', body), 400)
        self.assertEqual(send('multipart/form-data; boundary=fixtureB', body.replace(b'--fixtureB--\r\n', b'--fixtureB--junk\r\n')), 400)
        self.assertEqual(len(self.server.calls), before)

    def test_response_metadata_does_not_establish_durable_remote_ownership(self):
        primary, fallback = self.keys()
        marker = {'id': 'resp_business_marker'}
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'id': 'resp_real_metadata', 'metadata': marker, 'output': []})
        self.assertEqual(self.request()[0], 200)
        self.admin('enable', id=primary, enabled=False)
        self.assertEqual(self.request(metadata=marker)[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_sse_output_item_container_owner_is_recorded_without_completed_response(self):
        primary, fallback = self.keys(); self.admin('enable', id=primary, enabled=False)
        def stream(h, p):
            raw = ('data: ' + json.dumps({'type': 'response.output_item.done', 'item': {'type': 'code_interpreter_call', 'container_id': 'cntr_sse_fixture'}}) + '\n\n').encode()
            h.send_response(200); h.send_header('Content-Type', 'text/event-stream'); h.send_header('Content-Length', str(len(raw)))
            h.send_header('Connection', 'close'); h.end_headers(); h.wfile.write(raw); h.close_connection = True
        self.server.behaviours['fixture-fallback'] = stream
        req = urllib.request.Request(self.session['baseUrl'] + '/responses', data=json.dumps({'model': 'fixture-model', 'input': 'create container', 'stream': True}).encode(), headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=5) as response: self.assertIn(b'cntr_sse_fixture', response.read())
        self.server.behaviours.pop('fixture-fallback'); self.admin('enable', id=primary, enabled=True)
        self.stop(); self.start()
        self.assertEqual(self.request(tools=[{'type': 'code_interpreter', 'container': 'cntr_sse_fixture'}])[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')


    def test_parallel_model_denied_spare_is_skipped_and_denied_primary_is_visible(self):
        primary, fallback = self.keys(); self.admin('parallel', enabled=True)
        self.admin('primary', id=fallback)
        denied = lambda h, p: h.reply(403, {'error': {'code': 'model_access_denied'}})
        self.server.behaviours['fixture-fallback'] = denied
        self.assertEqual(self.request()[0], 403)
        self.admin('primary', id=primary)
        self.held_parallel_requests(2, ['fixture-primary'] * 2)
        self.add('Healthy spare', 'fixture-healthy-spare')
        self.server.behaviours['fixture-primary'] = denied
        self.assertEqual(self.request()[0], 403)
        before = len(self.server.calls)
        status, result = self.request()
        self.assertEqual((status, result['error']['code']), (403, 'model_access_denied'))
        self.assertEqual(len(self.server.calls), before)

    def test_unknown_429_billing_limit_exhausted_credit_and_policy_failures_do_not_rotate(self):
        self.keys()
        failures = [
            (429, 'unclassified_rate_event', 'provider_rejected'),
            (429, 'organization_spend_limit_exceeded', 'organization_spend_limit_exceeded'),
            (429, 'credit_balance_exhausted', 'credit_balance_exhausted'),
            (403, 'content_policy_violation', 'content_policy_violation'),
        ]
        for index, (upstream_status, upstream_code, expected_code) in enumerate(failures):
            with self.subTest(upstream_status=upstream_status, upstream_code=upstream_code):
                self.server.behaviours['fixture-primary'] = lambda h, p, status=upstream_status, code=upstream_code: h.reply(status, {'error': {'code': code}})
                status, result = self.request(input=f'failure fixture {index}')
                self.assertEqual(status, upstream_status, result)
                self.assertEqual(result['error']['code'], expected_code)
                self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary'] * (index + 1))

    def test_provider_server_failures_are_actionable_private_and_never_replayed(self):
        self.keys()
        cases = [(502, 'provider_gateway_error', 'gateway failed'),
                 (503, 'provider_unavailable', 'temporarily unavailable'),
                 (504, 'provider_timeout', 'gateway timed out'),
                 (500, 'provider_server_error', 'server error')]
        raw_secret = 'fixture-primary'
        for status, code, phrase in cases:
            for kind in ('unknown_code', 'missing_code', 'html', 'secret_code', 'capacity_code'):
                with self.subTest(status=status, kind=kind):
                    def failed(h, payload):
                        if kind == 'html':
                            data = ('<html>' + raw_secret + ' private diagnostic</html>').encode()
                            h.send_response(status)
                            h.send_header('Content-Type', 'text/html')
                            h.send_header('Content-Length', str(len(data)))
                            h.end_headers(); h.wfile.write(data)
                        else:
                            upstream_code = {'unknown_code': 'unknown_gateway_failure', 'secret_code': raw_secret,
                                             'capacity_code': 'fixture_concurrency_full'}.get(kind)
                            return h.reply(status, {'error': {'code': upstream_code, 'message': raw_secret + ' private diagnostic'}})
                    self.server.behaviours['fixture-primary'] = failed
                    before = len(self.server.calls)
                    response_status, result = self.request(input='tool-operation-already-may-have-run')
                    self.assertEqual((response_status, result['error']['code']), (status, code))
                    self.assertIn(phrase, result['error']['message'])
                    self.assertIn('Execution status is unknown', result['error']['message'])
                    self.assertIn('completed tool actions', result['error']['message'])
                    self.assertNotIn(raw_secret, json.dumps(result))
                    self.assertNotIn('private diagnostic', json.dumps(result))
                    self.assertEqual([item[0] for item in self.server.calls[before:]], ['fixture-primary'])
                    state = self.admin('state')
                    self.assertEqual(state['requests'], [])
                    self.assertTrue(all(key['status'] == 'Ready' for key in state['keys']))
                    self.server.behaviours.pop('fixture-primary')
                    self.assertEqual(self.request()[0], 200)
                    self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_provider_gateway_status_preserves_actionable_turn_limit_code(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(502, {'error': {
            'code': 'session_turn_limit_exceeded', 'message': 'fixture-primary private diagnostic'}})
        status, result = self.request()
        self.assertEqual((status, result['error']['code']), (502, 'session_turn_limit_exceeded'))
        self.assertIn('session_turn_limit_exceeded', result['error']['message'])
        self.assertNotIn('fixture-primary', json.dumps(result))
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary'])

    def test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed(self):
        primary_id, fallback_id = self.keys()
        primary_attempts = 0
        third_primary_entered = threading.Event()
        release_third_primary = threading.Event()
        first_fallback_entered = threading.Event()
        release_first_fallback = threading.Event()
        def primary(h, payload):
            nonlocal primary_attempts
            primary_attempts += 1
            if primary_attempts == 1:
                return h.reply(429, {'error': {'code': 'fixture_shared_capacity'}}, {'Retry-After': '1'})
            if payload.get('input') == 'fifo-third':
                third_primary_entered.set()
                release_third_primary.wait(3)
            return h.reply(200, {'output': 'fixture result'})
        def fallback(h, payload):
            if payload.get('input') == 'fifo-first':
                first_fallback_entered.set()
                release_first_fallback.wait(3)
            return h.reply(200, {'output': 'fixture result'})
        self.server.behaviours['fixture-primary'] = primary
        self.server.behaviours['fixture-fallback'] = fallback
        def await_waiters(count):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                requests = self.admin('state')['requests']
                if len(requests) >= count and all(item['status'].startswith('All enabled keys are busy.') for item in requests[:count]):
                    return requests
                time.sleep(.025)
            self.fail(f'Expected {count} capacity waiters; got {requests!r}')

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            first = executor.submit(self.call, '/v1/responses', {'model': 'fixture-model', 'input': 'fifo-first'})
            first_waiters = await_waiters(1)
            second = executor.submit(self.call, '/v1/responses', {'model': 'fixture-model', 'input': 'fifo-cancelled'})
            second_waiters = await_waiters(2)
            third = executor.submit(self.call, '/v1/responses', {'model': 'fixture-model', 'input': 'fifo-third'})
            queued = await_waiters(3)
            first_id = first_waiters[0]['requestId']
            second_id = next(item['requestId'] for item in second_waiters if item['requestId'] != first_id)
            third_id = next(item['requestId'] for item in queued if item['requestId'] not in {first_id, second_id})
            self.assertEqual([item['requestId'] for item in queued], [first_id, second_id, third_id])
            self.admin('cancel', requestId=queued[1]['requestId'])
            self.assertEqual(second.result(timeout=2)[0], 499)
            try:
                self.assertTrue(first_fallback_entered.wait(4), 'First request never became an in-flight Fallback request.')
                self.assertTrue(third_primary_entered.wait(4), 'Third request never reached the Primary provider fixture.')
                assigned = {item['requestId']: item for item in self.admin('state')['requests']}
                self.assertEqual(assigned[first_id]['keyId'], fallback_id)
                self.assertEqual(assigned[third_id]['keyId'], primary_id)
            finally:
                release_first_fallback.set()
                release_third_primary.set()
            first_result = first.result(timeout=6)
            third_result = third.result(timeout=6)

        self.assertEqual(first_result[0], 200, first_result)
        self.assertEqual(third_result[0], 200, third_result)
        self.assertCountEqual([(key, payload.get('input')) for key, _, payload in self.server.calls], [
            ('fixture-primary', 'fifo-first'),
            ('fixture-fallback', 'fifo-first'),
            ('fixture-primary', 'fifo-third'),
        ])

    def test_invalid_key_shared_health_and_no_automatic_rotation(self):
        first, second = self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key', 'message': 'echo fixture-primary'}})
        status, result = self.request()
        self.assertEqual(status, 401)
        self.assertNotIn('fixture-primary', json.dumps(result))
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Needs attention')
        self.assertEqual(self.request()[1]['error']['code'], 'credential_needs_attention')
        self.assertEqual(len(self.server.calls), 1)
        self.admin('enable', id=first, enabled=False)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_shared_limit_does_not_try_other_key_before_retry_after(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_shared_capacity'
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.request)
            expired = self.wait_for_retry()
            # Neither automatic attempts nor an early Fallback may escape the
            # shared cooldown while the request awaits an explicit user action.
            time.sleep(.2)
            self.assertEqual(len(self.server.calls), 1)
            self.admin('cancel', requestId=expired['requestId'])
            status, result = pending.result(timeout=2)
        self.assertEqual(status, 499, result)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary'])

    def test_shared_cooldown_then_fallback_before_rejected_primary(self):
        self.keys()
        seen = []
        def shared(h, p):
            seen.append(time.monotonic())
            return h.reply(429, {'error': {'code': 'fixture_shared_capacity'}}, {'Retry-After': '1'})
        self.server.behaviours['fixture-primary'] = shared
        started = time.monotonic()
        status, result = self.request()
        self.assertEqual(status, 200, result)
        self.assertGreaterEqual(time.monotonic() - started, .95)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-fallback'])
        # Attempt history is per logical request. A new request prefers Primary again.
        self.server.behaviours.pop('fixture-primary')
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_local_auth_origin_and_redirect_protection(self):
        self.keys()
        self.assertEqual(self.call('/admin', {'op': 'state'}, token=False)[0], 401)
        self.assertEqual(self.call('/admin', {'op': 'state'}, headers={'Origin': 'https://untrusted.example'})[0], 403)
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(302, {}, {'Location': 'https://untrusted.example/credential-target'})
        self.assertEqual(self.request()[0], 502)
        self.assertEqual(len(self.server.calls), 1)

    def test_discovery_is_per_key_and_does_not_claim_execution_permission(self):
        first, second = self.keys()
        result = self.admin('discover', id=second)
        self.assertEqual(result['models'], ['fixture-model', 'fixture-model-2'])
        self.assertFalse(result['modelExecutionVerified'])
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')
        self.assertEqual(self.server.request_headers[-1]['user-agent'], 'Cube-GPT/1.1.8')
        self.assertEqual(self.server.request_headers[-1]['accept'], 'application/json')

    def test_native_catalog_does_not_depend_on_model_execution_or_assignments(self):
        first, second = self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(404, {'error': {'code': 'model_not_found'}}) if h.path == '/v1/responses' else h.reply(200, {'data': [{'id': 'different-model'}]})
        self.assertEqual(self.request()[0], 404)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Unavailable for this model')
        status, catalog = self.call('/v1/models')
        self.assertEqual(status, 200, catalog)
        self.assertEqual(catalog['data'], [{'id': 'different-model'}])
        self.admin('remove', id=first)
        self.admin('remove', id=second)
        self.admin('fallback', enabled=False)
        self.assertEqual(self.call('/v1/models')[0], 200)
        self.assertEqual(self.admin('state')['pool']['assignments'], [])
        self.assertEqual(self.request()[1]['error']['code'], 'no_enabled_keys')

    def test_openai_model_listing_is_adapted_to_native_model_picker_catalog(self):
        self.keys()
        listed = [{'id': 'gpt-6.1-sol'}, {'id': 'fixture-model'}, {'id': 'fixture-model'}, {'id': 'bad\nmodel'}, {'id': 17}]
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'data': listed})
        status, catalog = self.call('/v1/model-catalog')
        self.assertEqual(status, 200, catalog)
        self.assertEqual([item['slug'] for item in catalog['models']], ['gpt-6.1-sol', 'fixture-model'])
        featured = catalog['models'][0]
        self.assertEqual(featured['display_name'], 'GPT-6.1-Sol')
        self.assertEqual(featured['default_reasoning_summary'], 'none')
        self.assertEqual(featured['supported_in_api'], True)
        self.assertEqual(featured['visibility'], 'list')
        self.assertIn('model_messages', featured)
        self.assertEqual(featured['input_modalities'], ['text', 'image'])
        self.assertEqual([item['effort'] for item in featured['supported_reasoning_levels']],
                         ['low', 'medium', 'high', 'xhigh', 'max', 'ultra'])
        self.assertTrue(featured['model_messages']['instructions_template'])
        pinned = json.loads((ROOT / 'codex-model-catalog-0.177.4.json').read_text(encoding='utf8'))
        original = next(item for item in pinned['models'] if item['slug'] == 'gpt-6.1-sol')
        self.assertEqual({name: value for name, value in featured.items() if name not in ('visibility', 'supported_in_api', 'priority')},
                         {name: value for name, value in original.items() if name not in ('visibility', 'supported_in_api', 'priority')},
                         'The adapter preserves the pinned native instructions and capabilities for known models.')
        unknown = catalog['models'][1]
        self.assertEqual(unknown['slug'], 'fixture-model')
        self.assertTrue(unknown['base_instructions'])
        self.assertEqual(unknown['model_messages'], None)
        self.assertEqual(unknown['input_modalities'], ['text'])
        status, models = self.call('/v1/models')
        self.assertEqual(status, 200, models)
        self.assertEqual(models['data'], listed, 'The normal OpenAI-compatible discovery route retains the provider response.')

    def test_configured_catalog_destination_query_and_auth_are_preserved_privately(self):
        other = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        other.daemon_threads = True
        other.calls, other.request_headers, other.behaviours = [], [], {}
        other.lock = threading.Lock()
        native_catalog = {'models': [{'slug': 'native-fixture', 'display_name': 'Native Fixture'}]}
        other.behaviours['fixture-primary'] = lambda h, p: h.reply(200, native_catalog)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        try:
            self.stop()
            url = f'http://127.0.0.1:{other.server_port}/custom?access=fixture%2Fvalue%26tail&client_version=old'
            self.start(catalog_url=url)
            self.keys()
            before = self.session_path.read_text()
            status, result = self.call('/v1/model-catalog?client_version=new')
            self.assertEqual(status, 200, result)
            self.assertEqual(result, native_catalog, 'Already-native custom catalogs pass through unchanged.')
            self.assertEqual(other.calls[0][1], '/custom?access=fixture%2Fvalue%26tail&client_version=old&client_version=new')
            self.assertEqual(other.calls[0][0], 'fixture-primary')
            self.assertNotIn(self.session['token'], json.dumps(other.request_headers))
            self.assertNotIn('access=', before)
            self.assertEqual(self.call('/admin', {'op': 'discover', 'id': self.admin('state')['keys'][0]['id']})[0], 200)
            self.assertEqual(self.server.calls[-1][1], '/v1/models')
            for path, body in (('/v1/model-catalog/other', None), ('/v1/model-catalog', {})):
                self.assertIn(self.call(path, body)[0], (404, 405))
            self.assertEqual(len(other.calls), 1)
        finally:
            other.shutdown(); other.server_close()

    def test_catalog_errors_do_not_poison_provider_health_or_follow_redirects(self):
        first, second = self.keys()
        for status, code in ((401, 'invalid_api_key'), (429, 'fixture_shared_capacity')):
            self.server.behaviours['fixture-primary'] = lambda h, p, status=status, code=code: h.reply(status, {'error': {'code': code}})
            self.assertEqual(self.call('/v1/model-catalog')[0], status)
            self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')
            self.assertNotIn('fixture-fallback', [c[0] for c in self.server.calls])
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(302, {}, {'Location': 'http://127.0.0.1:1/private-catalog'})
        self.assertEqual(self.call('/v1/model-catalog')[0], 502)
        self.assertEqual(len(self.server.calls), 3)
        self.server.behaviours.clear()
        self.assertEqual(self.request()[0], 200)

    def test_cancel_and_disconnect_abort_accepted_idle_reads_and_release_allocation(self):
        self.keys()
        entered, disconnected = threading.Event(), threading.Event()
        def idle(h, p):
            h.send_response(200); h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Transfer-Encoding', 'chunked'); h.end_headers()
            h.wfile.write(b'3\r\n:\n\n\r\n'); h.wfile.flush(); entered.set()
            h.connection.settimeout(5)
            try:
                self.assertEqual(h.connection.recv(1), b'')
                disconnected.set()
            except OSError:
                pass
        self.server.behaviours['fixture-primary'] = idle
        for close_client in (False, True):
            entered.clear(); disconnected.clear()
            port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
            connection = socket.create_connection(('127.0.0.1', port), timeout=5)
            body = json.dumps({'model': 'fixture-model', 'input': 'Synthetic idle cancellation'}).encode()
            connection.sendall((f'POST /v1/responses HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {self.session["token"]}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode() + body)
            self.assertTrue(entered.wait(3))
            if close_client:
                connection.close()
            else:
                request = self.admin('state')['requests'][0]
                self.admin('cancel', requestId=request['requestId'])
            self.assertTrue(disconnected.wait(3), 'Accepted upstream read was not aborted')
            deadline = time.monotonic() + 3
            while self.admin('state')['requests'] and time.monotonic() < deadline:
                time.sleep(.025)
            self.assertEqual(self.admin('state')['requests'], [])
            connection.close()

    def test_catalog_auth_and_listing_denial_do_not_rotate_or_mark_model_denied(self):
        first, second = self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(403, {'error': {'code': 'model_access_denied'}})
        self.assertEqual(self.call('/v1/models')[0], 403)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')
        self.assertEqual(self.call('/admin', {'op': 'discover', 'id': first})[0], 403)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key'}})
        self.assertEqual(self.call('/v1/models')[0], 401)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Needs attention')
        self.assertNotIn('fixture-fallback', [call[0] for call in self.server.calls])

    def test_explicit_discovery_revalidates_only_named_key_and_shares_inflight_state(self):
        first, second = self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key'}})
        self.assertEqual(self.request()[0], 401)
        entered, release = threading.Event(), threading.Event()
        def discovery(h, p):
            entered.set()
            release.wait(3)
            return h.reply(200, {'data': [{'id': 'fixture-model'}]})
        self.server.behaviours['fixture-primary'] = discovery
        with concurrent.futures.ThreadPoolExecutor() as executor:
            pending = executor.submit(self.call, '/admin', {'op': 'discover', 'model': 'fixture-model', 'id': first})
            self.assertTrue(entered.wait(2))
            try:
                active = self.admin('state')['requests']
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0]['keyId'], first)
            finally:
                release.set()
            status, result = pending.result(timeout=3)
        self.assertEqual(status, 200, result)
        self.assertFalse(result['modelExecutionVerified'])
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary', 'fixture-primary'])

    def test_discovery_respects_shared_credential_cooldown_without_model_cooldown(self):
        first, second = self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(429, {'error': {'code': 'fixture_model_capacity'}}, {'Retry-After': '4'}) if h.path == '/v1/responses' else h.reply(200, {'data': [{'id': 'fixture-model'}]})
        with concurrent.futures.ThreadPoolExecutor() as executor:
            request = executor.submit(self.request)
            deadline = time.monotonic() + 2
            while not self.server.calls and time.monotonic() < deadline:
                time.sleep(.025)
            self.assertEqual(self.call('/v1/models')[0], 200)
            self.assertEqual(self.admin('discover', id=first)['models'], ['fixture-model'])
            expired = self.wait_for_retry()
            self.admin('cancel', requestId=expired['requestId'])
            self.assertEqual(request.result(timeout=2)[0], 499)
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(429, {'error': {'code': 'fixture_concurrency_full'}}, {'Retry-After': '4'})
        # Give only the named key a credential-wide cooldown through a supported rejection.
        self.assertEqual(self.request(model='fixture-model-2')[1]['error']['code'], 'no_enabled_keys')
        self.admin('assign', id=first, model='fixture-model-2')
        self.admin('primary', id=first, model='fixture-model-2')
        with concurrent.futures.ThreadPoolExecutor() as executor:
            request = executor.submit(self.request, model='fixture-model-2')
            deadline = time.monotonic() + 2
            while len(self.server.calls) < 4 and time.monotonic() < deadline:
                time.sleep(.025)
            calls = len(self.server.calls)
            discovery = executor.submit(self.call, '/admin', {'op': 'discover', 'id': first, 'model': 'fixture-model'})
            time.sleep(.15)
            self.assertEqual(len(self.server.calls), calls)
            self.assertEqual(len(self.admin('state')['requests']), 2)
            for item in self.admin('state')['requests']:
                self.admin('cancel', requestId=item['requestId'])
            self.assertEqual(request.result(timeout=3)[0], 499)
            self.assertEqual(discovery.result(timeout=3)[0], 499)

    def test_omitted_default_model_supports_catalog_then_explicit_model_without_phantom_pool(self):
        self.stop()
        self.start(default_model=None)
        status, error = self.call('/admin', {'op': 'state'})
        self.assertEqual(status, 400, error)
        self.assertEqual(error['error']['code'], 'invalid_model')
        key = self.admin('add', model='chosen-model', name='Named model key', key='fixture-chosen-key')['keys'][0]['id']
        self.assertEqual(self.call('/v1/models')[0], 200)
        self.assertEqual(self.call('/v1/responses', {'model': 'chosen-model', 'input': 'portable'})[0], 200)
        self.assertEqual(self.call('/v1/responses', {'input': 'no model'})[1]['error']['code'], 'invalid_model')
        self.assertEqual(self.admin('state', model='chosen-model')['pool']['primaryId'], key)

    def test_session_turn_limit_code_survives_broker_sanitization_without_fallback(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(
            400, {'error': {'code': 'session_turn_limit_exceeded', 'message': 'synthetic turn limit'}})
        status, result = self.request()
        self.assertEqual(status, 400, result)
        self.assertEqual(result['error']['code'], 'session_turn_limit_exceeded')
        self.assertIn('session_turn_limit_exceeded', result['error']['message'])
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary'])

    def test_discovery_failure_does_not_mark_replacement_credential_invalid(self):
        first, second = self.keys()
        entered, release = threading.Event(), threading.Event()
        def invalid(h, p):
            entered.set()
            release.wait(3)
            return h.reply(401, {'error': {'code': 'invalid_api_key'}})
        self.server.behaviours['fixture-primary'] = invalid
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(self.call, '/admin', {'op': 'discover', 'id': first})
            self.assertTrue(entered.wait(2))
            self.admin('replace', id=first, key='fixture-replacement', confirm=True)
            release.set()
            self.assertEqual(future.result(timeout=3)[0], 401)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Ready')

    def test_gzipped_provider_response_is_decoded_and_object_state_retained(self):
        self.keys()
        def compressed(h, p):
            body = gzip.compress(json.dumps({'id': 'resp_compressed', 'output': 'fixture'}).encode())
            h.send_response(200)
            h.send_header('Content-Type', 'application/json')
            h.send_header('Content-Length', str(len(body)))
            h.send_header('Content-Encoding', 'gzip')
            h.send_header('Connection', 'close')
            h.end_headers()
            h.wfile.write(body)
            h.close_connection = True
        self.server.behaviours['fixture-primary'] = compressed
        status, result = self.request()
        self.assertEqual(status, 200, result)
        self.assertEqual(result['id'], 'resp_compressed')
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        self.assertEqual(self.request(previous_response_id='resp_compressed')[1]['error']['code'], 'context_credential_required')

    def test_accepted_response_outlives_capacity_recovery_deadline(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        def slow(h, p):
            body = b'{"output":"accepted fixture"}'
            h.send_response(200)
            h.send_header('Content-Type', 'application/json')
            h.send_header('Content-Length', str(len(body)))
            h.send_header('Connection', 'close')
            h.end_headers()
            h.wfile.flush()
            time.sleep(2.3)
            h.wfile.write(body)
            h.close_connection = True
        self.server.behaviours['fixture-fallback'] = slow
        status, result = self.request()
        self.assertEqual(status, 200, result)
        self.assertEqual(result['output'], 'accepted fixture')
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-fallback'])

    def test_remote_response_state_pins_credential_and_survives_restart(self):
        self.keys()
        self.assertEqual(self.request()[0], 200)
        self.stop()
        self.start()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        status, result = self.request(previous_response_id='resp_fixture-primary')
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error']['code'], 'context_credential_required')
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-primary'])

    def test_replaced_or_deleted_credential_cannot_reuse_its_old_remote_objects(self):
        first, second = self.keys()
        self.assertEqual(self.request()[0], 200)
        self.admin('replace', id=first, key='fixture-replaced', confirm=True)
        status, result = self.request(previous_response_id='resp_fixture-primary')
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error']['code'], 'context_credential_unavailable')
        self.assertEqual(len(self.server.calls), 1)
        self.admin('delete', id=first, confirm=True)
        self.assertEqual(self.request(previous_response_id='resp_fixture-primary')[0], 409)
        self.assertEqual(len(self.server.calls), 1)

    def test_opaque_compaction_and_reasoning_context_stays_on_its_creator_after_restart(self):
        first, second = self.keys()
        compacted = {'type': 'compaction', 'encrypted_content': 'opaque-fixture-compaction-unique'}
        reasoning = {'type': 'reasoning', 'encrypted_content': 'opaque-fixture-reasoning-unique', 'summary': []}
        self.admin('enable', id=first, enabled=False)
        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'output': [compacted, reasoning]})
        status, result = self.call('/v1/responses/compact', {'model': 'fixture-model', 'input': 'synthetic compaction'})
        self.assertEqual(status, 200, result)
        self.stop()
        self.start()
        self.admin('enable', id=first, enabled=True)
        payload = {'model': 'fixture-model', 'input': [compacted, reasoning, {'role': 'user', 'content': 'continue'}]}
        self.server.behaviours.pop('fixture-fallback')
        status, result = self.call('/v1/responses', payload)
        self.assertEqual(status, 200, result)
        self.assertEqual(self.server.calls[-1], ('fixture-fallback', '/v1/responses', payload))
        self.server.behaviours['fixture-fallback'] = 'fixture_concurrency_full'
        status, result = self.call('/v1/responses', payload)
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error']['code'], 'context_credential_required')
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-fallback'] * 3)
        # Stored/public state has only hashes and nonsecret metadata, not blob text.
        self.assertNotIn(compacted['encrypted_content'], json.dumps(self.admin('state')))
        self.assertNotIn(compacted['encrypted_content'].encode(), (self.profile / 'api-keys.dpapi').read_bytes())

    def test_unknown_opaque_context_is_rejected_without_guessing_or_dropping_it(self):
        self.keys()
        opaque = {'type': 'compaction', 'encrypted_content': 'legacy-unknown-context'}
        status, result = self.request(input=[opaque, {'role': 'user', 'content': 'keep this message'}])
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error']['code'], 'opaque_context_credential_unknown')
        self.assertEqual(len(self.admin('state')['pendingOpaqueContexts']), 1)
        first = self.admin('state')['keys'][0]['id']
        context = self.admin('state')['pendingOpaqueContexts'][0]
        self.assertNotIn('legacy-unknown-context', json.dumps(self.admin('state')))
        revision = self.admin('state')['keys'][0]['revision']
        self.assertIn(context['reviewCode'], result['error']['message'])
        self.assertTrue(self.admin('claim-context', contextId=context['id'], keyId=first, expectedRevision=revision, confirm=True)['pendingOpaqueContexts'][0]['userDeclared'])
        status, result = self.request(input=[opaque, {'role': 'user', 'content': 'keep this message'}])
        self.assertEqual(status, 200, result)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary')
        self.assertNotIn('legacy-unknown-context', json.dumps(self.admin('state')))

    def test_manual_context_binding_requires_current_revision_is_grouped_reversible_and_persistent(self):
        first, second = self.keys()
        revision = self.admin('state')['keys'][0]['revision']
        opaque = [{'type': 'reasoning', 'encrypted_content': 'legacy-reasoning-group', 'summary': []},
                  {'type': 'compaction', 'encrypted_content': 'legacy-compaction-group'}]
        self.assertEqual(self.request(input=opaque)[0], 409)
        context = self.admin('state')['pendingOpaqueContexts'][0]
        self.assertEqual(context['itemCount'], 2)
        self.assertFalse(context['userDeclared'])
        self.assertEqual(self.request(input=list(reversed(opaque)))[0], 409)
        self.assertEqual(len(self.admin('state')['pendingOpaqueContexts']), 1)
        claim = {'op': 'claim-context', 'contextId': context['id'], 'keyId': first, 'expectedRevision': revision, 'confirm': False}
        self.assertEqual(self.call('/admin', claim)[1]['error']['code'], 'confirmation_required')
        claim['confirm'] = True
        self.admin('replace', id=first, key='fixture-primary-replaced', confirm=True)
        self.assertEqual(self.call('/admin', claim)[1]['error']['code'], 'credential_changed')
        self.assertEqual(self.server.calls, [])
        claim['expectedRevision'] = self.admin('state')['keys'][0]['revision']
        self.assertEqual(self.call('/admin', claim)[0], 200)
        self.stop(); self.start()
        self.assertTrue(self.admin('state')['pendingOpaqueContexts'][0]['userDeclared'])
        self.assertEqual(self.request(input=opaque)[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary-replaced')
        self.admin('release-context', contextId=context['id'], confirm=True)
        calls = len(self.server.calls)
        # Releasing a user declaration must invalidate any same-process lookup too.
        self.assertEqual(self.request(input=opaque)[0], 409)
        self.assertEqual(len(self.server.calls), calls)

    def test_manual_context_binding_storage_failure_does_not_bind_or_send_context(self):
        first, second = self.keys()
        opaque = [{'type': 'compaction', 'encrypted_content': 'legacy-storage-failure'}]
        self.assertEqual(self.request(input=opaque)[0], 409)
        state = self.admin('state'); context = state['pendingOpaqueContexts'][0]
        handle = self.lock_store()
        try:
            status, result = self.call('/admin', {'op': 'claim-context', 'contextId': context['id'],
                'keyId': first, 'expectedRevision': state['keys'][0]['revision'], 'confirm': True})
            self.assertEqual((status, result['error']['code']), (503, 'credential_storage_failed'))
            self.assertFalse(self.admin('state')['pendingOpaqueContexts'][0]['userDeclared'])
        finally:
            self.unlock_store(handle)
        self.assertEqual(self.request(input=opaque)[0], 409)
        self.assertEqual(self.server.calls, [])

    def test_waiting_opaque_context_never_uses_a_replacement_revision(self):
        first, second = self.keys()
        opaque = [{'type': 'compaction', 'encrypted_content': 'opaque-waiting-original-revision'}]
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': opaque})
        self.assertEqual(self.request()[0], 200)
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        self.assertEqual(self.request()[0], 200)  # establishes Primary cooldown; Fallback succeeds
        before = len(self.server.calls)
        with concurrent.futures.ThreadPoolExecutor() as executor:
            waiting = executor.submit(self.request, input=opaque)
            deadline = time.monotonic() + 2
            while not self.admin('state')['requests'] and time.monotonic() < deadline:
                time.sleep(.025)
            self.admin('replace', id=first, key='fixture-replacement-must-never-see-opaque', confirm=True)
            status, result = waiting.result(timeout=3)
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_unavailable'))
        self.assertEqual(len(self.server.calls), before)

    def test_overlapping_manual_context_reviews_remain_releasable_after_restart(self):
        first, second = self.keys()
        revision = self.admin('state')['keys'][0]['revision']
        parts = [{'type': 'reasoning', 'encrypted_content': value, 'summary': []} for value in ('shared-x', 'only-y', 'only-z')]
        self.assertEqual(self.request(input=parts[:2])[0], 409)
        self.assertEqual(self.request(input=[parts[0], parts[2]])[0], 409)
        reviews = self.admin('state')['pendingOpaqueContexts']
        for item in reviews:
            self.admin('claim-context', contextId=item['id'], keyId=first, expectedRevision=revision, confirm=True)
        self.admin('release-context', contextId=reviews[0]['id'], confirm=True)
        self.stop(); self.start()
        remaining = next(item for item in self.admin('state')['pendingOpaqueContexts'] if item['id'] == reviews[1]['id'])
        self.assertTrue(remaining['userDeclared'])
        self.admin('release-context', contextId=remaining['id'], confirm=True)
        self.assertEqual(self.request(input=[parts[2]])[0], 409)
        self.assertEqual(self.server.calls, [])

    def test_waiting_context_rechecks_withdrawn_and_conflicting_ownership(self):
        first, second = self.keys()
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                opaque = [{'type': 'compaction', 'encrypted_content': 'queued-context-' + str(conflict)}]
                self.assertEqual(self.request(input=opaque)[0], 409)
                state = self.admin('state')
                context = state['pendingOpaqueContexts'][-1]
                self.admin('claim-context', contextId=context['id'], keyId=first,
                           expectedRevision=state['keys'][0]['revision'], confirm=True)
                self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(429, {'error': {'code': 'fixture_concurrency_full'}}, {'Retry-After': '1'})
                self.assertEqual(self.request()[0], 200)
                before = len(self.server.calls)
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    waiting = executor.submit(self.request, input=opaque)
                    deadline = time.monotonic() + 2
                    while not self.admin('state')['requests'] and time.monotonic() < deadline:
                        time.sleep(.025)
                    self.assertTrue(self.admin('state')['requests'], 'Context request did not queue')
                    if conflict:
                        # Fallback returning the same bytes makes ownership
                        # ambiguous while the original request is still queued.
                        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'output': opaque})
                        self.assertEqual(self.request()[0], 200)
                        expected_calls = before + 1
                    else:
                        self.admin('release-context', contextId=context['id'], confirm=True)
                        expected_calls = before
                    # If ownership is not rechecked, this successful provider
                    # lets the queued body escape as soon as cooldown ends.
                    self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': []})
                    status, result = waiting.result(timeout=3)
                self.assertEqual((status, result['error']['code']), (409, 'context_credential_unavailable'))
                self.assertEqual(len(self.server.calls), expected_calls)
                self.assertFalse(any(payload.get('input') == opaque for _, _, payload in self.server.calls))
                self.server.behaviours.clear()
                # Clear the fixture cooldown without weakening the assertion
                # that revoked context stops immediately while it is waiting.
                time.sleep(2.1)

    def test_failed_pending_context_registration_rolls_back_and_retries_storage(self):
        self.keys()
        opaque = [{'type': 'compaction', 'encrypted_content': 'pending-storage-retry'}]
        handle = self.lock_store()
        try:
            for _ in range(2):
                status, result = self.request(input=opaque)
                self.assertEqual((status, result['error']['code']), (503, 'credential_storage_failed'))
                self.assertEqual(self.admin('state')['pendingOpaqueContexts'], [])
        finally:
            self.unlock_store(handle)
        self.assertEqual(self.request(input=opaque)[0], 409)
        review = self.admin('state')['pendingOpaqueContexts'][0]['reviewCode']
        self.stop(); self.start()
        self.assertEqual(self.admin('state')['pendingOpaqueContexts'][0]['reviewCode'], review)
        self.assertEqual(self.server.calls, [])

    def test_waiting_unknown_remote_id_rechecks_newly_observed_owner(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(429, {'error': {'code': 'fixture_concurrency_full'}}, {'Retry-After': '1'})
        self.assertEqual(self.request()[0], 200)
        before = len(self.server.calls)
        with concurrent.futures.ThreadPoolExecutor() as executor:
            waiting = executor.submit(self.request, previous_response_id='resp_legacy_initially_unknown')
            deadline = time.monotonic() + 2
            while not self.admin('state')['requests'] and time.monotonic() < deadline:
                time.sleep(.025)
            self.assertTrue(self.admin('state')['requests'])
            self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'id': 'resp_legacy_initially_unknown', 'output': []})
            self.assertEqual(self.request()[0], 200)
            self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': []})
            status, result = waiting.result(timeout=3)
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error']['code'], 'context_credential_unavailable')
        self.assertEqual(len(self.server.calls), before + 1)
        self.assertFalse(any(payload.get('previous_response_id') == 'resp_legacy_initially_unknown' for _, _, payload in self.server.calls))

    def test_manual_context_binding_does_not_replace_observed_owner_and_release_retains_it(self):
        first, second = self.keys()
        opaque = [{'type': 'compaction', 'encrypted_content': 'legacy-now-observed'}]
        self.assertEqual(self.request(input=opaque)[0], 409)
        state = self.admin('state'); context = state['pendingOpaqueContexts'][0]
        self.admin('claim-context', contextId=context['id'], keyId=first, expectedRevision=state['keys'][0]['revision'], confirm=True)
        # The provider now returns these bytes itself, which establishes observed
        # ownership independently of the user's earlier declaration.
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': opaque})
        self.assertEqual(self.request(input=opaque)[0], 200)
        self.assertEqual(self.admin('state')['pendingOpaqueContexts'], [])
        self.admin('release-context', contextId=context['id'], confirm=True)
        self.admin('enable', id=first, enabled=False)
        calls = len(self.server.calls)
        self.assertEqual(self.request(input=opaque)[1]['error']['code'], 'context_credential_required')
        self.assertEqual(len(self.server.calls), calls)

    def test_known_opaque_state_cannot_cross_replacement_deletion_or_other_context_owner(self):
        first, second = self.keys()
        compacted = {'type': 'compaction', 'encrypted_content': 'opaque-creator-revision'}
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': [compacted]})
        self.assertEqual(self.request()[0], 200)
        self.admin('enable', id=first, enabled=False)
        self.assertEqual(self.request()[0], 200)  # server object belongs to Fallback
        status, result = self.request(input=[compacted], previous_response_id='resp_fixture-fallback')
        self.assertEqual((status, result['error']['code']), (409, 'incompatible_remote_objects'))
        self.admin('enable', id=first, enabled=True)
        self.admin('replace', id=first, key='fixture-primary-replacement', confirm=True)
        status, result = self.request(input=[compacted])
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_unavailable'))
        self.admin('delete', id=first, confirm=True)
        self.assertEqual(self.request(input=[compacted])[0], 409)
        self.assertEqual(len(self.server.calls), 2)

    def test_sse_output_item_opaque_ownership_is_observed_without_response_id(self):
        self.keys()
        opaque = {'type': 'reasoning', 'encrypted_content': 'sse-opaque-reasoning', 'summary': []}
        def event(h, p):
            data = ('data: ' + json.dumps({'type': 'response.output_item.done', 'item': opaque}) + '\n\n').encode()
            h.send_response(200)
            h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Content-Length', str(len(data)))
            h.send_header('Connection', 'close')
            h.end_headers()
            # Split across chunks so observation cannot rely on one transport read.
            h.wfile.write(data[:35]); h.wfile.flush()
            time.sleep(.02)
            h.wfile.write(data[35:]); h.close_connection = True
        self.server.behaviours['fixture-primary'] = event
        payload = json.dumps({'model': 'fixture-model', 'stream': True}).encode()
        status, result = self.raw(f'Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n'.encode(), payload)
        self.assertEqual(status, 200, result)
        self.assertIn(b'sse-opaque-reasoning', result)
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        status, result = self.request(input=[opaque])
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_required'))
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary'] * 2)

    def test_sse_standard_field_formats_keep_opaque_and_response_owners_after_restart(self):
        primary, fallback = self.keys()
        variants = []
        for index, (ending, prefix, multiline, eof, bom) in enumerate([
                ('\n', 'data:', False, False, False),
                ('\r\n', 'data: ', True, False, False),
                ('\r', 'data:', True, False, False),
                ('\n', 'data: ', False, True, False),
                ('\n', 'data:', True, True, False),
                ('\n', 'data:  ', True, False, True)]):
            opaque = {'type': 'reasoning', 'encrypted_content': f'sse-format-context-{index}', 'summary': []}
            response_id = f'resp_sse_format_{index}'
            event = {'type': 'response.completed', 'response': {'id': response_id, 'output': [opaque]}}
            value = json.dumps(event, indent=2) if multiline else json.dumps(event)
            # Comments and other fields are ignored, even between data fields.
            fields = [': fixture comment', 'event: response.completed', 'data', 'id: fixture-id']
            # The empty `data` field contributes a leading JSON whitespace newline.
            for line in value.splitlines():
                fields.extend([prefix + line, ': interleaved comment'])
            if eof:
                fields.pop()  # Final data field, without a newline or blank event delimiter.
            wire = (('\ufeff' if bom else '') + ending.join(fields) + ('' if eof else ending * 2)).encode()
            def events(h, payload, data=wire):
                h.send_response(200)
                h.send_header('Content-Type', 'text/event-stream')
                h.send_header('Content-Length', str(len(data)))
                h.send_header('Connection', 'close')
                h.end_headers()
                # Include CRLF split across separate writes and UTF-8 split bytes.
                for start in range(0, len(data), 7):
                    h.wfile.write(data[start:start + 7]); h.wfile.flush()
                    time.sleep(.001)
                h.close_connection = True
            self.server.behaviours['fixture-primary'] = events
            with self.subTest(format=index):
                payload = json.dumps({'model': 'fixture-model', 'stream': True}).encode()
                port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
                connection.request('POST', '/v1/responses', payload, {
                    'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': 'application/json'})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), wire)  # No transport rewrite.
                connection.close()
            variants.append((opaque, response_id))
        self.server.behaviours.clear()
        self.admin('primary', id=fallback)
        self.stop(); self.start()
        for opaque, response_id in variants:
            with self.subTest(continuation=response_id):
                status, result = self.request(input=[opaque], previous_response_id=response_id)
                self.assertEqual(status, 200, result)
                self.assertEqual(self.server.calls[-1][0], 'fixture-primary')
        self.assertEqual(len(self.server.calls), len(variants) * 2)

    def test_sse_event_larger_than_one_mib_keeps_ownership(self):
        primary, fallback = self.keys()
        opaque = {'type': 'reasoning', 'encrypted_content': 'x' * (1048576 + 256), 'summary': []}
        data = ('data:' + json.dumps({'type': 'response.output_item.done', 'item': opaque}) + '\n\n').encode()
        def event(h, payload):
            h.send_response(200)
            h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Content-Length', str(len(data)))
            h.send_header('Connection', 'close')
            h.end_headers(); h.wfile.write(data); h.close_connection = True
        self.server.behaviours['fixture-primary'] = event
        payload = json.dumps({'model': 'fixture-model', 'stream': True}).encode()
        status, result = self.raw(f'Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n'.encode(), payload)
        self.assertEqual(status, 200)
        self.assertTrue(result.endswith(b'0\r\n\r\n'))
        self.server.behaviours.clear()
        self.admin('primary', id=fallback)
        self.assertEqual(self.request(input=[opaque])[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-primary')

    def test_oversized_sse_event_stops_accepted_stream_without_replay(self):
        self.keys()
        def oversized(h, payload):
            h.send_response(200)
            h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Connection', 'close')
            h.end_headers()
            try:
                # Each line is small, but accumulated data exceeds the same
                # 64 MiB response bound used for non-streaming JSON.
                h.wfile.write(b'data:{"type":"response.completed", "padding":"\n')
                block = b'data:' + b'x' * 1048576 + b'\n'
                for _ in range(65):
                    h.wfile.write(block); h.wfile.flush()
                h.wfile.write(b'data:","response":{"id":"resp_oversize_unobserved"}}\n\n')
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            h.close_connection = True
        self.server.behaviours['fixture-primary'] = oversized
        port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
        connection.request('POST', '/v1/responses', json.dumps({'model': 'fixture-model', 'stream': True}), {
            'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': 'application/json'})
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        received = 0
        with self.assertRaises(http.client.IncompleteRead):
            while block := response.read(65536):
                received += len(block)
        connection.close()
        self.assertLess(received, 65 * 1048576)
        self.assertEqual([row[0] for row in self.server.calls], ['fixture-primary'])
        # An accepted stream cannot be replaced with another HTTP response; the
        # incomplete chunk framing makes the failure observable to its caller.
        self.assertEqual(self.admin('state')['requests'], [])

    def test_opaque_ownership_storage_failure_does_not_return_new_context_or_replay(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(
            200, {'output': [{'type': 'compaction', 'encrypted_content': 'not-persisted-opaque-context'}]})
        blocked = self.profile / 'remote-object-owners'
        blocked.write_text('synthetic storage obstruction')
        try:
            status, result = self.request()
            self.assertEqual((status, result['error']['code']), (503, 'credential_storage_failed'))
            self.assertNotIn('not-persisted-opaque-context', json.dumps(result))
            self.assertEqual(len(self.server.calls), 1)
        finally:
            blocked.unlink()
        status, result = self.request(input=[{'type': 'compaction', 'encrypted_content': 'not-persisted-opaque-context'}])
        self.assertEqual((status, result['error']['code']), (409, 'opaque_context_credential_unknown'))
        self.assertEqual(len(self.server.calls), 1)

    def test_sse_ownership_storage_failure_stops_before_completing_event_without_replay(self):
        self.keys()
        data = b'data:{"type":"response.output_item.done","item":{"type":"reasoning","encrypted_content":"sse-storage-failure-context"}}\n\n'
        def event(h, payload):
            h.send_response(200)
            h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Content-Length', str(len(data)))
            h.send_header('Connection', 'close')
            h.end_headers(); h.wfile.write(data); h.close_connection = True
        self.server.behaviours['fixture-primary'] = event
        blocked = self.profile / 'remote-object-owners'
        blocked.write_text('synthetic storage obstruction')
        try:
            payload = json.dumps({'model': 'fixture-model', 'stream': True}).encode()
            status, result = self.raw(f'Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n'.encode(), payload)
            self.assertEqual(status, 200)
            self.assertNotIn(b'sse-storage-failure-context', result)
            self.assertFalse(result.endswith(b'0\r\n\r\n'))
            self.assertEqual([row[0] for row in self.server.calls], ['fixture-primary'])
        finally:
            blocked.unlink()
        status, result = self.request(input=[{'type': 'reasoning', 'encrypted_content': 'sse-storage-failure-context'}])
        self.assertEqual((status, result['error']['code']), (409, 'opaque_context_credential_unknown'))
        self.assertEqual(len(self.server.calls), 1)

    def test_identical_opaque_bytes_from_different_credentials_do_not_prove_portability(self):
        first, second = self.keys()
        opaque = {'type': 'reasoning', 'summary': [], 'encrypted_content': 'ambiguous-opaque-fixture'}
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(200, {'output': [opaque]})
        self.server.behaviours['fixture-fallback'] = lambda h, p: h.reply(200, {'output': [opaque]})
        self.assertEqual(self.request()[0], 200)
        self.admin('enable', id=first, enabled=False)
        self.assertEqual(self.request()[0], 200)
        status, result = self.request(input=[opaque])
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_unavailable'))
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary', 'fixture-fallback'])

    def test_tool_schema_field_named_encrypted_content_is_not_opaque_provider_state(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_concurrency_full'
        payload = {'model': 'fixture-model', 'input': 'portable context', 'tools': [
            {'type': 'function', 'name': 'fixture', 'parameters': {
                'type': 'object', 'properties': {'encrypted_content': {'type': 'string'}}}}]}
        status, result = self.call('/v1/responses', payload)
        self.assertEqual(status, 200, result)
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary', 'fixture-fallback'])
        self.assertTrue(all(call[2] == payload for call in self.server.calls))

    def test_upstream_error_cannot_echo_credential_as_error_code(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = lambda h, p: h.reply(400, {'error': {'code': 'fixture-primary', 'message': 'fixture-primary'}})
        status, result = self.request()
        self.assertEqual(status, 400)
        self.assertNotIn('fixture-primary', json.dumps(result))

    def test_runtime_headers_are_preserved_without_forwarding_local_token(self):
        self.keys()
        observed = {}
        def headers(h, p):
            for name in ['User-Agent', 'Accept-Language', 'x-openai-actor-authorization', 'Authorization']:
                observed[name] = h.headers.get(name)
            return h.reply(200, {'output': 'fixture'})
        self.server.behaviours['fixture-primary'] = headers
        status, result = self.call('/v1/responses', {'model': 'fixture-model'}, headers={
            'User-Agent': 'codex_cli_fixture/1', 'Accept-Language': 'en',
            'x-openai-actor-authorization': 'local-image-extension'})
        self.assertEqual(status, 200, result)
        self.assertEqual(observed, {'User-Agent': 'codex_cli_fixture/1', 'Accept-Language': 'en', 'x-openai-actor-authorization': 'local-image-extension', 'Authorization': 'Bearer fixture-primary'})

    def test_compressed_body_is_rejected_before_uninspected_routing(self):
        self.keys()
        status, result = self.call('/v1/responses', {'model': 'fixture-model'}, headers={'Content-Encoding': 'zstd'})
        self.assertEqual(status, 415, result)
        self.assertEqual(result['error']['code'], 'unsupported_content_encoding')
        self.assertEqual(self.server.calls, [])

    def test_multipart_image_edit_uses_its_selected_model_pool(self):
        first, second = self.keys()
        self.admin('assign', id=second, model='image-model')
        self.admin('primary', id=second, model='image-model')
        boundary = 'cubeFixtureBoundary'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\nimage-model\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="fixture.png"\r\nContent-Type: image/png\r\n\r\nfixture\r\n--{boundary}--\r\n').encode()
        req = urllib.request.Request(self.session['baseUrl'] + '/images/edits', data=body,
            headers={'Authorization': 'Bearer ' + self.session['token'], 'Content-Type': f'multipart/form-data; boundary={boundary}'})
        with urllib.request.urlopen(req, timeout=5) as response:
            self.assertEqual(response.status, 200)
            response.read()
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_stream_disconnect_is_never_replayed_or_appended_with_json_error(self):
        self.keys()
        def broken(h, payload):
            h.send_response(200)
            h.send_header('Content-Type', 'text/event-stream')
            h.send_header('Content-Length', '10000')
            h.end_headers()
            h.wfile.write(b'data: {"type":"response.output_text.delta","delta":"partial"}\n\n')
            h.wfile.flush()
            h.close_connection = True
        self.server.behaviours['fixture-primary'] = broken
        req = urllib.request.Request(self.session['baseUrl'] + '/responses', data=json.dumps({'model': 'fixture-model'}).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.session['token']})
        output = b''
        with urllib.request.urlopen(req, timeout=8) as response:
            try:
                output = response.read()
            except http.client.IncompleteRead as error:
                output = error.partial
        self.assertIn(b'partial', output)
        self.assertNotIn(b'local_request_failed', output)
        self.assertEqual(len(self.server.calls), 1)

    def test_queue_cancellation_prevents_future_attempt(self):
        self.keys()
        self.server.behaviours.update({'fixture-primary': 'fixture_shared_capacity'})
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(self.request)
            deadline = time.monotonic() + 3
            pending = []
            while time.monotonic() < deadline:
                pending = self.admin('state')['requests']
                if pending and pending[0]['status'].startswith('All enabled keys are busy.') and len(self.server.calls) == 1:
                    break
                time.sleep(.025)
            self.assertTrue(pending)
            self.admin('cancel', requestId=pending[0]['requestId'])
            status, result = future.result(timeout=3)
        self.assertEqual(status, 499, result)
        self.assertEqual(len(self.server.calls), 1)

    def test_cancel_while_provider_has_not_accepted_does_not_replay(self):
        self.keys()
        entered, release = threading.Event(), threading.Event()
        def not_accepted(h, payload):
            entered.set()
            release.wait(3)
            try:
                return h.reply(200, {'output': 'response after cancellation'})
            except OSError:
                pass
        self.server.behaviours['fixture-primary'] = not_accepted
        with concurrent.futures.ThreadPoolExecutor() as executor:
            request = executor.submit(self.request)
            self.assertTrue(entered.wait(2))
            active = self.admin('state')['requests']
            self.assertEqual(len(active), 1)
            try:
                self.admin('cancel', requestId=active[0]['requestId'])
                self.assertEqual(request.result(timeout=3)[0], 499)
            finally:
                release.set()
        self.assertEqual([call[0] for call in self.server.calls], ['fixture-primary'])

    def test_socket_disconnect_cancels_waiter_before_another_attempt(self):
        self.keys()
        self.server.behaviours['fixture-primary'] = 'fixture_shared_capacity'
        port = int(self.session['baseUrl'].split(':')[2].split('/')[0])
        client = socket.create_connection(('127.0.0.1', port))
        body = json.dumps({'model': 'fixture-model'}).encode()
        head = f'POST /v1/responses HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {self.session["token"]}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n'.encode()
        client.sendall(head + body)
        deadline = time.monotonic() + 3
        while not self.server.calls and time.monotonic() < deadline:
            time.sleep(.025)
        client.close()
        time.sleep(.3)
        self.assertEqual(self.admin('state')['requests'], [])
        self.assertEqual(len(self.server.calls), 1)

    def test_accepted_stream_survives_disable_and_shared_inflight_is_visible(self):
        first, second = self.keys()
        entered = threading.Event()
        release = threading.Event()
        def slow(h, payload):
            h.send_response(200)
            h.send_header('Content-Type', 'application/json')
            raw = json.dumps({'output': 'done'}).encode()
            h.send_header('Content-Length', str(len(raw)))
            h.send_header('Connection', 'close')
            h.end_headers()
            h.wfile.flush()
            entered.set()
            release.wait(3)
            h.wfile.write(raw)
            h.close_connection = True
        self.server.behaviours['fixture-primary'] = slow
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(self.request)
            self.assertTrue(entered.wait(3))
            self.assertEqual(self.admin('state')['keys'][0]['status'], 'In use')
            self.admin('enable', id=first, enabled=False)
            self.assertEqual(self.request()[0], 200)
            release.set()
            self.assertEqual(future.result(timeout=3)[0], 200)
        self.assertEqual([x[0] for x in self.server.calls], ['fixture-primary', 'fixture-fallback'])

    def test_legacy_dpapi_migration(self):
        self.migrate_legacy_fixture('fixture-migrated')
        state = self.admin('state')
        self.assertEqual(state['keys'][0]['name'], 'Primary key')
        self.assertEqual(state['pool']['primaryId'], state['keys'][0]['id'])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated')

    def test_retained_launcher_key_change_updates_migrated_key_without_changing_pools(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        fallback = self.add('Fallback', 'fixture-fallback')
        self.admin('assign', id=first, model='fixture-model-2')
        self.admin('enable', id=first, model='fixture-model-2', enabled=False)
        self.admin('fallback', enabled=False)
        before = self.admin('state')
        other_before = self.admin('state', model='fixture-model-2')
        revision = self.saved_library_fixture()['keys'][0]['revision']
        self.assertEqual(self.request()[0], 200)
        self.server.behaviours['fixture-migrated-a'] = lambda h, p: h.reply(401, {'error': {'code': 'invalid_api_key'}})
        self.assertEqual(self.request()[0], 401)
        self.stop()
        self.write_legacy_fixture('fixture-migrated-b')
        self.start()
        after = self.admin('state')
        self.assertEqual(after['pool'], before['pool'])
        self.assertEqual(self.admin('state', model='fixture-model-2')['pool'], other_before['pool'])
        self.assertEqual(after['pool']['fallbackIds'], [fallback])
        self.assertEqual(after['keys'][0]['status'], 'Ready')
        self.assertNotEqual(self.saved_library_fixture()['keys'][0]['revision'], revision)
        self.assertEqual(self.request(previous_response_id='resp_fixture-migrated-a')[1]['error']['code'], 'context_credential_unavailable')
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated-b')
        self.assertNotIn('fixture-migrated-b', json.dumps(after))

    def test_unchanged_legacy_file_does_not_undo_in_app_replacement(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        self.admin('replace', id=first, key='fixture-modern-c', confirm=True)
        revision = self.saved_library_fixture()['keys'][0]['revision']
        self.stop()
        self.start()
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-modern-c')
        self.assertEqual(self.saved_library_fixture()['keys'][0]['revision'], revision)

    def test_late_legacy_key_change_never_enables_a_disabled_assignment(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        self.add('Fallback', 'fixture-fallback')
        self.admin('enable', id=first, enabled=False)
        before = self.admin('state')['pool']
        self.stop()
        self.write_legacy_fixture('fixture-migrated-b')
        self.start()
        self.assertEqual(self.admin('state')['pool'], before)
        self.assertEqual(self.admin('state')['keys'][0]['status'], 'Off')
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_late_legacy_key_change_never_restores_removed_or_deleted_primary(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        self.add('Fallback', 'fixture-fallback')
        self.admin('remove', id=first)
        before = self.admin('state')['pool']
        self.stop()
        self.write_legacy_fixture('fixture-migrated-b')
        self.start()
        self.assertEqual(self.admin('state')['pool'], before)
        self.admin('delete', id=first, confirm=True)
        before = self.admin('state')
        self.stop()
        self.write_legacy_fixture('fixture-migrated-c')
        self.start()
        after = self.admin('state')
        self.assertEqual(after['pool'], before['pool'])
        self.assertEqual(after['keys'], before['keys'])
        self.assertIn('No key was restored', after['status'])
        self.assertIn('Manage API keys', after['status'])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_legacy_replacement_already_in_library_requires_explicit_assignment_choice(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        second = self.add('Fallback', 'fixture-fallback')
        before = self.admin('state')
        self.stop()
        self.write_legacy_fixture('fixture-fallback')
        self.start()
        after = self.admin('state')
        self.assertEqual(after['pool'], before['pool'])
        self.assertEqual(after['keys'], before['keys'])
        self.assertIn('already saved as another key', after['status'])
        self.assertIn('Manage API keys', after['status'])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated-a')
        self.admin('primary', id=second)
        self.stop()
        self.start()
        self.assertEqual(self.admin('state')['pool']['primaryId'], second)
        self.assertEqual(len(self.admin('state')['keys']), 2)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-fallback')

    def test_earlier_library_without_legacy_fingerprint_establishes_baseline_without_overwrite(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        self.admin('replace', id=first, key='fixture-modern-c', confirm=True)
        self.stop()
        saved = self.saved_library_fixture()
        for field in ['legacyTrackingInitialized', 'legacyFingerprint', 'legacyNotice']:
            saved.pop(field, None)
        (self.profile / 'api-keys.dpapi').write_bytes(self.fixture_dpapi(json.dumps(saved).encode(), protect=True))
        self.start()
        self.assertIn('No key was overwritten', self.admin('state')['status'])
        self.assertTrue(self.saved_library_fixture()['legacyTrackingInitialized'])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-modern-c')
        self.stop()
        self.write_legacy_fixture('fixture-later-d')
        self.start()
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-later-d')

    def test_missing_or_corrupt_legacy_file_keeps_existing_library_usable(self):
        self.migrate_legacy_fixture()
        self.stop()
        legacy_path = self.profile / 'openai-api-key.dpapi'
        legacy_path.unlink()
        self.start()
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated-a')
        self.stop()
        legacy_path.write_text('synthetic corrupt legacy data')
        self.start()
        self.assertIn('could not be read', self.admin('state')['status'])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated-a')

    def test_corrupt_legacy_on_fresh_install_opens_empty_manager_for_recovery(self):
        self.stop()
        (self.profile / 'api-keys.dpapi').unlink()
        (self.profile / 'openai-api-key.dpapi').write_text('synthetic corrupt legacy data')
        self.start()
        state = self.admin('state')
        self.assertEqual(state['keys'], [])
        self.assertIn('Use Manage API keys to add a key', state['status'])
        added = self.add('Primary', 'fixture-new-primary')
        self.assertEqual(self.admin('state')['pool']['primaryId'], added)
        self.assertEqual(self.request()[0], 200)

    def test_legacy_tracking_works_without_a_default_model_or_a_phantom_pool(self):
        self.migrate_legacy_fixture(default_model=None)
        self.assertEqual(self.saved_library_fixture()['pools'], {})
        self.stop()
        self.write_legacy_fixture('fixture-migrated-b')
        self.start(default_model=None)
        self.assertEqual(self.saved_library_fixture()['pools'], {})
        status, result = self.call('/v1/responses', {'model': 'chosen-model', 'input': 'synthetic portable context'})
        self.assertEqual(status, 200, result)
        self.assertEqual(self.server.calls[-1][0], 'fixture-migrated-b')

    def test_explicit_legacy_import_does_not_duplicate_or_restore_a_deleted_key(self):
        self.migrate_legacy_fixture()
        first = self.admin('state')['pool']['primaryId']
        self.add('Fallback', 'fixture-fallback')
        self.stop()
        self.write_legacy_fixture('fixture-fallback')
        self.start('--import-legacy')
        self.assertEqual(len(self.admin('state')['keys']), 2)
        self.assertEqual(self.admin('state')['pool']['primaryId'], first)
        self.admin('delete', id=first, confirm=True)
        before = self.admin('state')
        self.stop()
        self.write_legacy_fixture('fixture-other-key')
        self.start('--import-legacy')
        self.assertEqual(self.admin('state')['pool'], before['pool'])
        self.assertEqual(self.admin('state')['keys'], before['keys'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
