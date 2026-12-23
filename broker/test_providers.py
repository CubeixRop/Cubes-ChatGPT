"""Actual compiled broker, three loopback providers, synthetic keys only."""
import concurrent.futures
import http.server
import json
import threading
import time
import unittest

import test_broker as base

Fixture = base.Fixture


class ProviderTests(unittest.TestCase):
    setUpClass = classmethod(base.BrokerTests.setUpClass.__func__)
    start = base.BrokerTests.start
    stop = base.BrokerTests.stop
    call = base.BrokerTests.call
    admin = base.BrokerTests.admin
    request = base.BrokerTests.request
    wait_for_retry = base.BrokerTests.wait_for_retry
    fixture_dpapi = base.BrokerTests.fixture_dpapi
    write_legacy_fixture = base.BrokerTests.write_legacy_fixture
    wait_for_idle = base.BrokerTests.wait_for_idle

    def setUp(self):
        base.BrokerTests.setUp(self)
        self.stop()
        self.others = []
        for _ in range(2):
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
            server.daemon_threads = True
            server.calls, server.request_bodies, server.request_headers = [], [], []
            server.behaviours, server.lock = {}, threading.Lock()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.others.append(server)
        self.providers = [self.server, *self.others]
        for server, secret in zip(self.providers, ('fixture-xingchi', 'fixture-jarvis', 'fixture-omni')):
            server.deny_unknown = True
            server.behaviours[secret] = None
        self.registry = self.root / 'providers.json'
        self.registry.write_text(json.dumps([
            {'id': name, 'endpoint': f'http://127.0.0.1:{server.server_port}/v1'}
            for name, server in zip(('xingchi', 'jarvisai', 'omniai'), self.providers)
        ]))
        self.restart()

    def tearDown(self):
        self.stop()
        for server in self.others:
            server.shutdown()
            server.server_close()
        base.BrokerTests.tearDown(self)

    def restart(self, detection_ms=1500):
        self.stop()
        self.start('--test-provider-registry', str(self.registry), '--test-detection-ms', str(detection_ms))

    def add_provider(self, name, secret):
        state = self.admin('add', name=name, key=secret, detectConsent=True)
        return next(key['id'] for key in state['keys'] if key['name'] == name)

    def clear_calls(self):
        for server in self.providers:
            server.calls.clear()
            server.request_headers.clear()

    def saved_bytes(self):
        return (self.profile / 'api-keys.dpapi').read_bytes()

    def migrate(self):
        self.stop()
        (self.profile / 'api-keys.dpapi').unlink()
        self.write_legacy_fixture('fixture-xingchi')
        self.restart()
        return self.admin('state')['keys'][0]['id']

    def test_new_model_pool_prefers_detected_catalog_over_migrated_key(self):
        migrated = self.migrate()
        existing = self.admin('state')['pool']
        for catalog in (None, ['xingchi-only']):
            with self.subTest(migrated_catalog=catalog):
                self.stop()
                library = json.loads(self.fixture_dpapi(self.saved_bytes()))
                library['keys'][0]['catalogModels'] = catalog
                (self.profile / 'api-keys.dpapi').write_bytes(self.fixture_dpapi(json.dumps(library).encode(), protect=True))
                self.restart()
                model = 'jarvis-only-' + str(catalog is None)
                secret = 'fixture-jarvis-' + str(catalog is None)
                self.providers[1].behaviours[secret] = lambda h, p, model=model: h.reply(200, {'data': [{'id': model}]})
                detected = self.add_provider('Jarvis ' + model, secret)
                pool = self.admin('state', model=model)['pool']
                self.assertEqual(pool['primaryId'], detected)
                self.assertEqual([a['id'] for a in pool['assignments']], [detected])
                self.assertEqual(self.admin('state')['pool'], existing)
                self.providers[1].behaviours[secret] = None
                self.clear_calls()
                self.assertEqual(self.call('/v1/responses', {'model': model, 'input': 'fixture'})[0], 200)
                self.assertFalse(self.server.calls or self.providers[2].calls)
                self.assertEqual(self.providers[1].calls[-1][0], secret)
        self.assertEqual(self.admin('state')['pool']['primaryId'], migrated)

    def test_changed_legacy_credential_clears_catalog_but_unchanged_keeps_it(self):
        migrated = self.migrate()
        state = self.admin('discover', id=migrated)
        before = self.admin('state')
        self.assertEqual(before['keys'][0]['catalogModels'], ['fixture-model', 'fixture-model-2'])
        self.restart()
        self.assertEqual(self.admin('state')['keys'][0]['catalogModels'], before['keys'][0]['catalogModels'])
        self.stop()
        self.write_legacy_fixture('fixture-xingchi-new')
        self.server.behaviours['fixture-xingchi-new'] = None
        self.restart()
        after = self.admin('state')
        self.assertEqual(after['pool'], before['pool'])
        self.assertNotEqual(after['keys'][0]['revision'], before['keys'][0]['revision'])
        self.assertIsNone(after['keys'][0]['catalogModels'])
        self.assertEqual(after['availableModels'], [])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.server.calls[-1][0], 'fixture-xingchi-new')

    def test_parallel_spreading_stays_on_selected_provider_until_capacity_rejection(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Other provider', 'fixture-jarvis')
        self.admin('parallel', enabled=True)
        entered = threading.Condition()
        calls = []
        release = threading.Event()
        def held(h, p):
            with entered:
                calls.append(h.headers['Authorization'])
                entered.notify_all()
            release.wait(6)
            h.reply(200, {'output': []})
        self.server.behaviours['fixture-xingchi'] = held
        self.clear_calls()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            futures = []
            try:
                for index in range(2):
                    futures.append(executor.submit(self.request, input='parallel ' + str(index)))
                    with entered:
                        self.assertTrue(entered.wait_for(lambda: len(calls) == index + 1, timeout=3))
                self.assertFalse(self.providers[1].calls or self.providers[2].calls)
                self.assertTrue(all(not future.done() for future in futures))
            finally:
                release.set()
            self.assertTrue(all(future.result(timeout=4)[0] == 200 for future in futures))
        self.wait_for_idle()
        self.server.behaviours['fixture-xingchi'] = 'fixture_concurrency_full'
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.providers[1].calls[-1][0], 'fixture-jarvis')

    def test_consent_is_required_before_any_probe_and_catalog_is_not_a_model_allowlist(self):
        before = self.saved_bytes()
        status, error = self.call('/admin', {'op': 'add', 'name': 'Missing consent', 'key': 'fixture-xingchi', 'detectConsent': False})
        self.assertEqual((status, error['error']['code']), (400, 'provider_consent_required'))
        self.assertEqual(self.saved_bytes(), before)
        self.assertTrue(all(not server.calls for server in self.providers))
        self.server.behaviours['fixture-xingchi'] = lambda h, p: h.reply(200, {'data': [{'id': 'catalog-only-model'}]})
        self.add_provider('Catalog key', 'fixture-xingchi')
        state = self.admin('state')
        self.assertEqual(state['keys'][0]['catalogModels'], ['catalog-only-model'])
        self.assertEqual(state['pool']['assignments'], [])
        self.assertEqual([p['name'] for p in state['providers']], ['Xingchi', 'JarvisAI', 'OmniAI'])
        self.assertNotIn('fixture-xingchi', json.dumps(state))
        self.assertEqual([row['slug'] for row in self.call('/v1/model-catalog')[1]['models']], ['catalog-only-model'])
        self.assertEqual([row['id'] for row in self.call('/v1/models')[1]['data']], ['catalog-only-model'])
        chosen = self.admin('state', model='catalog-only-model')
        self.assertEqual(chosen['pool']['primaryId'], chosen['keys'][0]['id'])
        self.assertEqual(self.call('/v1/responses', {'model': 'catalog-only-model', 'input': 'fixture'})[0], 200)

    def test_detection_is_unique_private_endpoint_bound_and_persistent(self):
        key = self.add_provider('Jarvis key', 'fixture-jarvis')
        for server in self.providers:
            self.assertEqual(len(server.calls), 1)
            self.assertEqual(server.calls[0][:2], ('fixture-jarvis', '/v1/models'))
            self.assertNotIn(self.session['token'], json.dumps(server.request_headers))
        state = self.admin('state')
        self.assertEqual(state['keys'][0]['provider'], 'JarvisAI')
        self.assertTrue(state['keys'][0]['endpoint'].endswith(f':{self.others[0].server_port}/v1'))
        self.restart()
        self.clear_calls()
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.providers[1].calls[-1][0], 'fixture-jarvis')
        self.assertFalse(self.providers[0].calls or self.providers[2].calls)
        self.assertEqual(self.admin('state')['pool']['primaryId'], key)

    def test_ambiguous_rejected_and_malformed_detection_preserve_saved_state(self):
        self.add_provider('Saved', 'fixture-xingchi')
        before = self.saved_bytes()
        for index, code in ((1, 'provider_ambiguous'), (2, 'provider_detection_incomplete')):
            if index == 1:
                self.providers[1].behaviours['fixture-xingchi'] = None
            else:
                del self.providers[1].behaviours['fixture-xingchi']
                self.providers[2].behaviours['fixture-xingchi'] = lambda h, p: h.reply(200, {'private': 'not-a-model-list'})
            status, error = self.call('/admin', {'op': 'replace', 'id': self.admin('state')['keys'][0]['id'], 'key': 'fixture-xingchi', 'confirm': True, 'detectConsent': True})
            self.assertEqual(error['error']['code'], code)
            self.assertNotIn('fixture-private-diagnostic', json.dumps(error))
            self.assertNotIn('fixture-xingchi', json.dumps(error))
            self.assertEqual(self.saved_bytes(), before)
        self.providers[2].behaviours.pop('fixture-xingchi')
        status, error = self.call('/admin', {'op': 'add', 'name': 'Rejected', 'key': 'fixture-unknown', 'detectConsent': True})
        self.assertEqual((status, error['error']['code']), (400, 'provider_not_identified'))
        self.assertEqual(self.saved_bytes(), before)

    def test_timeout_does_not_save_a_partial_unique_match(self):
        def slow(handler, payload):
            time.sleep(.7)
            try:
                handler.reply(401, {'error': {'code': 'invalid_api_key'}})
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        self.restart(detection_ms=200)
        self.providers[2].behaviours['fixture-xingchi'] = slow
        before = self.saved_bytes()
        status, error = self.call('/admin', {'op': 'add', 'name': 'Slow', 'key': 'fixture-xingchi', 'detectConsent': True})
        self.assertEqual((status, error['error']['code']), (502, 'provider_detection_incomplete'))
        self.assertEqual(self.saved_bytes(), before)

    def test_replacement_must_keep_provider_and_refreshes_catalog(self):
        key = self.add_provider('Owner', 'fixture-xingchi')
        before = self.saved_bytes()
        status, error = self.call('/admin', {'op': 'replace', 'id': key, 'key': 'fixture-jarvis', 'confirm': True, 'detectConsent': True})
        self.assertEqual((status, error['error']['code']), (409, 'replacement_provider_mismatch'))
        self.assertEqual(self.saved_bytes(), before)
        revision = self.admin('state')['keys'][0]['revision']
        self.server.behaviours['fixture-xingchi-new'] = lambda h, p: h.reply(200, {'data': [{'id': 'new-catalog-model'}]})
        state = self.admin('replace', id=key, key='fixture-xingchi-new', confirm=True, detectConsent=True)
        self.assertNotEqual(state['keys'][0]['revision'], revision)
        self.assertEqual(state['availableModels'], ['new-catalog-model'])

    def test_secret_reflection_and_oversized_catalog_are_rejected_before_save(self):
        before = self.saved_bytes()
        for models in ([{'id': 'fixture-xingchi'}], [{'id': 'model-' + str(i) + '-' + 'x' * 200} for i in range(1500)]):
            self.server.behaviours['fixture-xingchi'] = lambda h, p, models=models: h.reply(200, {'data': models})
            status, error = self.call('/admin', {'op': 'add', 'name': 'Unsafe catalog', 'key': 'fixture-xingchi', 'detectConsent': True})
            self.assertEqual((status, error['error']['code']), (502, 'provider_detection_incomplete'))
            self.assertNotIn('fixture-xingchi', json.dumps(error))
            self.assertEqual(self.saved_bytes(), before)

    def test_cross_provider_capacity_fallback_preserves_payload_and_header_isolation(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Fallback', 'fixture-jarvis')
        self.server.behaviours['fixture-xingchi'] = 'fixture_shared_capacity'
        self.clear_calls()
        payload = {'model': 'fixture-model', 'input': 'portable fixture', 'tools': [{'type': 'function', 'name': 'fixture', 'parameters': {'type': 'object'}}]}
        status, result = self.call('/v1/responses', payload, headers={'OpenAI-Organization': 'private-xingchi-org', 'OpenAI-Project': 'private-xingchi-project', 'x-openai-actor-authorization': 'private-xingchi-actor'})
        self.assertEqual(status, 200, result)
        self.assertEqual(self.server.calls[-1][2], self.providers[1].calls[-1][2])
        self.assertEqual(self.providers[1].calls[-1][2], payload)
        headers = self.providers[1].request_headers[-1]
        self.assertEqual(headers['authorization'], 'Bearer fixture-jarvis')
        self.assertEqual(headers['x-openai-actor-authorization'], 'local-image-extension')
        self.assertNotIn('openai-organization', headers)
        self.assertNotIn('openai-project', headers)
        self.assertNotIn(self.session['token'], json.dumps(headers))
        self.assertEqual(self.request()[0], 200, 'One provider cooldown must not cool down a second provider')

    def test_remote_owner_survives_fallback_restart_and_never_moves_again(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Fallback', 'fixture-jarvis')
        self.server.behaviours['fixture-xingchi'] = 'fixture_concurrency_full'
        status, result = self.request()
        self.assertEqual(status, 200, result)
        response_id = result['id']
        self.restart()
        self.clear_calls()
        self.providers[1].behaviours['fixture-jarvis'] = 'fixture_concurrency_full'
        status, result = self.request(previous_response_id=response_id)
        self.assertEqual((status, result['error']['code']), (409, 'context_credential_required'))
        self.assertFalse(self.server.calls or self.providers[2].calls)
        self.assertEqual(len(self.providers[1].calls), 1)

    def test_ambiguous_execution_failure_never_uses_other_provider(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Fallback', 'fixture-jarvis')
        self.clear_calls()
        self.server.behaviours['fixture-xingchi'] = lambda h, p: h.reply(503, {'error': {'message': 'private-upstream-diagnostic'}})
        status, error = self.request()
        self.assertEqual(status, 503)
        self.assertFalse(self.providers[1].calls or self.providers[2].calls)
        self.assertNotIn('private-upstream-diagnostic', json.dumps(error))

    def test_compaction_does_not_cross_provider_after_rejection(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Fallback', 'fixture-jarvis')
        self.clear_calls()
        self.server.behaviours['fixture-xingchi'] = 'fixture_concurrency_full'
        with concurrent.futures.ThreadPoolExecutor() as executor:
            pending = executor.submit(self.call, '/v1/responses/compact', {'model': 'fixture-model', 'input': 'fixture'})
            state = self.wait_for_retry()
            self.admin('cancel', requestId=state['requestId'])
            self.assertEqual(pending.result(timeout=4)[0], 499)
        self.assertFalse(self.providers[1].calls or self.providers[2].calls)

    def test_existing_endpoint_cooldown_does_not_move_compaction_or_hosted_context(self):
        self.add_provider('Primary', 'fixture-xingchi')
        self.add_provider('Fallback', 'fixture-jarvis')
        self.server.behaviours['fixture-xingchi'] = lambda h, p: h.reply(429, {'error': {'code': 'fixture_shared_capacity'}}, {'Retry-After': '30'})
        self.assertEqual(self.request()[0], 200)
        for path, fields in (('/v1/responses/compact', {}), ('/v1/responses', {'conversation': 'provider-conversation'}), ('/v1/responses', {'prompt': {'id': 'provider-prompt'}}), ('/v1/responses', {'tools': [{'type': 'unrecognized-provider-tool'}]})):
            self.clear_calls()
            with concurrent.futures.ThreadPoolExecutor() as executor:
                pending = executor.submit(self.call, path, {'model': 'fixture-model', 'input': 'fixture', **fields})
                state = self.wait_for_retry()
                self.admin('cancel', requestId=state['requestId'])
                self.assertEqual(pending.result(timeout=4)[0], 499)
            self.assertTrue(all(not server.calls for server in self.providers))


if __name__ == '__main__':
    unittest.main()
