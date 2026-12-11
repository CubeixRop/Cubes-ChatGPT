"""ASAR patcher verification using synthetic archives; no live installation writes."""
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('patch_app', Path(__file__).with_name('patch_app.py'))
PATCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PATCH)


def fixture(path, files):
    root = {'files': {}}
    offset, content = 0, b''
    for name, data in files.items():
        node = root
        parts = name.split('/')
        for component in parts[:-1]:
            node = node['files'].setdefault(component, {'files': {}})
        node['files'][parts[-1]] = {'size': len(data), 'offset': str(offset), 'integrity': PATCH.integrity(data)}
        offset += len(data)
        content += data
    encoded = json.dumps(root, separators=(',', ':')).encode()
    padded = encoded + b'\0' * (-len(encoded) % 4)
    path.write_bytes(struct.pack('<4I', 4, len(padded) + 8, len(padded) + 4, len(encoded)) + padded + content)


class PatchTests(unittest.TestCase):
    def test_rewrite_changes_only_reviewed_entries_and_removes_cached_bytecode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.asar', root / 'target.asar'
            fixture(source, {'main.js': b'original-main', 'cache': b'oldbytecode', 'other.js': b'keep-me', 'empty': b''})
            PATCH.rewrite(PATCH.Asar(source), target, {'main.js': b'new-main-longer'}, {'cache'})
            archive = PATCH.Asar(target)
            self.assertEqual(archive.read('main.js'), b'new-main-longer')
            self.assertEqual(archive.read('other.js'), b'keep-me')
            self.assertEqual(archive.read('empty'), b'')
            self.assertNotIn('cache', archive.files)

    def test_unknown_vendor_source_is_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.asar', root / 'target.asar'
            fixture(source, {PATCH.MAIN: b'unreviewed-vendor', PATCH.PRELOAD: b'unknown'})
            with self.assertRaisesRegex(ValueError, 'Unreviewed'):
                PATCH.patch(source, target, root / 'audit.json')
            self.assertFalse(target.exists())

    def test_corrupt_vendor_integrity_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.asar'
            fixture(path, {'main.js': b'good'})
            data = path.read_bytes()
            path.write_bytes(data[:-4] + b'evil')
            with self.assertRaisesRegex(ValueError, 'integrity mismatch'):
                PATCH.Asar(path).read('main.js')

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.asar', root / 'target.asar'
            fixture(source, {'main.js': b'good'})
            target.write_bytes(b'user-file')
            with self.assertRaisesRegex(ValueError, 'Output exists'):
                PATCH.rewrite(PATCH.Asar(source), target, {'main.js': b'new'}, set())
            self.assertEqual(target.read_bytes(), b'user-file')


if __name__ == '__main__':
    unittest.main()
