"""Verify 95/190 compaction through the actual bundled Windows app-server.

Uses an isolated local HTTP SSE provider and synthetic messages/credentials only.
This is a native protocol check, not a GUI or live-provider permission check.
No counter seeding, manual compact command, or synthetic app-server event is used.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import urllib.request

from check_native_compaction import MODEL, NativeSession, sha256

FIXTURE_KEY = 'fixture-native-95-cadence-only'
PROMPT = 'SYNTHETIC_NATIVE_95_CADENCE_TURN'


class Provider(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        with self.server.lock:
            seq = len(self.server.requests) + 1
            self.server.requests.append({'path': self.path,
                'credentialCorrect': self.headers.get('Authorization') == 'Bearer ' + FIXTURE_KEY,
                'modelCorrect': body.get('model') == MODEL})
        item_id = 'msg_cadence_' + str(seq)
        response_id = 'resp_cadence_' + str(seq)
        item = {'type': 'message', 'role': 'assistant', 'id': item_id,
                'content': [{'type': 'output_text', 'text': 'Synthetic cadence response.', 'annotations': []}]}
        events = [
            {'type': 'response.created', 'response': {'id': response_id, 'status': 'in_progress'}},
            {'type': 'response.output_item.added', 'output_index': 0,
             'item': {'type': 'message', 'role': 'assistant', 'id': item_id, 'content': []}},
            {'type': 'response.output_text.delta', 'item_id': item_id, 'output_index': 0,
             'content_index': 0, 'delta': 'Synthetic cadence response.'},
            {'type': 'response.output_item.done', 'output_index': 0, 'item': item},
            {'type': 'response.completed', 'response': {'id': response_id, 'status': 'completed',
             'output': [item], 'usage': {'input_tokens': 2, 'output_tokens': 2, 'total_tokens': 4}}},
        ]
        data = ''.join('event: ' + event['type'] + '\ndata: ' + json.dumps(event) + '\n\n'
                       for event in events).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True


def read_counter(path, thread):
    return json.loads(path.read_text(encoding='utf8'))['Chats'][thread]


def wait_counter(path, thread, expected, compacted, timeout=45):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            last = read_counter(path, thread)
            if last['CompletedTurns'] == expected and last['CompactedThrough'] == compacted and not last['Pending']:
                return last
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.02)
    raise RuntimeError('Counter did not reach expected cadence state: ' +
                       str({key: last.get(key) if last else None for key in
                            ('CompletedTurns', 'CompactedThrough', 'Pending')}))


class CadenceSession(NativeSession):
    def turn(self, thread_id, text):
        started = self.rpc('turn/start', {'threadId': thread_id,
            'input': [{'type': 'text', 'text': text, 'text_elements': []}]})
        turn_id = started['turn']['id']
        # An automatic compaction also emits turn/completed. Match the user's
        # actual returned turn ID instead of accepting another turn's event.
        complete = lambda event: event.get('method') == 'turn/completed' and \
            event.get('params', {}).get('threadId') == thread_id and \
            event['params'].get('turn', {}).get('id') == turn_id
        message = next((event for event in self.events if complete(event)), None)
        if message is None:
            message = self.wait(complete)
        if message['params']['turn'].get('status') != 'completed':
            raise RuntimeError('A synthetic cadence user turn failed')
        return turn_id

    def flush(self, thread):
        # A real local RPC drains already emitted notifications without starting
        # a provider request or changing counters.
        return self.rpc('thread/read', {'threadId': thread, 'includeTurns': True})


def compact_ids(events, thread):
    ids = set()
    for event in events:
        params = event.get('params', {})
        if params.get('threadId') != thread:
            continue
        turn = params.get('turn', {})
        if event.get('method') == 'turn/completed' and any(
                item.get('type') == 'contextCompaction' for item in turn.get('items', [])):
            ids.add(turn['id'])
        if event.get('method') == 'item/completed' and params.get('item', {}).get('type') == 'contextCompaction':
            ids.add(params['turnId'])
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--broker', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Actual bundled Windows app-server is required')
    bundle, cli, output = args.bundle.resolve(), args.cli.resolve(), args.output.resolve()
    broker_path = args.broker.resolve() if args.broker else bundle / 'company-broker.exe'
    paths = {'company-cli.exe': cli, 'company-broker.exe': broker_path,
             'app/resources/codex.exe': bundle / 'app/resources/codex.exe'}
    if any(not path.is_file() for path in paths.values()):
        parser.error('Native fixture component missing')
    output.mkdir(parents=True, exist_ok=False)
    profile, home, state, working = [output / name for name in ('profile', 'code-home', 'counters', 'working')]
    for directory in (profile, home, state, working):
        directory.mkdir()
    session_file, counter_file = profile / 'broker-session.json', state / 'turn-counters.json'
    server = ThreadingHTTPServer(('127.0.0.1', 0), Provider)
    server.requests, server.lock = [], threading.Lock()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    endpoint = 'http://127.0.0.1:' + str(server.server_port) + '/v1'
    (home / 'config.toml').write_text('''model="gpt-6.1-sol"
model_provider="OpenAI"
model_reasoning_effort="low"
approval_policy="never"
sandbox_mode="read-only"
web_search="disabled"
[model_providers.OpenAI]
name="Isolated synthetic cadence fixture"
base_url="ENDPOINT"
wire_api="responses"
env_key="OPENAI_API_KEY"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
[features]
api_key_model_discovery=false
[analytics]
enabled=false
'''.replace('ENDPOINT', endpoint), encoding='utf8')
    broker, session = None, None
    started_at = time.monotonic()
    result = {'check': 'actual bundled native app-server 95/190 cadence and persistence',
              'liveProvider': False, 'guiCheck': False, 'counterSeeding': False,
              'manualCompactCommands': 0, 'syntheticAppServerEvents': 0,
              'componentHashes': {name: sha256(path) for name, path in paths.items()},
              'checkpoints': []}
    all_events, user_turn_ids = [], set()
    try:
        broker = subprocess.Popen([str(broker_path), '--profile', str(profile), '--provider', endpoint,
            '--model', MODEL, '--session', str(session_file), '--owner-pid', str(os.getpid()),
            '--test-upstream-http'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 12
        while not session_file.exists() and time.monotonic() < deadline:
            if broker.poll() is not None:
                raise RuntimeError('Cadence fixture broker exited')
            time.sleep(.05)
        auth = json.loads(session_file.read_text(encoding='utf8'))
        request = urllib.request.Request(auth['adminUrl'],
            data=json.dumps({'op': 'add', 'name': 'Synthetic cadence Primary', 'key': FIXTURE_KEY, 'model': MODEL}).encode(),
            headers={'Authorization': 'Bearer ' + auth['token'], 'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=10) as response:
            json.load(response)

        def new_session(label):
            return CadenceSession(bundle, home, session_file, working, state, label, cli)

        session = new_session('native95-first')
        first_pid = session.process.pid
        thread = session.rpc('thread/start', {'cwd': str(working), 'approvalPolicy': 'never',
            'sandbox': 'read-only', 'model': MODEL})['thread']['id']
        other = session.rpc('thread/start', {'cwd': str(working), 'approvalPolicy': 'never',
            'sandbox': 'read-only', 'model': MODEL})['thread']['id']

        def checkpoint(count, compacted, expected_compactions):
            wait_counter(counter_file, thread, count, compacted)
            session.flush(thread)
            ids = compact_ids(all_events + session.events, thread)
            if len(ids) != expected_compactions:
                raise RuntimeError('Incorrect native compaction event count: ' + str(len(ids)))
            result['checkpoints'].append({'completedTurns': count, 'compactedThrough': compacted,
                'distinctNativeCompactionTurns': len(ids), 'pending': False})
            print(json.dumps(result['checkpoints'][-1]), flush=True)

        for number in range(1, 101):
            user_turn_ids.add(session.turn(thread, PROMPT + ' ' + str(number)))
            if number in (80, 94):
                checkpoint(number, 0, 0)
            if number == 95:
                checkpoint(95, 95, 1)
            if number in (20, 40, 60, 80, 100):
                session.turn(other, PROMPT + ' independent chat ' + str(number))
        checkpoint(100, 95, 1)
        wait_counter(counter_file, other, 5, 0)
        session.flush(other)
        if compact_ids(session.events, other):
            raise RuntimeError('Independent chat compacted early')
        all_events.extend(session.events)
        session.close()
        session = None
        result['firstNativeSessionExitedZero'] = True

        session = new_session('native95-resumed')
        second_pid = session.process.pid
        resumed = session.rpc('thread/resume', {'threadId': thread, 'cwd': str(working),
            'approvalPolicy': 'never', 'sandbox': 'read-only', 'model': MODEL})
        if resumed['thread']['id'] != thread:
            raise RuntimeError('Native resume changed the chat identity')
        checkpoint(100, 95, 1)
        for number in range(101, 191):
            user_turn_ids.add(session.turn(thread, PROMPT + ' ' + str(number)))
            if number in (160, 189):
                checkpoint(number, 95, 1)
            if number == 190:
                checkpoint(190, 190, 2)
        wait_counter(counter_file, other, 5, 0)
        all_events.extend(session.events)
        session.close()
        session = None
        result['secondNativeSessionExitedZero'] = True
        result['nativeProcessRestarted'] = first_pid != second_pid
        result['nativeThreadResumed'] = True
        result['userCompletedTurns'] = len(user_turn_ids)
        result['independentChatCompletedTurns'] = 5
        result['independentChatCompactionTurns'] = len(compact_ids(all_events, other))
        result['nativeCompactionTurns'] = len(compact_ids(all_events, thread))
        result['providerRequests'] = len(server.requests)
        result['providerPaths'] = sorted(set(row['path'] for row in server.requests))
        result['fixtureCredentialAndModelVerified'] = bool(server.requests) and all(
            row['credentialCorrect'] and row['modelCorrect'] for row in server.requests)
        result['noPrivateRpcResponsesExposed'] = not any(
            str(event.get('id', '')).startswith('company-compact:') for event in all_events)
        text = counter_file.read_text(encoding='utf8')
        result['countersExcludeSyntheticMessageAndCredential'] = PROMPT not in text and FIXTURE_KEY not in text
        result['passed'] = (result['userCompletedTurns'] == 190 and result['nativeCompactionTurns'] == 2
            and result['independentChatCompactionTurns'] == 0 and result['nativeProcessRestarted']
            and result['fixtureCredentialAndModelVerified'] and result['noPrivateRpcResponsesExposed']
            and result['countersExcludeSyntheticMessageAndCredential'])
        result['elapsedSeconds'] = round(time.monotonic() - started_at, 3)
        if not result['passed']:
            raise RuntimeError('Native cadence verification failed')
    except Exception as error:
        result['passed'] = False
        result['error'] = str(error)
        raise
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                if session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=10)
        if broker is not None and broker.poll() is None:
            broker.terminate()
            broker.wait(timeout=10)
        server.shutdown()
        server.server_close()
        result['ownedProcessesStopped'] = (broker is None or broker.poll() is not None) and (
            session is None or session.process.poll() is not None)
        (output / 'native-cadence-result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
