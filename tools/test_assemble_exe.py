"""Offline assembly and network boundary tests. No credentials or real requests."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zipfile

SPEC = importlib.util.spec_from_file_location(
    "assemble_exe", Path(__file__).resolve().with_name("assemble_exe.py"))
exe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exe)
VERSION = "9.8.7"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="CubeGPT-EXE-Test-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.stub = self.work / "Cube-GPT.stub.exe"
        self.stub_data = b"MZ\x00synthetic launcher stub\x00"
        self.stub.write_bytes(self.stub_data)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("ChatGPT-Company/fixture.txt", "Synthetic data only")
        self.zip_data = stream.getvalue()
        self.payload = self.work / f"ChatGPT-Company-{VERSION}-win-x64.zip"
        self.payload.write_bytes(self.zip_data)
        self.expected = self.stub_data + self.zip_data + struct.pack(
            "<8sqqq", b"CUBEGPT1", len(self.stub_data), len(self.zip_data), 0)
        self.metadata = {"name": f"Cube-GPT-{VERSION}-win-x64.exe", "version": VERSION,
                         "bytes": len(self.expected), "sha256": sha(self.expected),
                         "payloadBytes": len(self.zip_data), "payloadSha256": sha(self.zip_data),
                         "offset": len(self.stub_data), "stubSha256": sha(self.stub_data),
                         "manifestSha256": "a" * 64, "apiKeyIncluded": False,
                         "githubTokenIncluded": False, "authenticodeSigned": False}
        self.metadata_path = self.work / "exe-build.json"
        self.write_metadata()

    def write_metadata(self):
        self.metadata_path.write_text(json.dumps(self.metadata), encoding="utf-8")

    def assemble(self):
        return exe.assemble(self.stub, self.payload, self.metadata_path, VERSION, self.work)

    def assert_no_exe(self):
        self.assertFalse((self.work / f"Cube-GPT-{VERSION}-win-x64.exe").exists())

    def test_valid_exact_byte_reconstruction_and_footer(self):
        target = self.assemble()
        self.assertEqual(target.read_bytes(), self.expected)
        self.assertEqual(exe.FOOTER.unpack(target.read_bytes()[-32:]),
                         (b"CUBEGPT1", len(self.stub_data), len(self.zip_data), 0))
        self.assertEqual(exe.sha256_file(target), self.metadata["sha256"])

    def test_four_part_version_preserves_exact_metadata_and_payload(self):
        version = "1.1.7.5"
        self.metadata.update(version=version, name=f"Cube-GPT-{version}-win-x64.exe")
        self.write_metadata()
        target = exe.assemble(self.stub, self.payload, self.metadata_path, version, self.work)
        self.assertEqual(target.name, "Cube-GPT-1.1.7.5-win-x64.exe")
        self.assertEqual(target.read_bytes(), self.expected)
        with self.assertRaisesRegex(ValueError, "filename/version mismatch"):
            exe.read_metadata(self.metadata_path, "1.1.7")

    def test_corrupt_stub_same_size_is_rejected(self):
        self.stub.write_bytes(b"X" + self.stub_data[1:])
        with self.assertRaisesRegex(ValueError, "stub SHA-256"):
            self.assemble()
        self.assert_no_exe()

    def test_corrupt_zip_same_size_is_rejected(self):
        self.payload.write_bytes(b"X" + self.zip_data[1:])
        with self.assertRaisesRegex(ValueError, "ZIP SHA-256"):
            self.assemble()
        self.assert_no_exe()

    def test_truncated_stub_and_zip_are_rejected(self):
        for path, original in ((self.stub, self.stub_data), (self.payload, self.zip_data)):
            with self.subTest(path=path.name):
                path.write_bytes(original[:-1])
                with self.assertRaisesRegex(ValueError, "size mismatch"):
                    self.assemble()
                self.assert_no_exe()
                path.write_bytes(original)

    def test_wrong_final_hash_deletes_failed_output(self):
        self.metadata["sha256"] = "0" * 64
        self.write_metadata()
        with self.assertRaisesRegex(ValueError, "Assembled EXE SHA-256"):
            self.assemble()
        self.assert_no_exe()

    def test_existing_target_is_preserved(self):
        target = self.work / self.metadata["name"]
        target.write_bytes(b"keep existing release")
        with self.assertRaises(FileExistsError):
            self.assemble()
        self.assertEqual(target.read_bytes(), b"keep existing release")

    def test_unsafe_or_wrong_metadata_names_are_rejected(self):
        for name in ("../outside.exe", "..\\outside.exe", "/tmp/outside.exe", "C:\\outside.exe",
                     "Cube-GPT-1.2.3-win-x64.exe", "Cube-GPT-9.8.7-win-x64.exe/extra"):
            with self.subTest(name=name):
                self.metadata["name"] = name
                self.write_metadata()
                with self.assertRaisesRegex(ValueError, "filename/version mismatch"):
                    self.assemble()
                self.assert_no_exe()

    def test_metadata_version_mismatch(self):
        self.metadata["version"] = "9.8.8"
        self.write_metadata()
        with self.assertRaisesRegex(ValueError, "filename/version mismatch"):
            self.assemble()

    def test_malformed_metadata_fields_fail_before_assembly(self):
        original = self.metadata.copy()
        for changes in ({"bytes": True}, {"offset": 0}, {"payloadBytes": -1}, {"offset": 2**63},
                        {"bytes": self.metadata["bytes"] + 1}, {"sha256": "A" * 64},
                        {"payloadSha256": []}, {"stubSha256": "abcd"}, {"unexpected": 1},
                        {"githubTokenIncluded": True}, {"apiKeyIncluded": "false"}):
            with self.subTest(changes=changes):
                self.metadata = dict(original, **changes)
                self.write_metadata()
                with self.assertRaises(ValueError):
                    self.assemble()
                self.assert_no_exe()

    def test_duplicate_missing_nonobject_or_oversized_metadata(self):
        for data in ('{"version":"9.8.7","version":"9.8.7"}', '{}', '[]', ' ' * (65536 + 1)):
            with self.subTest(data_length=len(data)):
                self.metadata_path.write_text(data, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.assemble()
                self.assert_no_exe()

    def test_invalid_versions_fail_before_network(self):
        versions = ("1.2", "v1.2.3", "1.2.3-rc1", "01.2.3", "1.2.3/../x", "1.2.3\n", "1.2.2147483648", "1.2.3.04", "1.2.3.4.5", "1.2.3.2147483648", "1.2.3.4\n", 123)
        with mock.patch.object(exe, "api_json") as api:
            for version in versions:
                with self.subTest(version=version), self.assertRaises(ValueError):
                    exe.get_draft(version, 123, "synthetic-token")
            api.assert_not_called()

    def test_invalid_release_ids_fail_before_network(self):
        with mock.patch.object(exe, "api_json") as api:
            for release_id in ("123", True, 0, -1, 1.5, 2**63):
                with self.subTest(release_id=release_id), self.assertRaises(ValueError):
                    exe.get_draft(VERSION, release_id, "synthetic-token")
            api.assert_not_called()

    def test_release_id_cli_rejects_shell_and_path_text(self):
        for value in ("1/../../", "+1", "1.0", "1;echo", "0", "-1", "001", "9223372036854775808"):
            with self.subTest(value=value), self.assertRaises(Exception):
                exe.release_id_argument(value)
        self.assertEqual(exe.release_id_argument("123"), 123)

    def test_cloud_uses_only_gh_token(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ignored-synthetic-value"}, clear=True):
            with mock.patch.object(exe, "get_draft") as draft:
                with self.assertRaisesRegex(ValueError, "GH_TOKEN is required"):
                    exe.cloud(VERSION, 123, self.work)
                draft.assert_not_called()

    def test_main_does_not_echo_header_error_with_token(self):
        output = io.StringIO()
        with mock.patch.object(exe, "cloud", side_effect=ValueError("Invalid header value: secret-test-value")):
            with contextlib.redirect_stderr(output), self.assertRaises(SystemExit):
                exe.main(["cloud", "--version", VERSION, "--release-id", "123", "--output-dir", str(self.work)])
        self.assertNotIn("secret-test-value", output.getvalue())

    def cloud_draft(self):
        return {"id": 123, "draft": True, "prerelease": False, "tag_name": "v" + VERSION,
                "assets": [{"name": "exe-build.json", "id": 1, "size": self.metadata_path.stat().st_size,
                            "state": "uploaded"},
                           {"name": "Cube-GPT.stub.exe", "id": 2, "size": len(self.stub_data), "state": "uploaded"}]}

    def test_full_cloud_flow_assembles_and_keeps_draft(self):
        release = self.cloud_draft()
        metadata_data = self.metadata_path.read_bytes()
        self.metadata_path.unlink()
        self.stub.unlink()
        uploaded = {"name": self.metadata["name"], "id": 789, "size": self.metadata["bytes"],
                    "state": "uploaded", "digest": "sha256:" + self.metadata["sha256"]}

        def download(asset, destination, maximum, token):
            self.assertEqual(token, "synthetic-token")
            self.assertLessEqual(asset["size"], maximum)
            Path(destination).write_bytes(metadata_data if asset["id"] == 1 else self.stub_data)

        def upload(path, release_id, metadata, token):
            self.assertEqual(Path(path).read_bytes(), self.expected)
            self.assertEqual(release_id, 123)
            self.assertEqual(metadata, self.metadata)
            return uploaded

        with mock.patch.dict(os.environ, {"GH_TOKEN": "synthetic-token"}, clear=True), \
                mock.patch.object(exe, "get_draft", return_value=release) as draft, \
                mock.patch.object(exe, "download_asset", side_effect=download), \
                mock.patch.object(exe, "upload_target", side_effect=upload) as post, \
                mock.patch.object(exe, "api_json", return_value=dict(release, assets=release["assets"] + [uploaded])), \
                contextlib.redirect_stdout(io.StringIO()):
            exe.cloud(VERSION, 123, self.work)
        self.assertEqual(draft.call_count, 2)
        self.assertEqual(post.call_count, 1)

    def test_wrong_zip_never_reaches_upload_in_cloud(self):
        release = self.cloud_draft()
        self.payload.write_bytes(b"X" + self.zip_data[1:])
        with mock.patch.dict(os.environ, {"GH_TOKEN": "synthetic-token"}, clear=True), \
                mock.patch.object(exe, "get_draft", return_value=release), \
                mock.patch.object(exe, "download_asset"), \
                mock.patch.object(exe, "upload_target") as upload:
            with self.assertRaisesRegex(ValueError, "ZIP SHA-256"):
                exe.cloud(VERSION, 123, self.work)
            upload.assert_not_called()

    def test_changed_draft_before_upload_prevents_upload(self):
        release = self.cloud_draft()
        changed = json.loads(json.dumps(release))
        changed["assets"][0]["id"] = 99
        with mock.patch.dict(os.environ, {"GH_TOKEN": "synthetic-token"}, clear=True), \
                mock.patch.object(exe, "get_draft", side_effect=[release, changed]), \
                mock.patch.object(exe, "download_asset"), \
                mock.patch.object(exe, "upload_target") as upload:
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                exe.cloud(VERSION, 123, self.work)
            upload.assert_not_called()

    def test_upload_only_uses_fixed_upload_host_and_asset_endpoint(self):
        target = self.assemble()
        uploaded = {"id": 789, "name": self.metadata["name"], "state": "uploaded",
                    "size": self.metadata["bytes"], "digest": "sha256:" + self.metadata["sha256"]}
        connection = mock.Mock()
        connection.getresponse.return_value = Response(201, json.dumps(uploaded).encode())
        with mock.patch.object(exe.http.client, "HTTPSConnection", return_value=connection) as make:
            self.assertEqual(exe.upload_target(target, 123, self.metadata, "synthetic-token"), uploaded)
        self.assertEqual(make.call_args.args, ("uploads.github.com",))
        connection.putrequest.assert_called_once_with(
            "POST", f"/repos/{exe.REPOSITORY}/releases/123/assets?name={self.metadata['name']}")
        connection.putheader.assert_any_call("Authorization", "Bearer synthetic-token")
        self.assertEqual(b"".join(call.args[0] for call in connection.send.call_args_list), self.expected)
        connection.close.assert_called_once()

    def test_upload_does_not_follow_redirect_or_accept_wrong_digest(self):
        target = self.assemble()
        wrong = {"id": 789, "name": self.metadata["name"], "state": "uploaded",
                 "size": self.metadata["bytes"], "digest": "sha256:" + "0" * 64}
        for response in (Response(302, location="https://attacker.example"), Response(201, json.dumps(wrong).encode())):
            with self.subTest(status=response.status):
                connection = mock.Mock()
                connection.getresponse.return_value = response
                with mock.patch.object(exe.http.client, "HTTPSConnection", return_value=connection) as make:
                    with self.assertRaises(ValueError):
                        exe.upload_target(target, 123, self.metadata, "synthetic-token")
                    self.assertEqual(make.call_count, 1)

    def test_damaged_exe_never_reaches_upload_connection(self):
        target = self.assemble()
        target.write_bytes(b"X" + self.expected[1:])
        with mock.patch.object(exe.http.client, "HTTPSConnection") as make:
            with self.assertRaisesRegex(ValueError, "EXE SHA-256"):
                exe.upload_target(target, 123, self.metadata, "synthetic-token")
            make.assert_not_called()


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.release = {"id": 123, "draft": True, "prerelease": False, "tag_name": "v" + VERSION,
                        "assets": [{"id": 44, "name": "Cube-GPT.stub.exe", "size": 10, "state": "uploaded"}]}

    def test_draft_version_and_release_identity_required(self):
        for changes in ({"draft": False}, {"id": 124}, {"tag_name": "v1.2.3"},
                        {"prerelease": True}, {"id": True}, {"assets": ["malformed"]}):
            with self.subTest(changes=changes), mock.patch.object(exe, "api_json", return_value=dict(self.release, **changes)):
                with self.assertRaises(ValueError):
                    exe.get_draft(VERSION, 123, "synthetic-token")

    def test_existing_exe_asset_refused(self):
        self.release["assets"].append({"name": f"Cube-GPT-{VERSION}-win-x64.exe"})
        with mock.patch.object(exe, "api_json", return_value=self.release):
            with self.assertRaisesRegex(ValueError, "never be overwritten"):
                exe.get_draft(VERSION, 123, "synthetic-token")

    def test_missing_duplicate_boolean_size_and_wrong_state_assets_refused(self):
        asset = self.release["assets"][0]
        for assets in ([], [asset, asset], [dict(asset, size=True)], [dict(asset, id=True)],
                       [dict(asset, size=0)], [dict(asset, size=11)], [dict(asset, state="new")]):
            with self.subTest(assets=assets), self.assertRaises(ValueError):
                exe.find_asset({"assets": assets}, "Cube-GPT.stub.exe", 10)


class Response:
    def __init__(self, status, data=b"", location=None):
        self.status = status
        self.data = io.BytesIO(data)
        self.location = location

    def read(self, count):
        return self.data.read(count)

    def getheader(self, name):
        return self.location if name == "Location" else None


class Connection:
    def __init__(self, response):
        self.response = response
        self.requests = []
        self.closed = False

    def request(self, method, route, headers):
        self.requests.append((method, route, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="CubeGPT-EXE-Network-Test-")
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / "stub.exe"
        self.asset = {"id": 456, "size": 4}

    def test_redirect_drops_credentials_before_cdn_request(self):
        connections = [Connection(Response(302, location="https://release-assets.githubusercontent.com/file?signature=fixture")),
                       Connection(Response(200, b"stub"))]
        with mock.patch.object(exe.http.client, "HTTPSConnection", side_effect=connections) as make:
            exe.download_asset(self.asset, self.target, 10, "synthetic-token")
        self.assertEqual(make.call_args_list[0].args, ("api.github.com",))
        self.assertEqual(make.call_args_list[1].args, ("release-assets.githubusercontent.com",))
        self.assertEqual(connections[0].requests[0][2]["Authorization"], "Bearer synthetic-token")
        self.assertEqual(connections[1].requests[0][2], {"User-Agent": exe.USER_AGENT})
        self.assertTrue(all(connection.closed for connection in connections))
        self.assertEqual(self.target.read_bytes(), b"stub")

    def test_unapproved_redirect_never_receives_request(self):
        urls = ("https://attacker.example/file", "http://release-assets.githubusercontent.com/file",
                "https://api.github.com/other", "https://release-assets.githubusercontent.com.evil.test/file",
                "https://user:pass@release-assets.githubusercontent.com/file",
                "https://release-assets.githubusercontent.com:444/file", "file:///tmp/stub", "/relative")
        for url in urls:
            with self.subTest(url=url):
                connection = Connection(Response(302, location=url))
                with mock.patch.object(exe.http.client, "HTTPSConnection", return_value=connection) as make:
                    with self.assertRaises(ValueError):
                        exe.download_asset(self.asset, self.target, 10, "synthetic-token")
                    self.assertEqual(make.call_count, 1)
                self.assertFalse(self.target.exists())

    def test_short_and_oversized_downloads_removed(self):
        for data in (b"abc", b"abcde", b"x" * 11):
            with self.subTest(length=len(data)):
                with mock.patch.object(exe.http.client, "HTTPSConnection", return_value=Connection(Response(200, data))):
                    with self.assertRaises(ValueError):
                        exe.download_asset(self.asset, self.target, 10, "synthetic-token")
                self.assertFalse(self.target.exists())

    def test_api_redirect_is_not_followed(self):
        connection = Connection(Response(302, location="https://attacker.example/file"))
        with mock.patch.object(exe.http.client, "HTTPSConnection", return_value=connection) as make:
            with self.assertRaisesRegex(ValueError, "HTTP 302"):
                exe.api_json(exe.API_PREFIX + "123", "synthetic-token")
            self.assertEqual(make.call_count, 1)


if __name__ == "__main__":
    unittest.main()
