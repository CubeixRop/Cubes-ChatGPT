"""Upload a prepared signed ZIP as resumable draft assets. Never publishes a release."""
import argparse
import base64
import concurrent.futures
import getpass
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


REPOSITORY = 'CubeixRop/Cubes-ChatGPT'
TRUST_REPOSITORY = 'CubeixRop/chatgpt-company-releases'
CHUNK_BYTES = 100 * 1024 * 1024
MAX_BYTES = 2 * 1024 * 1024 * 1024
WORKFLOW = 'assemble-company-release.yml'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'Duplicate JSON field.')
        value[key] = item
    return value


def read_json(data):
    return json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object)


def bounded_read(path, maximum):
    with Path(path).open('rb') as source:
        data = source.read(maximum + 1)
    require(len(data) <= maximum, 'Metadata exceeds size limit.')
    return data


def exact_fields(value, names):
    require(isinstance(value, dict) and set(value) == set(names), 'Unexpected signed metadata fields.')


def verify_signature(payload, signature, public_xml):
    require(len(public_xml) <= 16384 and b'<!' not in public_xml, 'Invalid trusted public key.')
    root = ET.fromstring(public_xml)
    require(root.tag == 'RSAKeyValue' and [child.tag for child in root] == ['Modulus', 'Exponent'] and not root.attrib, 'Use a public-only RSA XML key.')
    for child in root:
        require(not list(child) and not child.attrib, 'Invalid public key element.')
    modulus = int.from_bytes(base64.b64decode(root[0].text, validate=True), 'big')
    exponent = int.from_bytes(base64.b64decode(root[1].text, validate=True), 'big')
    require(2048 <= modulus.bit_length() <= 8192 and modulus % 2 == 1 and 3 <= exponent <= 0xffffffff and exponent % 2 == 1, 'Unsupported RSA public key.')
    size = (modulus.bit_length() + 7) // 8
    require(len(signature) == size and int.from_bytes(signature, 'big') < modulus, 'Invalid RSA signature size.')
    # EMSA-PKCS1-v1_5 SHA256 DigestInfo, verified against the entire encoded message.
    digest_info = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(payload).digest()
    expected = b'\x00\x01' + b'\xff' * (size - len(digest_info) - 3) + b'\x00' + digest_info
    decoded = pow(int.from_bytes(signature, 'big'), exponent, modulus).to_bytes(size, 'big')
    require(hmac.compare_digest(decoded, expected), 'Prepared metadata signature does not match the trusted public key.')


class PreparedArchive:
    def __init__(self, zip_path, manifest_path, public_key_path):
        self.path = Path(zip_path)
        self.manifest = bounded_read(manifest_path, 1024 * 1024)
        envelope = read_json(self.manifest)
        exact_fields(envelope, ['schema', 'payload', 'signature'])
        require(type(envelope['schema']) is int and envelope['schema'] == 1, 'Unsupported envelope schema.')
        require(isinstance(envelope['payload'], str) and isinstance(envelope['signature'], str), 'Invalid signed envelope encoding.')
        payload_bytes = base64.b64decode(envelope['payload'], validate=True)
        signature = base64.b64decode(envelope['signature'], validate=True)
        verify_signature(payload_bytes, signature, bounded_read(public_key_path, 16384))
        payload = read_json(payload_bytes)
        exact_fields(payload, ['schema', 'version', 'repository', 'tag', 'asset', 'sha256', 'bytes', 'rootFolder', 'minUpdaterVersion'])
        require(type(payload['schema']) is int and payload['schema'] == 1, 'Unsupported payload schema.')
        require(payload['repository'] == TRUST_REPOSITORY, 'Signed repository does not match this publisher.')
        self.version = payload['version']
        require(isinstance(self.version, str) and re.fullmatch(r'(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})', self.version), 'Invalid signed version.')
        self.name = 'ChatGPT-Company-' + self.version + '-win-x64.zip'
        require(payload['tag'] == 'v' + self.version and payload['asset'] == self.name and payload['rootFolder'] == 'ChatGPT-Company', 'Signed archive naming mismatch.')
        require(type(payload['minUpdaterVersion']) is int and payload['minUpdaterVersion'] == 1, 'Unsupported updater version.')
        self.size, self.sha256 = payload['bytes'], payload['sha256']
        require(type(self.size) is int and 0 < self.size <= MAX_BYTES, 'Invalid signed ZIP byte length.')
        require(isinstance(self.sha256, str) and re.fullmatch(r'[a-fA-F0-9]{64}', self.sha256), 'Invalid signed ZIP SHA256.')
        self.sha256 = self.sha256.lower()
        require(self.path.suffix.lower() == '.zip' and self.path.stat().st_size == self.size, 'Local ZIP does not match the signed length.')
        self.parts = []
        full_hash = hashlib.sha256()
        with self.path.open('rb') as source:
            for index in range(math.ceil(self.size / CHUNK_BYTES)):
                length = min(CHUNK_BYTES, self.size - index * CHUNK_BYTES)
                part_hash, remaining = hashlib.sha256(), length
                while remaining:
                    block = source.read(min(1024 * 1024, remaining))
                    require(block, 'Unexpected ZIP EOF.')
                    full_hash.update(block)
                    part_hash.update(block)
                    remaining -= len(block)
                self.parts.append(dict(name=self.name + '.part' + format(index, '03d'), offset=index * CHUNK_BYTES, size=length, sha256=part_hash.hexdigest()))
            require(not source.read(1), 'ZIP grew while hashing.')
        require(full_hash.hexdigest() == self.sha256, 'Local ZIP does not match the signed SHA256. Rebuild or select the correct PrepareOnly output.')

    def chunks(self, part):
        digest = hashlib.sha256()
        with self.path.open('rb') as source:
            source.seek(part['offset'])
            remaining = part['size']
            while remaining:
                block = source.read(min(1024 * 1024, remaining))
                require(block, 'ZIP changed during upload.')
                remaining -= len(block)
                digest.update(block)
                yield block
        require(digest.hexdigest() == part['sha256'], 'ZIP changed during upload; do not assemble.')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


