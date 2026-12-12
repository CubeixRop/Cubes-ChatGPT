"""Synthetic security/integrity integration tests for the compiled BundleStore.

No personal profiles, actual app launches, network access or real API keys.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import warnings
import zipfile

TOOLS = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
ROOT = "ChatGPT-Company/"
VERSION = "9.8.7"
BASE = {"app/ChatGPT.exe": b"synthetic-app-only", "runtime/example.txt": b"safe fixture data"}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def manifest_bytes():
    return json.dumps({"schema": 1, "package": "ChatGPT-Company", "version": VERSION,
                       "files": [{"path": path, "bytes": len(data), "sha256": digest(data)}
                                 for path, data in BASE.items()]}, separators=(",", ":")).encode()


def payload(extra=()):
    stream = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, data in BASE.items():
                archive.writestr(ROOT + path, data)
            archive.writestr(ROOT + "PACKAGE-MANIFEST.json", manifest_bytes())
            for path, data, attrs in extra:
                info = zipfile.ZipInfo(path)
                info.external_attr = attrs
                info.create_system = 3
                archive.writestr(info, data)
    return stream.getvalue()


HARNESS = r'''
using System;
using System.IO;
namespace CubeGpt {
 internal static class BuildInfo {
  public const string Version = "__VERSION__";
  public const string PayloadSha256 = "__PAYLOAD_SHA__";
  public const long PayloadBytes = __PAYLOAD_BYTES__L;
  public const string ManifestSha256 = "__MANIFEST_SHA__";
 }
 internal static class TestHarness {
  public static int Main(string[] args) {
   AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
   AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
   try {
    if(args.Length == 2 && args[0] == "--verify") { BundleStore.Verify(args[1], null); Console.WriteLine("verified"); }
    else Console.WriteLine(BundleStore.Ensure(System.Reflection.Assembly.GetExecutingAssembly().Location, args[0], null));
    return 0;
   } catch(Exception error) { Console.WriteLine(error.GetType().Name + ": " + error.Message); return 2; }
  }
 }
}
'''


class BundleStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" or not CSC.exists():
            raise unittest.SkipTest("Windows .NET Framework compiler required")
        cls.temp = tempfile.TemporaryDirectory(prefix="CubeGPT-BundleStore-Test-")
        cls.work = Path(cls.temp.name)
        cls.sequence = 0
        cls.valid = cls.compile(payload())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def compile(cls, archive):
        cls.sequence += 1
        folder = cls.work / ("build-" + str(cls.sequence))
        folder.mkdir()
        harness = HARNESS.replace("__VERSION__", json.dumps(VERSION)[1:-1]).replace("__PAYLOAD_SHA__", digest(archive))
        harness = harness.replace("__PAYLOAD_BYTES__", str(len(archive))).replace("__MANIFEST_SHA__", digest(manifest_bytes()))
        source = folder / "Harness.cs"
        source.write_text(harness, encoding="utf-8")
        exe = folder / "Fixture.exe"
        result = subprocess.run([str(CSC), "/nologo", "/target:exe", "/optimize+", "/out:" + str(exe),
                                 "/r:System.IO.Compression.dll", "/r:System.Web.Extensions.dll",
                                 str(TOOLS / "BundleStore.cs"), str(source)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        offset = exe.stat().st_size
        with exe.open("ab") as stream:
            stream.write(archive)
            stream.write(b"CUBEGPT1" + struct.pack("<qqq", offset, len(archive), 0))
        return exe

    def store(self, suffix=""):
        return self.work / (self.id().split(".")[-1] + suffix)

    def run_fixture(self, store, executable=None, ok=True):
        result = subprocess.run([str(executable or self.valid), str(store)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stdout + result.stderr)
        return result.stdout.strip()

    def bundle(self, store):
        return store / "App" / VERSION / "ChatGPT-Company"

    def assert_no_payload(self, store):
        self.assertFalse(self.bundle(store).exists())
        if (store / "App").exists():
            self.assertFalse(list((store / "App").glob(".stage-*")))

    def test_valid_extract_and_repeat_launch(self):
        store = self.store()
        self.assertEqual(self.run_fixture(store), str(self.bundle(store)))
        self.assertEqual((self.bundle(store) / "app/ChatGPT.exe").read_bytes(), BASE["app/ChatGPT.exe"])
        self.assertEqual(self.run_fixture(store), str(self.bundle(store)))
        self.assertFalse(list((store / "App").glob(".quarantine-*")))

    def test_four_part_version_extracts_and_verifies_exact_manifest(self):
        global VERSION
        saved_version = VERSION
        try:
            VERSION = '1.1.7.5'
            executable = self.compile(payload())
            store = self.store()
            self.assertEqual(self.run_fixture(store, executable), str(self.bundle(store)))
            self.assertEqual(self.run_fixture(store, executable), str(self.bundle(store)))
            verified = subprocess.run([str(executable), '--verify', str(self.bundle(store))],
                                      capture_output=True, text=True, timeout=30)
            self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        finally:
            VERSION = saved_version

    def test_version_with_trailing_newline_rejected_before_extraction(self):
        global VERSION
        saved_version = VERSION
        try:
            for version in ('1.1.7\n', '1.1.7.5\n', '1.1.7.5\r\n'):
                with self.subTest(version=repr(version)):
                    VERSION = version
                    executable = self.compile(payload())
                    store = self.store('-' + str(self.sequence))
                    self.assertIn('build information is invalid', self.run_fixture(store, executable, ok=False))
                    self.assertFalse(store.exists())
        finally:
            VERSION = saved_version

    def test_same_length_tamper_restored_and_quarantined(self):
        store = self.store()
        self.run_fixture(store)
        target = self.bundle(store) / "app/ChatGPT.exe"
        target.write_bytes(b"X" * len(BASE["app/ChatGPT.exe"]))
        self.run_fixture(store)
        self.assertEqual(target.read_bytes(), BASE["app/ChatGPT.exe"])
        quarantine = list((store / "App").glob(".quarantine-*"))
        self.assertEqual(len(quarantine), 1)
        self.assertEqual((quarantine[0] / "ChatGPT-Company/app/ChatGPT.exe").read_bytes(), b"X" * len(BASE["app/ChatGPT.exe"]))

    def test_manifest_replacement_restored_from_pinned_hash(self):
        store = self.store()
        self.run_fixture(store)
        manifest = self.bundle(store) / "PACKAGE-MANIFEST.json"
        manifest.write_text('{"files":[]}', encoding="utf-8")
        self.run_fixture(store)
        self.assertEqual(manifest.read_bytes(), manifest_bytes())

    def test_unlisted_file_forces_restore(self):
        store = self.store()
        self.run_fixture(store)
        extra = self.bundle(store) / "unlisted.ps1"
        extra.write_text("synthetic only", encoding="utf-8")
        self.run_fixture(store)
        self.assertFalse(extra.exists())

    def test_payload_corruption_rejected_before_install(self):
        folder = self.work / "corrupted"
        folder.mkdir()
        exe = folder / "Corrupted.exe"
        data = bytearray(self.valid.read_bytes())
        offset = struct.unpack("<q", data[-24:-16])[0]
        data[offset + 15] ^= 0x01
        exe.write_bytes(data)
        store = self.store()
        self.assertIn("damaged or was changed", self.run_fixture(store, exe, ok=False))
        self.assert_no_payload(store)

    def test_corrupt_overlay_bounds_rejected(self):
        folder = self.work / "bounds"
        folder.mkdir()
        exe = folder / "Bounds.exe"
        data = bytearray(self.valid.read_bytes())
        data[-24:-16] = struct.pack("<q", 8)
        exe.write_bytes(data)
        store = self.store()
        self.assertIn("payload is invalid", self.run_fixture(store, exe, ok=False))
        self.assert_no_payload(store)

    def test_malicious_archive_paths_rejected(self):
        cases = [ROOT + "../escaped.txt", "../escaped.txt", "/absolute.txt", ROOT + "app\\wrong.txt",
                 ROOT + "app/stream:secret", ROOT + "app/CON.txt", "Other/file.txt", ROOT + "app/trailing. "]
        for index, name in enumerate(cases):
            with self.subTest(name=name):
                exe = self.compile(payload([(name, b"malicious fixture", 0)]))
                store = self.store(str(index))
                self.run_fixture(store, exe, ok=False)
                self.assert_no_payload(store)
                self.assertFalse((self.work / "escaped.txt").exists())

    def test_case_insensitive_duplicate_rejected(self):
        exe = self.compile(payload([(ROOT + "APP/CHATGPT.EXE", b"other contents", 0)]))
        store = self.store()
        self.assertIn("duplicate", self.run_fixture(store, exe, ok=False))
        self.assert_no_payload(store)

    def test_symbolic_archive_entry_rejected(self):
        exe = self.compile(payload([(ROOT + "link", b"../../outside", 0o120777 << 16)]))
        store = self.store()
        self.assertIn("Linked or special", self.run_fixture(store, exe, ok=False))
        self.assert_no_payload(store)

    def test_file_directory_collision_rejected(self):
        exe = self.compile(payload([(ROOT + "collision", b"file", 0), (ROOT + "collision/child", b"child", 0)]))
        store = self.store()
        self.assertIn("collides", self.run_fixture(store, exe, ok=False))
        self.assert_no_payload(store)

    def test_store_junction_refused_without_following(self):
        import ctypes
        store = self.store()
        outside = self.work / "outside-store"
        outside.mkdir()
        sentinel = outside / "sentinel.txt"
        sentinel.write_text("unchanged", encoding="utf-8")
        quote = lambda value: "'" + str(value).replace("'", "''") + "'"
        command = "New-Item -ItemType Junction -Path " + quote(store) + " -Target " + quote(outside) + " | Out-Null"
        encoded = base64.b64encode(command.encode("utf-16le")).decode()
        result = subprocess.run(["powershell.exe", "-NoProfile", "-EncodedCommand", encoded], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        try:
            self.assertIn("linked or redirected", self.run_fixture(store, ok=False))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "unchanged")
            self.assertFalse((outside / "App").exists())
        finally:
            # Remove only the junction entry. Never recurse into its target.
            self.assertTrue(ctypes.windll.kernel32.RemoveDirectoryW(str(store)))

    def test_read_only_verify_rejects_modified_bytes(self):
        store = self.store()
        self.run_fixture(store)
        bundle = self.bundle(store)
        result = subprocess.run([str(self.valid), "--verify", str(bundle)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        (bundle / "runtime/example.txt").write_bytes(b"changed")
        result = subprocess.run([str(self.valid), "--verify", str(bundle)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("was changed or is incomplete", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
