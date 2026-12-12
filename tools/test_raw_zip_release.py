"""Offline tests; deterministic fake RSA key is test-only and never used to publish."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest import mock
import zipfile

import raw_zip_release as publisher


def test_key():
    # Reproducible nonproduction fixture, so the tests need no crypto package/key store.
    generator = random.Random(20261208)

    def prime():
        while True:
            value = generator.getrandbits(512) | (1 << 511) | 1
            if any(value % p == 0 for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41)):
                continue
            d, shifts = value - 1, 0
            while d % 2 == 0:
                d //= 2
                shifts += 1
            for base in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53):
                x = pow(base, d, value)
                if x in (1, value - 1):
                    continue
                for _ in range(shifts - 1):
                    x = pow(x, 2, value)
                    if x == value - 1:
                        break
                else:
                    break
            else:
                if (value - 1) % 65537 != 0:
                    return value

    p, q = prime(), prime()
    modulus, exponent = p * q, 65537
    private = pow(exponent, -1, (p - 1) * (q - 1))
    encoded_n = base64.b64encode(modulus.to_bytes((modulus.bit_length() + 7) // 8, "big")).decode()
    return modulus, private, f"<RSAKeyValue><Modulus>{encoded_n}</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>"


MODULUS, PRIVATE, PUBLIC_XML = test_key()


def sign_payload(payload, path):
    data = json.dumps(payload, separators=(",", ":")).encode()
    digest = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
    key_bytes = (MODULUS.bit_length() + 7) // 8
    encoded = b"\x00\x01" + b"\xff" * (key_bytes - len(digest) - 3) + b"\x00" + digest
    signature = pow(int.from_bytes(encoded, "big"), PRIVATE, MODULUS).to_bytes(key_bytes, "big")
    publisher.write_json(path, {"schema": 1, "payload": base64.b64encode(data).decode(), "signature": base64.b64encode(signature).decode()})


def package_manifest(files, version):
    return {"schema": 1, "package": publisher.ROOT, "version": version,
            "files": [{"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                      for name, data in sorted(files.items())]}


class RawZipTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="company-rawzip-tests-")
        self.base = Path(self.temporary.name)
        self.root_files = self.base / "root-files"
        self.root_files.mkdir()
        self.baseline = self.base / "baseline.zip"
        vendor = {"app/vendor-small.bin": b"vendor-small-original" * 500,
                  "primary-runtime/vendor-large.bin": bytes(range(256)) * 1000}
        root = {"release-public-key.xml": PUBLIC_XML.encode(), "Company-Update.ps1": b"Original updater\r\n",
                "update-settings.json": json.dumps({"schema": 1, "repository": publisher.REPOSITORY, "version": "1.1.0"}).encode()}
        old = dict(vendor, **root)
        old["PACKAGE-MANIFEST.json"] = json.dumps(package_manifest(old, "1.1.0")).encode()
        # Interleave root entries with vendor entries, matching the production problem.
        order = ["app/vendor-small.bin", "Company-Update.ps1", "primary-runtime/vendor-large.bin",
                 "release-public-key.xml", "update-settings.json", "PACKAGE-MANIFEST.json"]
        with zipfile.ZipFile(self.baseline, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for name in order:
                archive.writestr(publisher.ROOT + "/" + name, old[name])
        updated = dict(vendor, **root)
        updated["Company-Update.ps1"] = b"New updater with fallback\r\n" * 20
        updated["update-settings.json"] = json.dumps({"schema": 1, "repository": publisher.REPOSITORY, "version": "1.1.1"}).encode()
        updated["PACKAGE-MANIFEST.json"] = json.dumps(package_manifest(updated, "1.1.1")).encode()
        for name, data in updated.items():
            if "/" not in name:
                (self.root_files / name).write_bytes(data)
        self.expected_files = updated
        self.sha = publisher.sha256_file(self.baseline)
        self.size = self.baseline.stat().st_size
        self.patch_dir = self.base / "prepared"
        self.manifest = self.base / "company-update.json"

    def tearDown(self):
        self.temporary.cleanup()

    def prepare(self, version="1.1.1"):
        with contextlib.redirect_stdout(io.StringIO()):
            recipe = publisher.prepare(self.baseline, self.root_files, version, self.patch_dir,
                                       baseline_sha=self.sha, baseline_size=self.size)
        target = recipe["target"]
        payload = {"schema": 1, "version": version, "repository": publisher.REPOSITORY, "tag": "v" + version,
                   "asset": target["asset"], "sha256": target["sha256"], "bytes": target["bytes"],
                   "rootFolder": publisher.ROOT, "minUpdaterVersion": 1}
        sign_payload(payload, self.manifest)
        return recipe

    def assemble(self, output=None, version="1.1.1"):
        with contextlib.redirect_stdout(io.StringIO()):
            return publisher.assemble(self.baseline, self.patch_dir, self.manifest, version, output or self.base / "rebuilt.zip",
                                      baseline_sha=self.sha, baseline_size=self.size, public_xml=PUBLIC_XML)

    def test_numeric_revision_order_and_strict_version_format(self):
        self.assertEqual(publisher.version_tuple("1.1.7"), (1, 1, 7, 0))
        self.assertEqual(publisher.version_tuple("1.1.7.0"), publisher.version_tuple("1.1.7"))
        self.assertLess(publisher.version_tuple("1.1.7"), publisher.version_tuple("1.1.7.5"))
        self.assertLess(publisher.version_tuple("1.1.7.9"), publisher.version_tuple("1.1.7.10"))
        self.assertLess(publisher.version_tuple("1.1.7.999999999"), publisher.version_tuple("1.1.8"))
        for value in ("1.1", "1.1.7.5.0", "1.1.7.05", "1.1.7.-1", "1.1.7.+5", "1.1.7.5\n", "1.1.7.1000000000", "1.1.7." + "9" * 10000, "v1.1.7.5", "1.1.7.5-rc1", "١.1.7.5", None, True):
            with self.subTest(value=str(value)[:50]), self.assertRaises(ValueError):
                publisher.version_tuple(value)

    def test_four_part_signed_release_reconstructs_exact_bytes(self):
        version = "1.1.7.5"
        files = {n: b for n, b in self.expected_files.items() if n != "PACKAGE-MANIFEST.json"}
        settings = json.loads(files["update-settings.json"])
        settings["version"] = version
        files["update-settings.json"] = json.dumps(settings).encode()
        files["PACKAGE-MANIFEST.json"] = json.dumps(package_manifest(files, version)).encode()
        for name, data in files.items():
            if "/" not in name:
                (self.root_files / name).write_bytes(data)
        recipe = self.prepare(version)
        self.assemble(version=version)
        self.assertEqual(recipe["version"], version)
        self.assertEqual(recipe["target"]["asset"], "ChatGPT-Company-1.1.7.5-win-x64.zip")
        self.assertEqual((self.base / "rebuilt.zip").read_bytes(), (self.patch_dir / recipe["target"]["asset"]).read_bytes())
        with zipfile.ZipFile(self.base / "rebuilt.zip") as archive:
            self.assertEqual(json.loads(archive.read(publisher.ROOT + "/PACKAGE-MANIFEST.json"))["version"], version)
        with self.assertRaisesRegex(ValueError, "version/repository/tag"):
            publisher.verify_signed_manifest(self.manifest, "1.1.7", public_xml=PUBLIC_XML)

    def test_exact_reconstruction_and_vendor_raw_preservation(self):
        recipe = self.prepare()
        self.assemble()
        local = self.patch_dir / recipe["target"]["asset"]
        self.assertEqual(local.read_bytes(), (self.base / "rebuilt.zip").read_bytes())
        old_records = {r["name"]: r for r in publisher.zip_records(self.baseline)}
        with zipfile.ZipFile(local) as archive:
            self.assertIsNone(archive.testzip())
            for name, data in self.expected_files.items():
                self.assertEqual(archive.read(publisher.ROOT + "/" + name), data)
        with open(self.baseline, "rb") as old, open(local, "rb") as new:
            for record in publisher.zip_records(local):
                if record["name"].startswith((publisher.ROOT + "/app/", publisher.ROOT + "/primary-runtime/")):
                    previous = old_records[record["name"]]
                    old.seek(previous["offset"])
                    new.seek(record["offset"])
                    self.assertEqual(old.read(previous["bytes"]), new.read(record["bytes"]))

    def test_reviewed_repair_roots_are_reconstructed_and_hashed(self):
        updated = {name: data for name, data in self.expected_files.items() if name != 'PACKAGE-MANIFEST.json'}
        for name in publisher.REVIEWED_ROOT_ADDITIONS:
            updated[name] = ('reviewed repair ' + name).encode()
            (self.root_files / name).write_bytes(updated[name])
        updated['PACKAGE-MANIFEST.json'] = json.dumps(package_manifest(updated, '1.1.1')).encode()
        (self.root_files / 'PACKAGE-MANIFEST.json').write_bytes(updated['PACKAGE-MANIFEST.json'])
        self.prepare()
        self.assemble()
        with zipfile.ZipFile(self.base / 'rebuilt.zip') as archive:
            self.assertIsNone(archive.testzip())
            for name in publisher.REVIEWED_ROOT_ADDITIONS:
                self.assertEqual(archive.read(publisher.ROOT + '/' + name), updated[name])

    def test_unreviewed_root_addition_rejected(self):
        (self.root_files / 'unexpected-auth-cache.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'reviewed additions'):
            self.prepare()

    def test_reviewed_root_without_manifest_entry_rejected(self):
        name = next(iter(publisher.REVIEWED_ROOT_ADDITIONS))
        (self.root_files / name).write_text('missing from manifest')
        with self.assertRaisesRegex(ValueError, 'Root package manifest entries mismatch'):
            self.prepare()

    def test_tampered_signature_rejected(self):
        self.prepare()
        envelope = publisher.read_json(self.manifest)
        signature = bytearray(base64.b64decode(envelope["signature"]))
        signature[5] ^= 1
        envelope["signature"] = base64.b64encode(signature).decode()
        publisher.write_json(self.manifest, envelope)
        with self.assertRaisesRegex(ValueError, "signature verification"):
            self.assemble()
        self.assertFalse((self.base / "rebuilt.zip").exists())

    def test_tampered_patch_rejected(self):
        self.prepare()
        patch = self.patch_dir / "roots.patch.zip"
        data = bytearray(patch.read_bytes())
        data[35] ^= 1
        patch.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.assemble()

    def test_tampered_baseline_rejected(self):
        self.prepare()
        with open(self.baseline, "r+b") as stream:
            stream.seek(50)
            stream.write(b"X")
        with self.assertRaisesRegex(ValueError, "Baseline ZIP SHA-256"):
            self.assemble()

    def test_changed_vendor_manifest_rejected(self):
        manifest = publisher.read_json(self.root_files / "PACKAGE-MANIFEST.json")
        next(r for r in manifest["files"] if r["path"].startswith("app/"))["sha256"] = "0" * 64
        publisher.write_json(self.root_files / "PACKAGE-MANIFEST.json", manifest)
        with self.assertRaisesRegex(ValueError, "Vendor file manifest changed"):
            self.prepare()

    def test_root_hash_mismatch_rejected(self):
        (self.root_files / "Company-Update.ps1").write_bytes(b"Unmanifested change")
        with self.assertRaisesRegex(ValueError, "Root file"):
            self.prepare()

    def test_extra_root_rejected(self):
        (self.root_files / "secret.txt").write_text("test-only")
        with self.assertRaisesRegex(ValueError, "root file set"):
            self.prepare()

    def test_out_of_bounds_recipe_rejected(self):
        self.prepare()
        recipe = publisher.read_json(self.patch_dir / "recipe.json")
        recipe["segments"][0]["offset"] = self.size
        publisher.write_json(self.patch_dir / "recipe.json", recipe)
        with self.assertRaisesRegex(ValueError, "out of bounds"):
            self.assemble()

    def test_wrong_recipe_target_rejected(self):
        self.prepare()
        recipe = publisher.read_json(self.patch_dir / "recipe.json")
        recipe["target"]["sha256"] = "0" * 64
        publisher.write_json(self.patch_dir / "recipe.json", recipe)
        with self.assertRaisesRegex(ValueError, "differs from signed manifest"):
            self.assemble()

    def test_final_hash_mismatch_leaves_no_target(self):
        recipe = self.prepare()
        central = self.patch_dir / "central-directory.bin"
        data = bytearray(central.read_bytes())
        data[10] ^= 1
        central.write_bytes(data)
        recipe["central"]["sha256"] = publisher.sha256_file(central)
        publisher.write_json(self.patch_dir / "recipe.json", recipe)
        with self.assertRaisesRegex(ValueError, "Reconstructed signed ZIP SHA-256"):
            self.assemble()
        self.assertFalse((self.base / "rebuilt.zip").exists())
        self.assertFalse((self.base / "rebuilt.zip.partial").exists())

    def test_version_mismatch_and_unsafe_download_urls(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError, "version/repository/tag"):
            publisher.verify_signed_manifest(self.manifest, "1.1.2", public_xml=PUBLIC_XML)
        for value in ("1.1", "v1.1.1", "01.1.1", "1.1.1; echo injected", "1.1.1\n"):
            with self.assertRaises(ValueError):
                publisher.version_tuple(value)
        for url in ("http://github.com/foo", "https://github.com.attacker.example/", "https://user:password@github.com/", "https://example.com/file"):
            with self.assertRaises(ValueError):
                publisher.validate_download_url(url)

    def test_redirect_strips_authorization(self):
        request = publisher.urllib.request.Request("https://api.github.com/repos/" + publisher.PUBLISH_REPOSITORY + "/releases/assets/1",
                                                   headers={"Authorization": "Bearer test-only"})
        redirected = publisher.SafeGitHubRedirect().redirect_request(request, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/test")
        self.assertIsNone(redirected.get_header("Authorization"))

    def test_draft_lookup_uses_release_id_and_rejects_published(self):
        fixture = {"id": 123, "draft": True, "tag_name": "v1.1.1", "prerelease": False,
                   "html_url": "https://github.com/" + publisher.PUBLISH_REPOSITORY + "/releases/tag/untagged-test", "assets": []}
        with mock.patch.object(publisher, "github_json", return_value=fixture) as api:
            self.assertEqual(publisher.get_draft("1.1.1", "test-only", 123)["id"], 123)
            self.assertEqual(api.call_args.args[0], "https://api.github.com/repos/" + publisher.PUBLISH_REPOSITORY + "/releases/123")
        fixture["draft"] = False
        with mock.patch.object(publisher, "github_json", return_value=fixture):
            with self.assertRaisesRegex(ValueError, "existing ordinary draft"):
                publisher.get_draft("1.1.1", "test-only", 123)

    def test_repository_rename_preserves_signed_identity_and_pins_api_destination(self):
        self.prepare()
        payload = publisher.verify_signed_manifest(self.manifest, "1.1.1", public_xml=PUBLIC_XML)
        self.assertEqual(payload["repository"], "CubeixRop/chatgpt-company-releases")
        self.assertEqual(publisher.PUBLISH_REPOSITORY, "CubeixRop/Cubes-ChatGPT")
        payload["repository"] = publisher.PUBLISH_REPOSITORY
        sign_payload(payload, self.manifest)
        with self.assertRaisesRegex(ValueError, "version/repository/tag"):
            publisher.verify_signed_manifest(self.manifest, "1.1.1", public_xml=PUBLIC_XML)
        with mock.patch.object(publisher.urllib.request, "build_opener") as opener:
            for repository in (publisher.REPOSITORY, "attacker/Cubes-ChatGPT"):
                with self.assertRaisesRegex(ValueError, "Unexpected GitHub API URL"):
                    publisher.github_json("https://api.github.com/repos/" + repository + "/releases/123", "test-only")
            opener.assert_not_called()

    def test_upload_stream_and_server_digest_validation(self):
        recipe = self.prepare()
        path = self.patch_dir / recipe["target"]["asset"]
        payload = publisher.verify_signed_manifest(self.manifest, "1.1.1", public_xml=PUBLIC_XML)
        fake_asset = {"id": 456, "name": path.name, "state": "uploaded", "size": path.stat().st_size,
                      "digest": "sha256:" + publisher.sha256_file(path)}
        connection = mock.MagicMock()
        response = connection.getresponse.return_value
        response.status = 201
        response.read.return_value = json.dumps(fake_asset).encode()
        with mock.patch.object(publisher.http.client, "HTTPSConnection", return_value=connection):
            self.assertEqual(publisher.upload_target(path, "1.1.1", 123, payload, "test-only")["id"], 456)
            self.assertEqual(hashlib.sha256(b"".join(call.args[0] for call in connection.send.call_args_list)).hexdigest(), payload["sha256"])
            self.assertTrue(all(len(call.args[0]) <= publisher.CHUNK for call in connection.send.call_args_list))
            self.assertEqual(connection.putrequest.call_args.args[0], "POST")
            self.assertIn("/releases/123/assets?name=", connection.putrequest.call_args.args[1])
            fake_asset["digest"] = "sha256:" + "0" * 64
            response.read.return_value = json.dumps(fake_asset).encode()
            with self.assertRaisesRegex(ValueError, "GitHub SHA-256 digest mismatch"):
                publisher.upload_target(path, "1.1.1", 123, payload, "test-only")


if __name__ == "__main__":
    unittest.main(verbosity=2)
