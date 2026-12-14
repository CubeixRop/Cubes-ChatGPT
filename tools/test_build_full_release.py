"""Exercise the release boundary with a small, fully inventoried ZIP fixture."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import build_full_release as builder
from raw_zip_release import sha256_file, zip_records


class FullReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / "base.zip"
        self.overlay = self.root / "overlay"
        self.overlay.mkdir()
        content = {
            "app/resources/app.asar": b"old-app" * 100,
            "app/resources/webview.asar": b"old-composer" * 1000,
            "app/resources/unchanged.pak": b"preserved-vendor" * 1000,
            "release-public-key.xml": b"pinned-public-test-fixture",
            "Start-ChatGPT-Company-Tutorial.png": b"old-guide",
            "update-settings.json": json.dumps({"schema": 1, "repository": "CubeixRop/chatgpt-company-releases", "version": "1.1.6", "checkIntervalHours": 6}).encode(),
        }
        manifest = {"schema": 1, "package": builder.ROOT, "version": "1.1.6", "files": [
            {"path": n, "bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in content.items()]}
        with zipfile.ZipFile(self.base, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in content.items():
                z.writestr(builder.ROOT + "/" + n, d)
            z.writestr(builder.ROOT + "/PACKAGE-MANIFEST.json", json.dumps(manifest))
        (self.overlay / "app/resources").mkdir(parents=True)
        (self.overlay / "app/resources/app.asar").write_bytes(b"new-audited-ui")
        (self.overlay / "app/resources/webview.asar").write_bytes(b"new-astra-composer")
        (self.overlay / "company-broker.exe").write_bytes(b"new-native-manager")
        settings = json.loads(content["update-settings.json"])
        settings["version"] = builder.TARGET_VERSION
        (self.overlay / "update-settings.json").write_text(json.dumps(settings))
        for name in builder.REVIEWED_CHANGES:
            path = self.overlay / name
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"reviewed release fixture component")

    def run_build(self):
        return builder.build(self.base, self.overlay, self.root / "out", baseline_sha=sha256_file(self.base), baseline_bytes=self.base.stat().st_size)

    def test_vendor_changes_are_inventoried_and_other_vendor_records_preserved(self):
        audit = self.run_build()
        target = self.root / "out" / audit["target"]["name"]
        with zipfile.ZipFile(target) as z:
            manifest, rows = builder.inventory(z)
            self.assertEqual(manifest["version"], builder.TARGET_VERSION)
            self.assertNotIn("Start-ChatGPT-Company-Tutorial.png", rows)
            self.assertEqual(z.read(builder.ROOT + "/app/resources/app.asar"), b"new-audited-ui")
            self.assertEqual(z.read(builder.ROOT + "/app/resources/webview.asar"), b"new-astra-composer")
            for n, row in rows.items():
                self.assertEqual(hashlib.sha256(z.read(builder.ROOT + "/" + n)).hexdigest(), row["sha256"])
        name = builder.ROOT + "/app/resources/unchanged.pak"
        raw = []
        for p in (self.base, target):
            r = next(r for r in zip_records(p) if r["name"] == name)
            with p.open("rb") as f:
                f.seek(r["offset"])
                raw.append(f.read(r["bytes"]))
        self.assertEqual(raw[0], raw[1])

    def test_unreviewed_profile_content_is_rejected(self):
        (self.overlay / "auth.json").write_text('{"credential":"must-not-ship"}')
        with self.assertRaisesRegex(ValueError, "Unreviewed"):
            self.run_build()
        self.assertFalse((self.root / "out").exists())

    def test_four_part_target_inventory_and_matching_update_settings(self):
        p = self.overlay / "update-settings.json"
        value = json.loads(p.read_text())
        value["version"] = "1.1.7.5"
        p.write_text(json.dumps(value))
        audit = builder.build(self.base, self.overlay, self.root / "out", baseline_sha=sha256_file(self.base), baseline_bytes=self.base.stat().st_size, target_version="1.1.7.5")
        self.assertEqual(audit["version"], "1.1.7.5")
        self.assertEqual(audit["target"]["name"], "ChatGPT-Company-1.1.7.5-win-x64.zip")
        with zipfile.ZipFile(self.root / "out" / audit["target"]["name"]) as z:
            manifest, _ = builder.inventory(z)
            self.assertEqual(manifest["version"], "1.1.7.5")
            self.assertEqual(json.loads(z.read(builder.ROOT + "/update-settings.json"))["version"], "1.1.7.5")

    def test_omitted_revision_cannot_create_a_same_version_update(self):
        with self.assertRaisesRegex(ValueError, "Version must increase"):
            builder.build(self.base, self.overlay, self.root / "out", base_version="1.1.7", target_version="1.1.7.0")
        self.assertFalse((self.root / "out").exists())

    def test_missing_matching_cli_is_rejected(self):
        (self.overlay / "company-cli.exe").unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete release overlay: company-cli.exe"):
            self.run_build()
        self.assertFalse((self.root / "out").exists())

    def test_endpoint_trust_identity_cannot_be_changed(self):
        p = self.overlay / "update-settings.json"
        value = json.loads(p.read_text())
        value["repository"] = "other/untrusted"
        p.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "Updater settings"):
            self.run_build()

    def test_publisher_token_pattern_is_rejected(self):
        (self.overlay / "README.txt").write_text("ghp_" + "A" * 36)
        with self.assertRaisesRegex(ValueError, "Credential pattern"):
            self.run_build()

    def test_wrong_baseline_fails_before_build(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            builder.build(self.base, self.overlay, self.root / "out", baseline_sha="0" * 64, baseline_bytes=self.base.stat().st_size)

    def test_provider_credential_pattern_is_rejected(self):
        (self.overlay / "README.txt").write_text("sk-" + "a1" * 32)
        with self.assertRaisesRegex(ValueError, "Credential pattern"):
            self.run_build()

    def test_vendor_name_cannot_exempt_a_different_binary(self):
        for path in builder.RUNTIME_01774:
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Credential pattern"):
                builder.check_overlay_bytes(path, b"sk-proj-" + b"a" * 76)


if __name__ == "__main__":
    unittest.main()
