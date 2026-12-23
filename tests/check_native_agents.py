"""Actual bundled native agent scheduling against a scripted localhost provider.

The provider is synthetic: this proves native spawning and key routing, not live
Astra access. No credentials, personal chats or billable requests are used.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
import subprocess
import urllib.request
import queue

from check_native_compaction import NativeSession, sha256, response_sse

MODEL = 'gpt-6.3-astra'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--broker', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', choices=['gpt-6.1-sol', 'gpt-6.3-astra'], default='gpt-6.1-sol')
    args = parser.parse_args()
    global MODEL
    MODEL = args.model
    bundle = args.bundle.resolve(); output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    profile = output / 'profile'; profile.mkdir()
    home = output / 'home'; home.mkdir()
    work = output / 'working'; work.mkdir()
    counters = output / 'counters'; counters.mkdir()
    session_file = profile / 'session.json'
    observations = []; root_round = 0
    condition = threading.Condition(); release = threading.Event()
    active = set(); max_active = 0; children = {}

    def calls_sse(sequence, calls):
        events = [{'type': 'response.created', 'response': {'id': 'resp_agents_' + str(sequence), 'status': 'in_progress'}}]
        for index, call in enumerate(calls):
            events.extend([
                {'type': 'response.output_item.added', 'output_index': index, 'item': {**call, 'arguments': ''}},
                {'type': 'response.function_call_arguments.delta', 'item_id': call['id'], 'output_index': index, 'delta': call['arguments']},
                {'type': 'response.function_call_arguments.done', 'item_id': call['id'], 'output_index': index, 'arguments': call['arguments']},
                {'type': 'response.output_item.done', 'output_index': index, 'item': call}])
        events.append({'type': 'response.completed', 'response': {'id': 'resp_agents_' + str(sequence), 'status': 'completed', 'output': calls, 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}})
        return ''.join('event: ' + e['type'] + '\ndata: ' + json.dumps(e) + '\n\n' for e in events).encode()

    def call(name, index, arguments):
        return {'type': 'function_call', 'id': 'fc_agents_' + str(index), 'call_id': 'call_agents_' + str(index),
                'namespace': 'collaboration', 'name': name, 'arguments': json.dumps(arguments)}
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *_): pass
        def reply(self, raw, kind):
            self.send_response(200)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'close'); self.end_headers()
            self.wfile.write(raw); self.close_connection = True
        def do_GET(self):
            self.reply(json.dumps({'data': [{'id': MODEL, 'object': 'model'}]}).encode(), 'application/json')
        def do_POST(self):
            nonlocal root_round, max_active
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))))
            metadata = json.loads((body.get('client_metadata') or {}).get('x-codex-turn-metadata', '{}'))
            agent = metadata.get('agent_name', '/root')
            slot = {'Bearer fixture-agents-primary': 'primary', 'Bearer fixture-agents-fallback': 'fallback'}.get(self.headers.get('Authorization'), 'unknown')
            row = {'model': body.get('model'), 'wireEffort': (body.get('reasoning') or {}).get('effort'), 'resolvedEffort': metadata.get('reasoning_effort'), 'agent': agent, 'slot': slot}
            with condition:
                observations.append(row)
            if agent != '/root':
                with condition:
                    active.add(agent); children[agent] = row; max_active = max(max_active, len(active)); condition.notify_all()
                try:
                    if not release.wait(45): raise RuntimeError('Native child barrier timed out')
                    self.reply(response_sse(200 + len(children), 'Synthetic read-only child complete.'), 'text/event-stream')
                finally:
                    with condition: active.discard(agent); condition.notify_all()
                return
            root_round += 1
            if root_round == 1:
                tools = [tool for item in body.get('input', []) if item.get('type') == 'additional_tools' for namespace in item.get('tools', []) if namespace.get('name') == 'collaboration' for tool in namespace.get('tools', [])]
                spawn = next((t for t in tools if t.get('name') == 'spawn_agent'), None)
                assert spawn and {'model', 'reasoning_effort'} <= set(spawn['parameters']['properties']), 'Native model overrides unavailable'
                calls = [call('spawn_agent', i, {'task_name': 'audit_' + str(i).zfill(2), 'message': 'Synthetic read-only child ' + str(i) + '. Do not use tools or write files.', 'fork_turns': 'none', 'model': MODEL, 'reasoning_effort': 'ultra'}) for i in range(10)]
                self.reply(calls_sse(root_round, calls), 'text/event-stream')
            elif root_round == 2:
                with condition:
                    condition.wait_for(lambda: len(active) == 10, timeout=30)
                self.reply(calls_sse(root_round, [call('list_agents', 20, {})]), 'text/event-stream')
            else:
                tool_outputs = [item for item in body.get('input', []) if item.get('type') == 'function_call_output' and item.get('call_id') == 'call_agents_20']
                if tool_outputs:
                    (output / 'native-list-agents.json').write_text(json.dumps(tool_outputs, indent=2), encoding='utf-8')
                self.reply(response_sse(100 + root_round, 'Synthetic parent finished launching all children.'), 'text/event-stream')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    broker = native = None
    result = None
    try:
        endpoint = 'http://127.0.0.1:' + str(server.server_port) + '/v1'
        config = (Path(__file__).resolve().parents[1] / 'client/company-config.toml').read_text()
        config = config.replace('https://api.xingchiapi.com/v1', endpoint).replace('model = "gpt-6.1-sol"', 'model = "' + MODEL + '"').replace('model_reasoning_effort = "max"', 'model_reasoning_effort = "ultra"').replace('approval_policy = "on-request"', 'approval_policy = "never"').replace('sandbox_mode = "danger-full-access"', 'sandbox_mode = "read-only"').replace('web_search = "live"', 'web_search = "disabled"')
        (home / 'config.toml').write_text(config, encoding='utf-8')
        broker = subprocess.Popen([str(args.broker.resolve()), '--profile', str(profile), '--provider', endpoint,
            '--model', MODEL, '--session', str(session_file), '--owner-pid', str(os.getpid()), '--test-upstream-http'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 12
        while not session_file.exists() and time.monotonic() < deadline:
            if broker.poll() is not None: raise RuntimeError('Broker exited')
            time.sleep(.03)
        metadata = json.loads(session_file.read_text())
        def admin(op, **fields):
            req = urllib.request.Request(metadata['adminUrl'],
                data=json.dumps({'op': op, 'model': MODEL, **fields}).encode(),
                headers={'Authorization': 'Bearer ' + metadata['token'], 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=8) as response: return json.load(response)
        admin('add', name='Fixture Primary', key='fixture-agents-primary')
        admin('add', name='Fixture Fallback', key='fixture-agents-fallback')
        admin('parallel', enabled=True)
        native = NativeSession(bundle, home, session_file, work, counters, 'native-agents')
        root = native.rpc('thread/start', {'cwd': str(work), 'approvalPolicy': 'never', 'sandbox': 'read-only', 'model': MODEL})['thread']['id']
        native.turn(root, 'Launch ten independent synthetic read-only native subagents using ' + MODEL + ' at Ultra.', effort='ultra')
        with condition:
            assert len(active) == max_active == 10, {'active': len(active), 'max': max_active, 'requests': observations}
        starts = {item['params']['item']['agentThreadId']: item['params']['item'] for item in native.events
            if item.get('method') in ('item/started', 'item/completed') and item.get('params', {}).get('item', {}).get('type') == 'subAgentActivity' and item['params']['item'].get('kind') == 'started'}
        assert len(starts) == 10, {'nativeStarted': len(starts)}
        (output / 'native-agent-observations.json').write_text(json.dumps({'starts': list(starts.values()), 'requests': observations}, indent=2), encoding='utf-8')
        assert all(i['model'] == MODEL for i in starts.values()), 'Native child model'
        assert all(i['model'] == MODEL and i['resolvedEffort'] == 'ultra' and i['slot'] in ('primary', 'fallback') for i in children.values()), children
        catalog = json.loads((Path(__file__).resolve().parents[1] / 'broker/codex-model-catalog-0.177.4.json').read_text(encoding='utf-8'))
        model_info = next(m for m in catalog['models'] if m['slug'] == MODEL)
        expected_wire = model_info['multi_agent_reasoning_effort']
        assert all(i['wireEffort'] == expected_wire for i in children.values()), 'Selected Ultra must follow the pinned native effort mapping'
        assert all(i['reasoningEffort'] == expected_wire for i in starts.values()), 'Native activity reports the resolved wire effort'
        assert {i['slot'] for i in children.values()} == {'primary', 'fallback'}, 'No parallel key distribution'
        listed = json.loads(json.loads((output / 'native-list-agents.json').read_text())[0]['output'])['agents']
        assert len([a for a in listed if a['agent_name'] != '/root' and a['agent_status'] == 'running']) == 10, 'Native list must report ten simultaneously running children'
        readings = []
        for child_id in starts:
            thread = native.rpc('thread/read', {'threadId': child_id, 'includeTurns': False})['thread']
            readings.append({key: thread.get(key) for key in ('id', 'parentThreadId', 'sessionId', 'model', 'reasoningEffort', 'status', 'source')})
        (output / 'native-child-threads.json').write_text(json.dumps(readings, indent=2), encoding='utf-8')
        assert all(t['parentThreadId'] == root for t in readings), 'Children not parent-spawned'
        assert all(t['model'] == MODEL and t['reasoningEffort'] == 'ultra' for t in readings), 'Actual child thread configuration'
        assert all(t['sessionId'] == root and t['status']['type'] == 'active' and t['source']['subAgent']['thread_spawn']['parent_thread_id'] == root for t in readings), 'Native child identity and live status'
        release.set()
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            states = [native.rpc('thread/read', {'threadId': cid, 'includeTurns': False})['thread']['status'] for cid in starts]
            if all(s.get('type') != 'active' for s in states): break
            time.sleep(.1)
        assert all(s.get('type') != 'active' for s in states), 'Children still active after fixture completion'
        completed = [native.rpc('thread/read', {'threadId': cid, 'includeTurns': True})['thread'] for cid in starts]
        finals = [{'id': t['id'], 'status': t['status'], 'turnStatuses': [turn['status'] for turn in t['turns']]} for t in completed]
        assert all(t['turnStatuses'] and t['turnStatuses'][-1] == 'completed' for t in finals), finals
        (output / 'native-child-terminal.json').write_text(json.dumps(finals, indent=2), encoding='utf-8')
        result = {'liveProvider': False, 'nativeRuntime': sha256(bundle / 'app/resources/codex.exe'), 'broker': sha256(args.broker), 'nativeChildren': 10, 'maxSimultaneousChildProviderRequests': max_active, 'nativeResolvedModel': MODEL, 'nativeResolvedReasoningEffort': 'ultra', 'keyCounts': {slot: sum(i['slot'] == slot for i in children.values()) for slot in ('primary', 'fallback')}, 'children': list(starts.values()), 'requests': observations, 'allChildrenTerminal': True, 'allChildrenCompleted': True}
        result['cli'] = sha256(bundle / 'company-cli.exe')
        result['fixture'] = sha256(Path(__file__))
        result['config'] = sha256(home / 'config.toml')
        result['catalog'] = sha256(Path(__file__).resolve().parents[1] / 'broker/codex-model-catalog-0.177.4.json')
        result['expectedWireEffort'] = expected_wire
        result['nativeSourcePin'] = '50c90d2e9294930c2a5ee77eb106498f1e2a096e'
    finally:
        release.set()
        try:
            if native is not None: native.close()
        finally:
            try:
                if broker is not None:
                    broker.terminate(); broker.wait(timeout=5)
            finally:
                server.shutdown(); server.server_close()
    result['cleanup'] = {'nativeExit': native.process.returncode, 'brokerExit': broker.returncode, 'serverClosed': True}
    assert result['cleanup']['nativeExit'] == 0 and result['cleanup']['brokerExit'] is not None
    (output / 'native-agent-result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in result.items() if key not in ('children', 'requests')}, indent=2))


if __name__ == '__main__': main()