class GitHub:
    def __init__(self, token):
        require(token and '\n' not in token and '\r' not in token, 'Missing or malformed GitHub token.')
        self.token = token

    def request(self, method, url, data=None, length=None, content_type='application/json'):
        parsed = urllib.parse.urlsplit(url)
        require(parsed.scheme == 'https' and parsed.hostname in {'api.github.com', 'uploads.github.com'} and parsed.port in (None, 443) and not parsed.username and not parsed.password and not parsed.fragment, 'Unexpected GitHub endpoint.')
        require(parsed.path.startswith('/repos/' + REPOSITORY + '/') or parsed.path == '/repos/' + REPOSITORY, 'Unexpected repository endpoint.')
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'ChatGPT-Company-Chunk-Publisher/1', 'X-GitHub-Api-Version': '2022-11-28'}
        if data is not None:
            headers.update({'Content-Type': content_type, 'Content-Length': str(length)})
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(request, timeout=900) as response:
                content = response.read(4 * 1024 * 1024 + 1)
                require(len(content) <= 4 * 1024 * 1024, 'GitHub response exceeds limit.')
                return read_json(content) if content else None
        except urllib.error.HTTPError as error:
            raise RuntimeError('GitHub request failed: HTTP ' + str(error.code) + '. Retry the same command to reconcile uploaded assets.') from None
        except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError):
            raise RuntimeError('GitHub request interrupted. Retry the same command to reconcile uploaded assets.') from None


