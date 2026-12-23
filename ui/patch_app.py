"""Deterministically extend the pinned packaged app; never patch a running install.

The separate patch_astra module handles the webview composer and effort slider.
Per-file pins make upstream UI/runtime drift a review gate, not a best-effort patch.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parent
MAIN = '.vite/build/early-bootstrap.js'
PRELOAD = '.vite/build/preload.js'
PINS = {
    MAIN: 'd60a8ed516d3ce3f159d71ea638ceae25002a42a8e628755497e922ff3bca441',
    PRELOAD: 'e383f8a34b20353436a68cd3cf66f2c1e61b69d78a6fe29a6eb9ddc8c328baa2',
}
MARKER = b'Cube-GPT 1.1.9:'
EXE_PIN = '33dc692b8ded1802738e2fa3c439052c5d319f04492cf142d1e09a39136738ac'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Asar:
    def __init__(self, path: Path):
        self.path = Path(path)
        with self.path.open('rb') as stream:
            first = stream.read(16)
            if len(first) != 16:
                raise ValueError('Truncated ASAR header')
            size, header_size, pickle_size, json_size = struct.unpack('<4I', first)
            if size != 4 or header_size != pickle_size + 4 or not 0 < json_size <= pickle_size - 4 or header_size > 16000000:
                raise ValueError('Invalid ASAR header')
            self.tree = json.loads(stream.read(json_size))
            self.start = 8 + header_size
        self.files: dict[str, dict] = {}
        self._walk(self.tree)

    def _walk(self, node: dict, prefix: str = '') -> None:
        for name, item in node.get('files', {}).items():
            if not name or name in ('.', '..') or '/' in name or '\\' in name:
                raise ValueError('Unsafe ASAR entry')
            path = f'{prefix}/{name}'.lstrip('/')
            if 'files' in item:
                self._walk(item, path)
            else:
                self.files[path] = item

    def read(self, name: str) -> bytes:
        item = self.files[name]
        if item.get('unpacked') or 'link' in item:
            raise ValueError('Cannot read an unpacked or linked patch target')
        offset, size = int(item['offset']), item['size']
        if offset < 0 or size < 0:
            raise ValueError('Invalid ASAR entry bounds')
        with self.path.open('rb') as stream:
            stream.seek(self.start + offset)
            result = stream.read(size)
        if len(result) != size:
            raise ValueError('Truncated ASAR entry')
        integrity = item.get('integrity')
        if integrity and integrity.get('algorithm') == 'SHA256' and integrity.get('hash') != digest(result):
            raise ValueError(f'ASAR integrity mismatch: {name}')
        return result


def integrity(data: bytes) -> dict:
    block_size = 4 * 1024 * 1024
    return {'algorithm': 'SHA256', 'hash': digest(data), 'blockSize': block_size,
            'blocks': [digest(data[i:i + block_size]) for i in range(0, len(data), block_size)]}


def rewrite(source: Asar, destination: Path, replacements: dict[str, bytes], removed: set[str]) -> None:
    tree = copy.deepcopy(source.tree)
    offset = 0
    ordered: list[tuple[str, dict]] = []

    def visit(node: dict, prefix: str = '') -> None:
        nonlocal offset
        for name, item in list(node.get('files', {}).items()):
            path = f'{prefix}/{name}'.lstrip('/')
            if path in removed:
                del node['files'][name]
                continue
            if 'files' in item:
                visit(item, path)
            elif not item.get('unpacked') and 'link' not in item:
                if path in replacements:
                    item['size'] = len(replacements[path])
                    item['integrity'] = integrity(replacements[path])
                item['offset'] = str(offset)
                offset += item['size']
                ordered.append((path, item))
    visit(tree)
    encoded = json.dumps(tree, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    padded = encoded + b'\0' * (-len(encoded) % 4)
    header = struct.pack('<4I', 4, 8 + len(padded), 4 + len(padded), len(encoded)) + padded
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + '.patching')
    if destination.exists() or temporary.exists():
        raise ValueError('Output exists; use a new isolated output path')
    try:
        with temporary.open('xb') as output:
            output.write(header)
            for path, _ in ordered:
                output.write(replacements[path] if path in replacements else source.read(path))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def patch_executable(source_exe: Path, output_exe: Path, source_asar: Asar, output_asar: Asar,
                     webview: tuple[Asar, Asar] | None = None) -> dict:
    """Update the existing fixed-size ASAR hash resource, retaining enforcement.

    The vendor EXE has one JSON ASAR-integrity resource. Substituting the same
    length hash preserves PE resource layout. The package signature/hashes cover
    the changed EXE; its original vendor Authenticode signature no longer applies.
    """
    original = Path(source_exe).read_bytes()
    if digest(original) != EXE_PIN:
        raise ValueError('Unreviewed vendor executable')
    output_exe = Path(output_exe)
    if output_exe.exists() or output_exe.resolve() == Path(source_exe).resolve():
        raise ValueError('Executable output must be a new isolated path')
    def header_hash(archive):
        with archive.path.open('rb') as stream:
            header = stream.read(16)
            size = struct.unpack('<4I', header)[3]
            return digest(stream.read(size))
    before, after = header_hash(source_asar), header_hash(output_asar)
    needle = ('{"file":"resources\\\\app.asar","alg":"SHA256","value":"' + before + '"}').encode()
    if original.count(needle) != 1:
        raise ValueError('Executable ASAR integrity resource is not the reviewed layout')
    updated = original.replace(needle, needle.replace(before.encode(), after.encode()))
    if len(updated) != len(original) or updated.count(after.encode()) != 1:
        raise ValueError('Executable integrity-resource substitution failed')
    web_hashes = None
    if webview is not None:
        old_hash, new_hash = map(header_hash, webview)
        web_needle = ('{"file":"resources\\\\webview.asar","alg":"SHA256","value":"' + old_hash + '"}').encode()
        if updated.count(web_needle) != 1 or new_hash == old_hash:
            raise ValueError('Unexpected webview ASAR integrity resource')
        updated = updated.replace(web_needle, web_needle.replace(old_hash.encode(), new_hash.encode()))
        if len(updated) != len(original) or updated.count(new_hash.encode()) != 1 or old_hash.encode() in updated:
            raise ValueError('Webview integrity-resource substitution failed')
        web_hashes = {'before': old_hash, 'after': new_hash}
    output_exe.parent.mkdir(parents=True, exist_ok=True)
    with output_exe.open('xb') as stream:
        stream.write(updated)
    return {'before': digest(original), 'after': digest(updated), 'resourceBefore': before, 'resourceAfter': after,
            'webviewHeader': web_hashes, 'bytes': len(updated), 'vendorAuthenticodeValidAfterPatch': False,
            'asarIntegrityEnforcement': 'preserved'}


def patch(source: Path, destination: Path, report: Path, source_exe: Path | None = None, output_exe: Path | None = None,
          webview: tuple[Asar, Asar] | None = None) -> dict:
    source, destination, report = map(Path, (source, destination, report))
    if source.resolve() == destination.resolve():
        raise ValueError('In-place patching is prohibited')
    if report.exists():
        raise ValueError('Audit report exists; use a new path')
    archive = Asar(source)
    originals = {}
    for name, expected in PINS.items():
        data = archive.read(name)
        if MARKER in data or digest(data) != expected:
            raise ValueError(f'Unreviewed or already patched vendor source: {name}')
        originals[name] = data
    main = (ROOT / 'main-bridge.js').read_bytes() + b'\n;' + (ROOT / 'update-main.js').read_bytes()
    css = (ROOT / 'keys.css').read_text(encoding='utf-8')
    preload = (ROOT / 'keys-preload.js').read_text(encoding='utf-8')
    if preload.count('__CUBE_GPT_KEYS_CSS__') != 1:
        raise ValueError('UI stylesheet insertion point changed')
    preload = preload.replace('__CUBE_GPT_KEYS_CSS__', json.dumps(css, ensure_ascii=False)).encode('utf-8')
    replacements = {MAIN: originals[MAIN] + b'\n;' + main, PRELOAD: originals[PRELOAD] + b'\n;' + preload}
    removed = {name + '.owl-cjs-cache' for name in (MAIN, PRELOAD) if name + '.owl-cjs-cache' in archive.files}
    # The vendor loader can otherwise use cached bytecode for the original main.
    # Drop only the affected entries; preserve unrelated caches and their metadata.
    cache_name = '.owl-cjs-cache.json'
    if cache_name in archive.files:
        cache = json.loads(archive.read(cache_name))
        for name in (MAIN, PRELOAD):
            cache.pop(name, None)
            if isinstance(cache.get('oneByteSourceHashes'), dict):
                cache['oneByteSourceHashes'].pop(name, None)
        replacements[cache_name] = json.dumps(cache, separators=(',', ':')).encode('utf-8')
    rewrite(archive, destination, replacements, removed)
    verified = Asar(destination)
    for name, expected in replacements.items():
        if verified.read(name) != expected:
            raise ValueError(f'Patched output did not verify: {name}')
    for name in archive.files.keys() - replacements.keys() - removed:
        if archive.files[name].get('unpacked') or 'link' in archive.files[name]:
            if archive.files[name] != verified.files[name]:
                raise ValueError(f'Unpacked/link metadata changed: {name}')
        elif archive.read(name) != verified.read(name):
            raise ValueError(f'Unexpected vendor mutation: {name}')
    result = {
        'schema': 1, 'version': '1.1.9', 'sourceSha256': digest(source.read_bytes()),
        'outputSha256': digest(destination.read_bytes()), 'outputBytes': destination.stat().st_size,
        'sourceHeaderSha256': digest(source.read_bytes()[8:archive.start]),
        'outputHeaderSha256': digest(destination.read_bytes()[8:verified.start]),
        'changed': {name: {'before': digest(archive.read(name)), 'after': digest(value)} for name, value in replacements.items()},
        'removed': sorted(removed), 'preservedEntries': len(archive.files) - len(replacements) - len(removed),
        'uiLocation': 'Native model popover [class*=ModelPickerDropdownContent-], isolated preload DOM',
        'modelIdentity': '[data-model-selection-label] within clicked model trigger',
        'rendererArchiveChanged': webview is not None,
    }
    if bool(source_exe) != bool(output_exe):
        raise ValueError('Both source and output executable paths are required')
    if source_exe:
        result['executable'] = patch_executable(source_exe, output_exe, archive, verified, webview)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--source-exe', type=Path)
    parser.add_argument('--output-exe', type=Path)
    parser.add_argument('--source-webview', type=Path, help='Pristine pinned 1.1.6 webview.asar. Required for full releases.')
    parser.add_argument('--output-webview', type=Path)
    args = parser.parse_args()
    webview = None
    if args.source_webview or args.output_webview:
        if not all([args.source_webview, args.output_webview, args.source_exe, args.output_exe]):
            parser.error('Provide the original and target webview archives and executables together')
        from patch_astra import patch as patch_renderer
        patch_renderer(args.source_webview, args.output_webview, args.report.with_suffix('.renderer.json'))
        webview = Asar(args.source_webview), Asar(args.output_webview)
    result = patch(args.source, args.output, args.report, args.source_exe, args.output_exe, webview)
    print(json.dumps({'sha256': result['outputSha256'], 'bytes': result['outputBytes'], 'report': str(args.report)}))


if __name__ == '__main__':
    main()
