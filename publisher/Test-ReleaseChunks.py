"""Deterministic offline tests. This file contains a public test-only RSA key pair."""
import base64
import hashlib
import importlib.util
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('release_chunks', pathlib.Path(__file__).with_name('Upload-CompanyReleaseChunks.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
# Deliberately public fixture numbers; NEVER use this key to sign releases.
TEST_N = 18254274280805018025156172913723577823664071821143726302922638549516758052867966536971772014738692044670143614560560268695307888466082161185200099040025895515930975105722187327141479502141593437733583696378073967806580399905378088648093855120377864069149898642393726754243554867338542634514277439288637766029344716959402679412342594463230840509425115806854239048450159251270754565341162427353603349388260853566640111688011929259770743708514606400886000289295327531882754459311914085150854044077533389165581233851025013110104362182877551005212302200827145166976012935040386417738077090568133383574700966492725782143039
TEST_D = 2466835225413882877455416717432791659601154341577420571613506085322721023165923762678952329959156294820042524411486671951721841314064675840162422404870368549626053695222981705949746146615149034610792132794793965178128069819521507577579737062630675086263119723612006057630926708311088436189872867861815773911477437985248614096964218854529748030298196442668105424262448891327777149060731825373663383098104585917799123077901217605876759863465637157879075172563778305108872348316032857769880258174894467595074934886798553247781489280477823097809683157134379003654864707568118083538520526957652974377713031773825009801661


class FakeGitHub:
    def __init__(self):
        self.calls, self.inventory = [], []
        self.version = '1.2.0'
        self.published, self.timeout_after_commit = False, False
        self.next_id = 1
        self.lock = threading.Lock()

    def request(self, method, url, data=None, length=None, content_type=None):
        with self.lock:
            self.calls.append((method, url))
            if method == 'DELETE':
                asset_id = int(url.rsplit('/', 1)[1])
                self.inventory = [a for a in self.inventory if a['id'] != asset_id]
                return None
            if method == 'POST':
                if url.endswith('/dispatches'):
                    self.dispatch = json.loads(data)
                    return None
                payload = data if isinstance(data, bytes) else b''.join(data)
                if len(payload) != length:
                    raise AssertionError('length mismatch')
                name = module.urllib.parse.parse_qs(module.urllib.parse.urlsplit(url).query)['name'][0]
                asset = dict(id=self.next_id, name=name, size=length, state='uploaded', digest='sha256:' + hashlib.sha256(payload).hexdigest())
                self.next_id += 1
                self.inventory.append(asset)
                if self.timeout_after_commit:
                    raise RuntimeError('Fixture uncertain POST outcome')
                return asset
            if '/actions/workflows/' in url:
                return dict(state='active', path='.github/workflows/' + module.WORKFLOW)
            if url.endswith(module.REPOSITORY):
                return dict(default_branch='main')
            if '/assets?' in url:
                return [dict(a) for a in self.inventory]
            return dict(id=99, draft=not self.published, tag_name='v' + self.version, upload_url='https://uploads.github.com/repos/' + module.REPOSITORY + '/releases/99/assets{?name,label}')


class ChunkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='release-chunks-offline-')
        self.root = pathlib.Path(self.temp.name)
        self.zip = self.root / 'company.zip'
        self.manifest = self.root / 'company-update.json'
        self.public = self.root / 'public.xml'
        self.zip.write_bytes(b'ABCDEFGHIJ')
        self.public.write_text('<RSAKeyValue><Modulus>' + base64.b64encode(TEST_N.to_bytes(256, 'big')).decode() + '</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>')
        self.payload = dict(schema=1, version='1.2.0', repository=module.TRUST_REPOSITORY, tag='v1.2.0', asset='ChatGPT-Company-1.2.0-win-x64.zip', sha256=hashlib.sha256(self.zip.read_bytes()).hexdigest(), bytes=10, rootFolder='ChatGPT-Company', minUpdaterVersion=1)
        self.sign()
        self.chunk_patch = patch.object(module, 'CHUNK_BYTES', 4)
        self.chunk_patch.start()
        self.client = FakeGitHub()

    def tearDown(self):
        self.chunk_patch.stop()
        self.temp.cleanup()

    def sign(self):
        data = json.dumps(self.payload).encode()
        info = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(data).digest()
        encoded = b'\x00\x01' + b'\xff' * (256 - len(info) - 3) + b'\x00' + info
        signature = pow(int.from_bytes(encoded, 'big'), TEST_D, TEST_N).to_bytes(256, 'big')
        self.manifest.write_text(json.dumps(dict(schema=1, payload=base64.b64encode(data).decode(), signature=base64.b64encode(signature).decode())))

    def archive(self):
        return module.PreparedArchive(self.zip, self.manifest, self.public)

    def publisher(self):
        return module.ChunkPublisher(self.archive(), '99', self.client)

    def mutations(self):
        return [call for call in self.client.calls if call[0] != 'GET']

    def test_valid_signed_archive(self):
        archive = self.archive()
        self.assertEqual(len(archive.parts), 3)
        self.assertEqual([p['size'] for p in archive.parts], [4, 4, 2])

    def test_four_part_version_upload(self):
        self.payload.update(version='1.1.7.5', tag='v1.1.7.5', asset='ChatGPT-Company-1.1.7.5-win-x64.zip')
        self.sign()
        self.client.version = '1.1.7.5'
        self.publisher().run()
        names = {item['name'] for item in self.client.inventory}
        self.assertIn('ChatGPT-Company-1.1.7.5-win-x64.zip.part000', names)
        self.assertIn('ChatGPT-Company-1.1.7.5-win-x64.zip.part001', names)
        self.assertIn('company-update.json', names)

    def test_five_part_version_rejected(self):
        self.payload.update(version='1.1.7.5.1', tag='v1.1.7.5.1', asset='ChatGPT-Company-1.1.7.5.1-win-x64.zip')
        self.sign()
        with self.assertRaisesRegex(RuntimeError, 'Invalid signed version'):
            self.archive()

    def test_tampered_signature_rejected(self):
        envelope = json.loads(self.manifest.read_text())
        envelope['signature'] = base64.b64encode(b'X' * 256).decode()
        self.manifest.write_text(json.dumps(envelope))
        with self.assertRaises(RuntimeError):
            self.archive()

    def test_tampered_zip_rejected_against_signed_hash(self):
        self.zip.write_bytes(b'XXXXXXXXXX')
        with self.assertRaisesRegex(RuntimeError, 'signed SHA256'):
            self.archive()

    def test_signed_length_mismatch(self):
        self.payload['bytes'] = 11
        self.sign()
        with self.assertRaisesRegex(RuntimeError, 'signed length'):
            self.archive()

    def test_wrong_repository_rejected(self):
        self.payload['repository'] = 'other/repo'
        self.sign()
        with self.assertRaisesRegex(RuntimeError, 'repository'):
            self.archive()

    def test_duplicate_json_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            module.read_json(b'{"schema":1,"schema":1}')

    def test_upload_default_has_no_assembly_or_publish(self):
        self.publisher().run()
        self.assertEqual(len(self.client.inventory), 4)
        self.assertFalse(any('/actions/' in url for _, url in self.client.calls))
        self.assertFalse(any(method == 'PATCH' for method, _ in self.client.calls))

    def test_verified_retry_reuses_all_assets(self):
        publisher = self.publisher()
        publisher.run()
        self.client.calls.clear()
        publisher.run()
        self.assertEqual(self.mutations(), [])

    def test_mismatched_existing_part_preserved(self):
        publisher = self.publisher()
        first = publisher.archive.parts[0]
        self.client.inventory.append(dict(id=42, name=first['name'], size=4, state='uploaded', digest='sha256:' + '0' * 64))
        with self.assertRaisesRegex(RuntimeError, 'preserved'):
            publisher.run()
        self.assertEqual(self.mutations(), [])

    def test_mismatched_signed_metadata_preserved(self):
        self.client.inventory.append(dict(id=42, name='company-update.json', size=1, state='uploaded', digest='sha256:' + '0' * 64))
        with self.assertRaisesRegex(RuntimeError, 'preserved'):
            self.publisher().run()
        self.assertEqual(self.mutations(), [])

    def test_published_release_refused_before_mutation(self):
        self.client.published = True
        with self.assertRaisesRegex(RuntimeError, 'Published'):
            self.publisher().run()
        self.assertEqual(self.mutations(), [])

    def test_starter_only_deletion(self):
        self.client.inventory.append(dict(id=42, name='company-update.json', size=0, state='starter'))
        self.publisher().run()
        deletes = [(m, u) for m, u in self.mutations() if m == 'DELETE']
        self.assertEqual(len(deletes), 1)
        self.assertTrue(deletes[0][1].endswith('/assets/42'))

    def test_timeout_after_commit_reconciles_without_duplicate_post(self):
        self.client.timeout_after_commit = True
        self.publisher().run()
        self.assertEqual(len([c for c in self.mutations() if c[0] == 'POST']), 4)

    def test_assemble_is_explicit_and_uses_signed_inputs(self):
        self.publisher().run(assemble=True)
        self.assertEqual(self.client.dispatch['inputs']['sha256'], self.payload['sha256'])
        self.assertEqual(self.client.dispatch['inputs']['release_id'], '99')
        self.assertEqual(self.client.dispatch['inputs']['parts'], '3')
        self.assertFalse(any(method == 'PATCH' for method, _ in self.client.calls))

    def test_duplicate_asset_names_refused(self):
        self.client.inventory = [dict(id=1, name='duplicate'), dict(id=2, name='duplicate')]
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            self.publisher().run()
        self.assertEqual(self.mutations(), [])

    def test_changed_zip_during_stream_rejected(self):
        archive = self.archive()
        self.zip.write_bytes(b'XXXXXXXXXX')
        with self.assertRaisesRegex(RuntimeError, 'changed during upload'):
            list(archive.chunks(archive.parts[0]))

    def test_auth_endpoint_and_redirect_fail_closed(self):
        client = module.GitHub('TEST-ONLY-TOKEN')
        with self.assertRaisesRegex(RuntimeError, 'endpoint'):
            client.request('GET', 'https://evil.invalid/repos/' + module.REPOSITORY)
        redirect = urllib.error.HTTPError('https://api.github.com/fixture', 302, 'Found', {}, None)
        with patch.object(module.urllib.request, 'build_opener') as make_opener:
            make_opener.return_value.open.side_effect = redirect
            with self.assertRaisesRegex(RuntimeError, 'HTTP 302'):
                client.request('GET', 'https://api.github.com/repos/' + module.REPOSITORY)
        self.assertIsNone(module.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://evil.invalid'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