class ChunkPublisher:
    def __init__(self, archive, release_id, client):
        require(re.fullmatch(r'[1-9][0-9]{0,17}', release_id), 'Invalid existing release ID.')
        self.archive, self.release_id, self.client = archive, release_id, client
        self.base = 'https://api.github.com/repos/' + REPOSITORY
        self.release_url = self.base + '/releases/' + release_id

    def draft(self):
        release = self.client.request('GET', self.release_url)
        require(isinstance(release, dict) and type(release.get('id')) is int and release['id'] == int(self.release_id), 'Release ID mismatch.')
        require(release.get('draft') is True and release.get('tag_name') == 'v' + self.archive.version, 'The existing release must be the exact matching draft. Published releases cannot be modified.')
        expected = 'https://uploads.github.com/repos/' + REPOSITORY + '/releases/' + self.release_id + '/assets{?name,label}'
        require(release.get('upload_url') == expected, 'Unexpected release upload endpoint.')
        return expected[:-len('{?name,label}')]

    def assets(self):
        inventory, ids = {}, set()
        for page in range(1, 101):
            items = self.client.request('GET', self.release_url + '/assets?per_page=100&page=' + str(page))
            require(isinstance(items, list) and len(items) <= 100, 'Invalid release asset inventory.')
            for item in items:
                require(isinstance(item, dict) and type(item.get('id')) is int and item['id'] > 0 and isinstance(item.get('name'), str), 'Invalid asset metadata.')
                require(item['id'] not in ids and item['name'] not in inventory, 'Duplicate release asset ID or name; resolve it manually before retrying.')
                ids.add(item['id'])
                inventory[item['name']] = item
            if len(items) < 100:
                return inventory
        raise RuntimeError('Release asset pagination limit exceeded.')

    def verify(self, asset, name, size, digest):
        require(asset.get('name') == name and asset.get('state') == 'uploaded', 'Asset upload has not completed: ' + name)
        require(type(asset.get('size')) is int and asset['size'] == size and asset.get('digest') == 'sha256:' + digest, 'Existing asset differs or lacks a SHA256 digest; preserved: ' + name)

    def preflight(self, inventory):
        expected = {part['name']: part for part in self.archive.parts}
        for name, asset in inventory.items():
            if name.startswith(self.archive.name + '.part'):
                require(name in expected, 'Unexpected numbered part asset; use a clean matching draft.')
                if asset.get('state') == 'uploaded':
                    part = expected[name]
                    self.verify(asset, name, part['size'], part['sha256'])
                else:
                    require(asset.get('state') == 'starter', 'Unexpected part asset state.')

    def upload(self, name, size, digest, make_data, content_type):
        upload_base = self.draft()
        existing = self.assets().get(name)
        if existing and existing.get('state') == 'uploaded':
            self.verify(existing, name, size, digest)
            print('Verified existing ' + name, flush=True)
            return
        if existing:
            require(existing.get('state') == 'starter', 'Unexpected asset state; preserved: ' + name)
            self.draft()
            self.client.request('DELETE', self.base + '/releases/assets/' + str(existing['id']))
        self.draft()
        try:
            self.client.request('POST', upload_base + '?name=' + urllib.parse.quote(name, safe=''), data=make_data(), length=size, content_type=content_type)
        except RuntimeError:
            # A timed-out POST may already have committed. Never repeat it
            # without reconciling the authenticated asset inventory.
            self.draft()
            final = self.assets().get(name)
            require(final is not None and final.get('state') == 'uploaded', 'Upload interrupted; retry this command to resume: ' + name)
            self.verify(final, name, size, digest)
        self.draft()
        final = self.assets().get(name)
        require(final is not None, 'Uploaded asset is missing; retry the same command.')
        self.verify(final, name, size, digest)
        print('Verified ' + name, flush=True)

    def run(self, assemble=False):
        self.draft()
        inventory = self.assets()
        self.preflight(inventory)
        metadata_hash = hashlib.sha256(self.archive.manifest).hexdigest()
        existing_metadata = inventory.get('company-update.json')
        if existing_metadata and existing_metadata.get('state') == 'uploaded':
            self.verify(existing_metadata, 'company-update.json', len(self.archive.manifest), metadata_hash)
        self.upload('company-update.json', len(self.archive.manifest), metadata_hash, lambda: self.archive.manifest, 'application/json')
        def transfer(part):
            self.upload(part['name'], part['size'], part['sha256'], lambda: self.archive.chunks(part), 'application/octet-stream')
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(transfer, self.archive.parts))
        self.draft()
        inventory = self.assets()
        for part in self.archive.parts:
            require(part['name'] in inventory, 'Part disappeared before final verification.')
            self.verify(inventory[part['name']], part['name'], part['size'], part['sha256'])
        self.verify(inventory.get('company-update.json', {}), 'company-update.json', len(self.archive.manifest), metadata_hash)
        print('All ' + str(len(self.archive.parts)) + ' parts and signed metadata verified. Release remains a draft.')
        if assemble:
            workflow = self.client.request('GET', self.base + '/actions/workflows/' + WORKFLOW)
            require(isinstance(workflow, dict) and workflow.get('state') == 'active' and workflow.get('path') == '.github/workflows/' + WORKFLOW, 'Install the assembly workflow on the repository default branch before using --assemble.')
            repository = self.client.request('GET', self.base)
            ref = repository.get('default_branch') if isinstance(repository, dict) else None
            require(isinstance(ref, str) and ref and len(ref) <= 255, 'Cannot determine repository default branch.')
            dispatch = {'ref': ref, 'inputs': {'release_id': self.release_id, 'version': self.archive.version, 'sha256': self.archive.sha256, 'bytes': str(self.archive.size), 'parts': str(len(self.archive.parts))}}
            data = json.dumps(dispatch).encode('utf-8')
            self.draft()
            self.client.request('POST', self.base + '/actions/workflows/' + WORKFLOW + '/dispatches', data=data, length=len(data))
            print('Assembly requested. Follow https://github.com/' + REPOSITORY + '/actions/workflows/' + WORKFLOW)
            print('Assembly verifies the final ZIP, retains the parts, and leaves the release unpublished.')
        else:
            print('Rerun with --assemble to request cloud assembly after reviewing these verified parts.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip', required=True, type=Path, dest='zip_path')
    parser.add_argument('--manifest', required=True, type=Path, help='company-update.json from Publish-CompanyRelease.ps1 -PrepareOnly')
    parser.add_argument('--public-key', required=True, type=Path, help='Separately trusted release-public-key.xml from your installed distribution')
    parser.add_argument('--release-id', required=True, help='Existing matching GitHub draft release ID')
    parser.add_argument('--assemble', action='store_true', help='Explicitly dispatch the assembly workflow after all parts verify; never publishes')
    args = parser.parse_args()
    require(re.fullmatch(r'[1-9][0-9]{0,17}', args.release_id), 'Invalid existing release ID.')
    archive = PreparedArchive(args.zip_path, args.manifest, args.public_key)
    print('Verified signed ZIP: ' + archive.name + ' (' + str(archive.size) + ' bytes, ' + str(len(archive.parts)) + ' parts).')
    token = os.environ.pop('GH_TOKEN', '') or getpass.getpass('GitHub token (hidden; this run only): ')
    client = GitHub(token)
    try:
        ChunkPublisher(archive, args.release_id, client).run(assemble=args.assemble)
    finally:
        client.token = None
        token = None


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Stopped. Retry the same command to resume verified chunks.', file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        # Do not print server bodies, exception URLs, headers, or credentials.
        print('Chunk upload stopped: ' + (str(error) if isinstance(error, RuntimeError) else type(error).__name__), file=sys.stderr)
        raise SystemExit(1)
