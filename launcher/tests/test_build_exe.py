"""Compile the real launcher around a tiny nonsecret four-part release fixture."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

LAUNCHER = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("launcher_builder", LAUNCHER / "build_exe.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class LauncherBuildTests(unittest.TestCase):
    def test_strict_three_and_four_part_versions(self):
        for value in ("1.1.7", "1.1.7.5", "0.0.0.0", "1.1.7.999999999"):
            self.assertEqual(builder.validate_version(value), value)
        for value in ("1.1", "1.1.7.5.0", "1.1.7.05", "1.1.7.5\n", "1.1.7.-1", "1.1.7.1000000000", "1.1.7.5\";bad", None, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                builder.validate_version(value)

    @unittest.skipUnless(os.name == "nt", "Windows .NET compiler required")
    def test_compiled_four_part_launcher_authenticates_its_exact_embedded_fixture(self):
        with tempfile.TemporaryDirectory(prefix="CubeGPT-LauncherBuild-") as directory:
            root = Path(directory)
            for name in ("CubeGpt.cs", "CredentialStore.cs", "BundleStore.cs", "app.manifest"):
                shutil.copy2(LAUNCHER / name, root / name)
            payload = root / "fixture.zip"
            content = b"synthetic package data; no provider request"
            manifest = json.dumps({"schema": 1, "package": "ChatGPT-Company", "version": "1.1.7.5", "files": [{"path": "fixture.txt", "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}]}).encode()
            with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("ChatGPT-Company/fixture.txt", content)
                archive.writestr("ChatGPT-Company/PACKAGE-MANIFEST.json", manifest)
            output = root / "Cube-GPT-1.1.7.5-win-x64.exe"
            with mock.patch.object(builder, "ROOT", root), mock.patch.object(sys, "argv", ["build_exe.py", "--zip", str(payload), "--output", str(output)]):
                builder.main()
            metadata = json.loads((root / "build/exe-build.json").read_text())
            self.assertEqual(metadata["version"], "1.1.7.5")
            self.assertEqual(metadata["manifestSha256"], hashlib.sha256(manifest).hexdigest())
            value = output.read_bytes()
            magic, offset, size, reserved = struct.unpack("<8sqqq", value[-32:])
            self.assertEqual((magic, size, reserved), (b"CUBEGPT1", payload.stat().st_size, 0))
            self.assertEqual(value[offset:-32], payload.read_bytes())
            # Inspect the actual compiled constant, rather than inferring it
            # from metadata emitted by the Python builder.
            inspect = root / "inspect.ps1"
            inspect.write_text("$a=[Reflection.Assembly]::LoadFile('" + str(output).replace("'", "''") + "');$a.GetType('CubeGpt.BuildInfo').GetField('Version').GetRawConstantValue()")
            result = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(inspect)], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "1.1.7.5")


if __name__ == "__main__":
    unittest.main()
