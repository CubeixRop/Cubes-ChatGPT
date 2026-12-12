"""Offline tests for the self-contained workflow; no token or HTTP request is used."""
import ast
import hashlib
import json
import pathlib
import tempfile
import types
import unittest
import urllib.parse
from unittest.mock import patch

import yaml


WORKFLOW = pathlib.Path(__file__).with_name('assemble-company-release.yml')
document = yaml.safe_load(WORKFLOW.read_text(encoding='utf-8'))
run = document['jobs']['assemble']['steps'][0]['run']
source = run.split("python3 - <<'PY'\n", 1)[1].rsplit('\nPY', 1)[0]
ast.parse(source)
module = types.ModuleType('assembly_workflow')
exec(compile(source, str(WORKFLOW), 'exec'), module.__dict__)


class FakeTransport:
    def __init__(self, content):
        self.calls = []
        self.content = content
        self.redirect = 'https://release-assets.githubusercontent.com/download?secret=NOT-LOGGED'
        self.assets = []
        self.published = False
        self.post_timeout = False
        self.upload_digest = True
        self.force_upload_digest = None
        self.final_bytes = content
        self.pages = None

    def request(self, method, url, destination, authenticated=False, upload=None, limit=None, binary=False):
        self.calls.append((method, url, authenticated, binary))
        destination.write_bytes(b'')
        if method == 'DELETE':
            asset_id = int(url.rsplit('/', 1)[1])
            self.assets = [a for a in self.assets if a['id'] != asset_id]
            return 204, {}
        if method == 'POST':
            if upload.read_bytes() != self.content:
                raise AssertionError('upload content mismatch')
            asset = {'id': 99, 'name': 'ChatGPT-Company-1.1.0-win-x64.zip', 'state': 'uploaded', 'size': len(self.content)}
            if self.upload_digest:
                asset['digest'] = self.force_upload_digest or 'sha256:' + hashlib.sha256(self.content).hexdigest()
            self.assets.append(asset)
            destination.write_text(json.dumps(asset), encoding='utf-8')
            return (0 if self.post_timeout else 201), {}
        if binary:
            if authenticated:
                if self.redirect:
                    return 302, {'location': self.redirect}
                asset_id = int(url.rsplit('/', 1)[1])
                data = self.final_bytes if asset_id == 99 else self.content[(asset_id - 1) * 4:asset_id * 4]
            else:
                if authenticated:
                    raise AssertionError('CDN received credentials')
                # Use per-download destination names to preserve part order.
                if destination.name.startswith('part'):
                    index = int(destination.name[4:])
                    data = self.content[index * 4:(index + 1) * 4]
                else:
                    data = self.final_bytes
            destination.write_bytes(data)
            return 200, {}
        if '/assets?' in url:
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)['page'][0])
            value = self.pages.get(page, []) if self.pages is not None else self.assets
        else:
            value = {'id': 472773421, 'draft': not self.published, 'tag_name': 'v1.1.0',
                     'upload_url': 'https://uploads.github.com/repos/CubeixRop/Cubes-ChatGPT/releases/472773421/assets{?name,label}'}
        destination.write_text(json.dumps(value), encoding='utf-8')
        return 200, {}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='assembly-offline-')
        self.root = pathlib.Path(self.temp.name)
        self.content = b'0123456789'
        self.env = {'GITHUB_REPOSITORY': module.REPOSITORY, 'INPUT_RELEASE_ID': '472773421',
                    'INPUT_VERSION': '1.1.0', 'INPUT_SHA256': hashlib.sha256(self.content).hexdigest(),
                    'INPUT_BYTES': str(len(self.content)), 'INPUT_PARTS': '3'}
        self.chunk_patch = patch.object(module, 'CHUNK_BYTES', 4)
        self.chunk_patch.start()
        self.transport = FakeTransport(self.content)
        self.assembler = module.Assembler(self.env, self.root, self.transport)
        self.parts = [dict(id=i + 1, name=self.assembler.name + '.part' + format(i, '03d'),
                           size=len(self.content[i * 4:(i + 1) * 4]), state='uploaded',
                           digest='sha256:' + hashlib.sha256(self.content[i * 4:(i + 1) * 4]).hexdigest()) for i in range(3)]
        self.transport.assets = self.parts[:]

    def tearDown(self):
        self.chunk_patch.stop()
        self.temp.cleanup()

    def mutations(self):
        return [c for c in self.transport.calls if c[0] != 'GET']

    def test_yaml_contract(self):
        active = pathlib.Path(__file__).resolve().parents[2] / '.github/workflows/assemble-company-release.yml'
        self.assertEqual(WORKFLOW.read_text(encoding='utf-8'), active.read_text(encoding='utf-8'))
        self.assertEqual(document['permissions'], {'contents': 'write'})
        self.assertEqual(document['jobs']['assemble']['timeout-minutes'], 30)
        self.assertFalse(document['concurrency']['cancel-in-progress'])
        self.assertFalse(any('uses' in step for step in document['jobs']['assemble']['steps']))
        self.assertEqual(len((document.get('on') or document[True])['workflow_dispatch']['inputs']), 5)

    def test_three_and_four_part_versions_keep_exact_release_identity(self):
        for version in ('1.1.7', '1.1.7.0', '1.1.7.5', '1.1.7.999999999'):
            with self.subTest(version=version):
                result = module.inputs(dict(self.env, INPUT_VERSION=version))
                self.assertEqual(result[1], version)
        for version in ('1.1', '1.1.7.05', '1.1.7.5.0', '1.1.7.5\n', '1.1.7.-1', '1.1.7.1000000000', 'v1.1.7.5', '1.1.7.5-rc1'):
            with self.subTest(version=version), self.assertRaises(RuntimeError):
                module.inputs(dict(self.env, INPUT_VERSION=version))
        self.assertEqual(self.transport.calls, [])

    def test_curl_transport_argv_has_no_token_or_redirect_forwarding(self):
        transport = module.Transport(self.root, 'OFFLINE-SECRET-FIXTURE')
        commands = []

        def run_curl(command, **kwargs):
            commands.append((command, kwargs))
            pathlib.Path(command[command.index('--output') + 1]).write_bytes(b'fake')
            pathlib.Path(command[command.index('--dump-header') + 1]).write_bytes(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\n')
            return types.SimpleNamespace(stdout='200', stderr='', returncode=0)

        with patch.object(module.subprocess, 'run', side_effect=run_curl):
            status, _ = transport.request('GET', self.assembler.base + '/releases/assets/1', self.root / 'api-download', authenticated=True, limit=4, binary=True)
            self.assertEqual(status, 200)
            transport.request('GET', 'https://release-assets.githubusercontent.com/asset', self.root / 'cdn-download', authenticated=False, limit=4, binary=True)
        first, options = commands[0]
        second, _ = commands[1]
        self.assertEqual(first[:2], ['curl', '--disable'])
        self.assertNotIn('OFFLINE-SECRET-FIXTURE', ' '.join(first + second))
        self.assertNotIn('--location', first)
        self.assertNotIn('--location-trusted', first)
        self.assertIn('@' + str(transport.auth_headers), first)
        self.assertNotIn('@' + str(transport.auth_headers), second)
        self.assertNotIn('GH_TOKEN', options['env'])
        self.assertEqual(transport.auth_headers.read_text(), 'Authorization: Bearer OFFLINE-SECRET-FIXTURE\n')

    def test_curl_transport_download_timeout_fails_without_logging_url(self):
        transport = module.Transport(self.root, 'OFFLINE-SECRET-FIXTURE')
        with patch.object(module.subprocess, 'run', side_effect=module.subprocess.TimeoutExpired(['curl'], 920)):
            self.assertEqual(transport.request('GET', 'https://release-assets.githubusercontent.com/asset?secret=fixture', self.root / 'timeout'), (0, {}))

    def test_inputs_fail_before_requests(self):
        for key, value in [('GITHUB_REPOSITORY', 'attacker/repo'), ('INPUT_RELEASE_ID', '1;echo x'),
                           ('INPUT_VERSION', '01.1.0'), ('INPUT_SHA256', 'bad'), ('INPUT_BYTES', '0'),
                           ('INPUT_BYTES', '2147483649'), ('INPUT_PARTS', '2')]:
            with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                module.Assembler(dict(self.env, **{key: value}), self.root, self.transport)
        self.assertEqual(self.transport.calls, [])

    def test_upload_and_redirect_auth_boundary(self):
        self.assembler.run()
        self.assertEqual(len([c for c in self.mutations() if c[0] == 'POST']), 1)
        self.assertFalse(any(c[2] for c in self.transport.calls if 'githubusercontent.com' in c[1]))
        self.assertTrue(all(c[2] for c in self.transport.calls if 'api.github.com' in c[1]))
        self.assertEqual(len(self.transport.assets), 4)

    def test_untrusted_redirect_rejected_without_mutations(self):
        for target in ['https://evil.invalid/asset', 'http://release-assets.githubusercontent.com/asset',
                       'https://user:password@release-assets.githubusercontent.com/asset']:
            with self.subTest(target=target):
                self.transport.redirect = target
                with self.assertRaises(RuntimeError):
                    self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_safe_upload_scope(self):
        for url in ['https://uploads.github.com/other/path', 'https://uploads.github.com.evil.invalid/x',
                    'https://user@uploads.github.com/x', 'http://uploads.github.com/x']:
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                module.safe_url(url, 'uploads.github.com', '/repos/expected/assets')

    def test_missing_duplicate_unexpected_and_bad_parts(self):
        variants = [self.parts[:2], self.parts + [dict(self.parts[0], id=44)],
                    self.parts + [dict(self.parts[0], id=44, name=self.assembler.name + '.part999')],
                    [dict(self.parts[0], state='starter')] + self.parts[1:],
                    [dict(self.parts[0], size=3)] + self.parts[1:],
                    [dict(self.parts[0], size=5)] + self.parts[1:]]
        for items in variants:
            with self.subTest(items=items), self.assertRaises(RuntimeError):
                self.assembler.part_assets(items)
        self.assertEqual(self.mutations(), [])

    def test_inventory_order_does_not_change_part_order(self):
        self.assertEqual(self.assembler.part_assets(list(reversed(self.parts))), self.parts)

    def test_full_page_pagination(self):
        full = [dict(id=i + 100, name='unrelated-' + str(i)) for i in range(100)]
        self.transport.pages = {1: full, 2: self.parts}
        self.assertEqual(len(self.assembler.assets()), 103)

    def test_truncated_download_rejected(self):
        self.transport.content = b'01234'
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_assembled_hash_mismatch_preserves_final(self):
        self.assembler.digest = '0' * 64
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def final_asset(self, **changes):
        return dict(dict(id=99, name=self.assembler.name, size=10, state='uploaded',
                         digest='sha256:' + self.env['INPUT_SHA256']), **changes)

    def test_existing_correct_final_is_idempotent(self):
        self.transport.assets.append(self.final_asset())
        self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_existing_incorrect_final_never_deleted(self):
        self.transport.assets.append(self.final_asset(digest='sha256:' + '0' * 64))
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_starter_is_only_deletion_target(self):
        self.transport.assets.append(self.final_asset(state='starter', size=0))
        self.assembler.run()
        deletes = [c for c in self.mutations() if c[0] == 'DELETE']
        self.assertEqual(len(deletes), 1)
        self.assertTrue(deletes[0][1].endswith('/assets/99'))

    def test_post_timeout_reconciles_success_without_second_post(self):
        self.transport.post_timeout = True
        self.assembler.run()
        self.assertEqual(len([c for c in self.mutations() if c[0] == 'POST']), 1)

    def test_absent_digest_requires_remote_redownload(self):
        self.transport.upload_digest = False
        self.assembler.run()
        self.assertTrue(any(c[1].endswith('/assets/99') and c[3] for c in self.transport.calls))

    def test_redownload_mismatch_rejected(self):
        self.transport.assets.append(self.final_asset(digest=None))
        self.transport.final_bytes = b'XXXXXXXXXX'
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_malformed_remote_digest_rejected(self):
        self.transport.assets.append(self.final_asset(digest='sha1:bad'))
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])

    def test_published_release_fails_before_any_mutation(self):
        self.transport.published = True
        with self.assertRaises(RuntimeError):
            self.assembler.run()
        self.assertEqual(self.mutations(), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
