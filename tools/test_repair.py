"""Signed repair fixtures: no publisher key, personal profile, or network access."""
import base64
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
import sys
import shutil
import zipfile
from unittest.mock import patch
from pathlib import Path
import subprocess
import tempfile
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def row(name, data):
    return {"path": name, "bytes": len(data), "sha256": sha(data)}


def manifest(version, files):
    return json.dumps({"schema": 1, "package": "ChatGPT-Company", "version": version, "files": [row(n, b) for n, b in sorted(files.items())]}, separators=(",", ":")).encode()


class RepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = cls.key.public_key().public_numbers()
        def b64(n):
            return base64.b64encode(n.to_bytes((n.bit_length() + 7) // 8, "big")).decode()
        cls.xml = "<RSAKeyValue><Modulus>" + b64(public.n) + "</Modulus><Exponent>" + b64(public.e) + "</Exponent></RSAKeyValue>"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cube-repair-test-")
        self.base = Path(self.temp.name)
        self.target = self.base / "source" / "ChatGPT-Company"
        self.repair = self.base / "repair"
        self.target.mkdir(parents=True)
        (self.repair / "repair-payload").mkdir(parents=True)
        self.old = {"Company-Update.ps1": (ROOT / "client/Company-Update.ps1").read_bytes(), "a.txt": b"old-a", "locked.txt": b"old-locked", "remove.txt": b"remove-me"}
        self.new = dict(self.old, **{"a.txt": b"new-a", "locked.txt": b"new-locked", "new.txt": b"added"})
        del self.new["remove.txt"]
        self.old_manifest = manifest("1.1.6", self.old)
        self.new_manifest = manifest("1.1.8", self.new)
        for name, data in dict(self.old, **{"PACKAGE-MANIFEST.json": self.old_manifest}).items():
            path = self.target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        payload = {n: b for n, b in self.new.items() if self.old.get(n) != b}
        payload["PACKAGE-MANIFEST.json"] = self.new_manifest
        for name, data in payload.items():
            path = self.repair / "repair-payload" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.meta = {"schema": 1, "kind": "Cube-GPT-portable-repair", "sourceVersion": "1.1.6", "targetVersion": "1.1.8", "sourceManifestSha256": sha(self.old_manifest), "targetManifestSha256": sha(self.new_manifest), "files": [row(n, b) for n, b in payload.items()], "removals": ["remove.txt"]}
        script = (HERE / "Apply-CubeGPT-Repair.ps1").read_text().replace("__PINNED_PUBLIC_KEY_XML__", self.xml).replace("__TARGET_VERSION__", "1.1.8")
        (self.repair / "Apply-CubeGPT-Repair.ps1").write_text(script, encoding="utf-8-sig")
        self.sign()

    def tearDown(self):
        # Remove only the verified isolated fixture root, using long-path support.
        path = self.base.resolve()
        self.assertTrue(path.name.startswith("cube-repair-test-"))
        self.assertEqual(path.parent, Path(tempfile.gettempdir()).resolve())
        shutil.rmtree("\\\\?\\" + str(path))
        self.temp.cleanup()

    def sign(self):
        data = json.dumps(self.meta, separators=(",", ":")).encode()
        signature = self.key.sign(data, padding.PKCS1v15(), hashes.SHA256())
        (self.repair / "repair-update.json").write_text(json.dumps({"schema": 1, "payload": base64.b64encode(data).decode(), "signature": base64.b64encode(signature).decode()}))

    def snapshot(self):
        return {p.relative_to(self.target).as_posix(): p.read_bytes() for p in self.target.rglob("*") if p.is_file()}

    def run_repair(self, verify=False):
        command = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(self.repair / "Apply-CubeGPT-Repair.ps1"), "-TargetDirectory", str(self.target)]
        if verify:
            command.append("-VerifyOnly")
        return subprocess.run(command, capture_output=True, text=True, timeout=35)

    def assert_rejected_unchanged(self, verify=False):
        before = self.snapshot()
        result = self.run_repair(verify)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), before)
        return result

    def test_builder_prepares_only_required_changes_and_pinned_source(self):
        sys.path.insert(0, str(HERE))
        import build_repair
        baseline = self.base / "baseline.zip"
        target = self.base / "target.zip"
        for path, files, inventory in ((baseline, self.old, self.old_manifest), (target, self.new, self.new_manifest)):
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in dict(files, **{"PACKAGE-MANIFEST.json": inventory}).items():
                    archive.writestr("ChatGPT-Company/" + name, data)
        output = self.base / "prepared"
        with patch.object(build_repair, "BASE_SHA256", sha(baseline.read_bytes())), patch.object(build_repair, "BASE_BYTES", baseline.stat().st_size):
            payload_path = build_repair.prepare(baseline, target, output, target_version="1.1.8")
            payload = json.loads(payload_path.read_text())
            self.assertEqual({entry["path"] for entry in payload["files"]}, {"a.txt", "locked.txt", "new.txt", "PACKAGE-MANIFEST.json"})
            self.assertEqual(payload["removals"], ["remove.txt"])
            self.assertEqual(payload["sourceManifestSha256"], sha(self.old_manifest))
            self.assertEqual(payload["targetManifestSha256"], sha(self.new_manifest))
            baseline.write_bytes(baseline.read_bytes() + b"tamper")
            with self.assertRaises(Exception):
                build_repair.prepare(baseline, target, self.base / "rejected")
            self.assertFalse((self.base / "rejected").exists())

    def test_four_part_builder_pins_exact_target_and_applies_complete_repair(self):
        sys.path.insert(0, str(HERE))
        import build_repair
        version = "1.1.7.5"
        next_manifest = manifest(version, self.new)
        baseline = self.base / "baseline-four-part.zip"
        target = self.base / "target-four-part.zip"
        for path, files, inventory in ((baseline, self.old, self.old_manifest), (target, self.new, next_manifest)):
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in dict(files, **{"PACKAGE-MANIFEST.json": inventory}).items():
                    archive.writestr("ChatGPT-Company/" + name, data)
        output = self.base / "prepared-four-part"
        with patch.object(build_repair, "BASE_SHA256", sha(baseline.read_bytes())), patch.object(build_repair, "BASE_BYTES", baseline.stat().st_size), patch.object(build_repair, "PUBLIC_KEY_XML", self.xml):
            payload_path = build_repair.prepare(baseline, target, output, target_version=version)
        data = payload_path.read_bytes()
        signature = self.key.sign(data, padding.PKCS1v15(), hashes.SHA256())
        (output / "repair-update.json").write_text(json.dumps({"schema": 1, "payload": base64.b64encode(data).decode(), "signature": base64.b64encode(signature).decode()}))
        script = (output / "Apply-CubeGPT-Repair.ps1").read_text("utf-8-sig")
        self.assertNotIn("__TARGET_VERSION__", script)
        self.assertIn("$meta.targetVersion -cne '1.1.7.5'", script)
        self.assertIn(version, (output / "READ-ME-FIRST.txt").read_text())
        command = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(output / "Apply-CubeGPT-Repair.ps1"), "-TargetDirectory", str(self.target)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=35)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), dict(self.new, **{"PACKAGE-MANIFEST.json": next_manifest}))

    def test_signer_uses_explicit_fixture_key_and_refuses_wrong_version(self):
        def b64(n):
            return base64.b64encode(n.to_bytes((n.bit_length() + 7) // 8, "big")).decode()
        private = self.key.private_numbers()
        components = {"Modulus": private.public_numbers.n, "Exponent": private.public_numbers.e, "P": private.p, "Q": private.q, "DP": private.dmp1, "DQ": private.dmq1, "InverseQ": private.iqmp, "D": private.d}
        def rsa_component(name, number):
            width = 256 if name in ("Modulus", "D") else 128
            if name == "Exponent":
                return b64(number)
            return base64.b64encode(number.to_bytes(width, "big")).decode()
        xml = "<RSAKeyValue>" + "".join("<" + name + ">" + rsa_component(name, number) + "</" + name + ">" for name, number in components.items()) + "</RSAKeyValue>"
        fixture_key = self.base / "fixture-signing-key.dpapi"
        key_setup = "Import-Module ([IO.Path]::Combine($PSHOME,'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1')); $xml=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + base64.b64encode(xml.encode()).decode() + "')); [IO.File]::WriteAllText('" + str(fixture_key).replace("'", "''") + "',(ConvertFrom-SecureString (ConvertTo-SecureString $xml -AsPlainText -Force)))"
        setup = subprocess.run(["powershell.exe", "-NoProfile", "-Command", key_setup], capture_output=True, text=True, timeout=15)
        self.assertEqual(setup.returncode, 0, setup.stderr)
        payload = self.base / "metadata.json"
        signed = self.base / "signed.json"
        payload.write_text(json.dumps(self.meta))
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(ROOT / "publisher/Sign-RepairMetadata.ps1"), "-PayloadPath", str(payload), "-OutputPath", str(signed), "-SigningKeyPath", str(fixture_key)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        envelope = json.loads(signed.read_text())
        signed_data = base64.b64decode(envelope["payload"])
        self.assertEqual(signed_data, payload.read_bytes())
        self.key.public_key().verify(base64.b64decode(envelope["signature"]), signed_data, padding.PKCS1v15(), hashes.SHA256())
        signed.unlink()
        payload.write_text(json.dumps(dict(self.meta, targetVersion="1.1.7")))
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(signed.exists())
        payload.write_text(json.dumps(dict(self.meta, targetVersion="1.1.7.5")))
        result = subprocess.run(command + ["-TargetVersion", "1.1.7.5"], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        envelope = json.loads(signed.read_text())
        signed_data = base64.b64decode(envelope["payload"])
        self.assertEqual(signed_data, payload.read_bytes())
        self.key.public_key().verify(base64.b64decode(envelope["signature"]), signed_data, padding.PKCS1v15(), hashes.SHA256())

    def test_valid_signature_verify_only_then_complete_repair(self):
        before = self.snapshot()
        result = self.run_repair(True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), before)
        result = self.run_repair()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), dict(self.new, **{"PACKAGE-MANIFEST.json": self.new_manifest}))
        self.assertEqual(len(list(self.target.parent.glob(".cube-gpt-repair-backup-*"))), 1)

    def test_tampered_signature_and_source_rejected_before_changes(self):
        envelope = json.loads((self.repair / "repair-update.json").read_text())
        signature = bytearray(base64.b64decode(envelope["signature"]))
        signature[0] ^= 1
        envelope["signature"] = base64.b64encode(signature).decode()
        (self.repair / "repair-update.json").write_text(json.dumps(envelope))
        result = self.assert_rejected_unchanged()
        self.assertIn("signature", result.stdout)
        self.sign()
        (self.target / "a.txt").write_bytes(b"modified-source")
        result = self.assert_rejected_unchanged()
        self.assertIn("Modified or missing source", result.stdout)

    def test_wrong_source_manifest_and_exe_managed_location_rejected(self):
        (self.target / "PACKAGE-MANIFEST.json").write_bytes(b"{}")
        self.assert_rejected_unchanged()
        (self.target / "PACKAGE-MANIFEST.json").write_bytes(self.old_manifest)
        managed = self.base / "App" / "1.1.6" / "ChatGPT-Company"
        managed.parent.mkdir(parents=True)
        self.target.rename(managed)
        self.target = managed
        result = self.assert_rejected_unchanged()
        self.assertIn("managed by the EXE", result.stdout)

    def test_payload_tamper_and_unlisted_files_rejected(self):
        path = self.repair / "repair-payload/a.txt"
        path.write_bytes(b"tampered")
        self.assert_rejected_unchanged()
        path.write_bytes(b"new-a")
        (self.repair / "repair-payload/unlisted.txt").write_bytes(b"unlisted")
        self.assert_rejected_unchanged()
        (self.repair / "repair-payload/unlisted.txt").unlink()
        (self.target / "private-chat.txt").write_bytes(b"must-not-move-or-copy")
        result = self.assert_rejected_unchanged()
        self.assertIn("unlisted files", result.stdout)

    def test_signed_inventory_incomplete_or_duplicate_rejected(self):
        original = json.loads(json.dumps(self.meta))
        self.meta["removals"] = []
        self.sign()
        result = self.assert_rejected_unchanged()
        self.assertIn("removal inventory is incomplete", result.stdout)
        self.meta = original
        self.meta["files"].append(dict(self.meta["files"][0]))
        self.sign()
        self.assert_rejected_unchanged()

    def test_signed_unsafe_paths_rejected(self):
        original = json.loads(json.dumps(self.meta))
        for name in ("../outside.txt", "app/../outside.txt", "app\\outside.txt", "/outside.txt", "app/file.txt:stream", "app/CON.txt", "app/trailing. ", "app//file"):
            with self.subTest(name=name):
                self.meta = json.loads(json.dumps(original))
                self.meta["files"][0]["path"] = name
                self.sign()
                result = self.assert_rejected_unchanged()
                self.assertIn("Invalid repair path", result.stdout)

    def test_locked_later_file_rolls_back_earlier_writes(self):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        create.restype = ctypes.c_void_p
        close = kernel.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        # Read sharing permits preflight and backup reads, but denies replacement.
        handle = create(str(self.target / "locked.txt"), 0x80000000, 1, None, 3, 0x80, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.assert_rejected_unchanged()
            self.assertNotIn("rollback could not restore", result.stdout)
        finally:
            close(handle)

    def test_long_nested_application_file_is_verified_and_repaired(self):
        name = "app/" + ("nested-" * 12 + "/") * 2 + "payload-" * 12 + ".bin"
        self.old[name] = b"long-old"
        self.new[name] = b"long-new"
        path = Path("\\\\?\\" + str(self.target / name))
        path.parent.mkdir(parents=True)
        path.write_bytes(self.old[name])
        self.old_manifest = manifest("1.1.6", self.old)
        self.new_manifest = manifest("1.1.8", self.new)
        (self.target / "PACKAGE-MANIFEST.json").write_bytes(self.old_manifest)
        next_manifest = self.repair / "repair-payload/PACKAGE-MANIFEST.json"
        next_manifest.write_bytes(self.new_manifest)
        next_path = Path("\\\\?\\" + str(self.repair / "repair-payload" / name))
        next_path.parent.mkdir(parents=True)
        next_path.write_bytes(self.new[name])
        self.meta["sourceManifestSha256"] = sha(self.old_manifest)
        self.meta["targetManifestSha256"] = sha(self.new_manifest)
        self.meta["files"] = [entry for entry in self.meta["files"] if entry["path"] != "PACKAGE-MANIFEST.json"] + [row("PACKAGE-MANIFEST.json", self.new_manifest), row(name, self.new[name])]
        self.sign()
        result = self.run_repair()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), b"long-new")

    def test_reparse_source_directory_rejected(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "private.txt").write_bytes(b"private")
        link = self.target / "linked"
        result = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        try:
            result = self.run_repair()
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((outside / "private.txt").read_bytes(), b"private")
            self.assertEqual((self.target / "a.txt").read_bytes(), b"old-a")
        finally:
            os.rmdir(link)


if __name__ == "__main__":
    unittest.main()
