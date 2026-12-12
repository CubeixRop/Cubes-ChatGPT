#!/usr/bin/env python3
"""Reuse published compressed vendor files; reconstruct a signed ZIP without recompression.

No dependencies outside Python 3.10+. CLI trust is pinned below; test fixtures use
the Python functions with their own keys and baseline hashes, never CLI overrides.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import struct
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

REPOSITORY = "CubeixRop/chatgpt-company-releases"  # Installed signed trust identity.
PUBLISH_REPOSITORY = "CubeixRop/Cubes-ChatGPT"  # Current GitHub location.
BASELINE_VERSION = "1.1.0"
BASELINE_BYTES = 1156323967
BASELINE_SHA256 = "6d3123b675a47a201badaab3722ae0e5ac44bf8f8089246f8e23be4873edcf7f"
ROOT = "ChatGPT-Company"
PUBLIC_KEY_XML = "<RSAKeyValue><Modulus>tp1BIftuo7/ljt89DVCEcFUKpZGqfBJDHp0XShFuyN9vREH75GxHQtZBqT9Y/jHAtLhxWgn8eB9JOF/IYBvF+sao2BB7den0DibepFj4RdIbVkjLSafw5t+Hob6rk2FHaM1TWhRxrq5Y6J6HMplxveLuAJPLAG2m9p5HI2QIDGdAkIu4sdYJgesQX7/OjL/awi/m9u6xrmxa3cnfstgJPo+JzHG0JuM0hHrVOEItPQqUvGCPsmOUqELR0jCzvqUlrS0aAZwDFvX2gYByR32y83jYt/U+2uyh+b3UJIV4NcE5TTi4qN0sczH08GT769J0wq/upLgx02zU+dAcGZNvSg+S9PtcKb1lmL7q8lU3k87Rh3BUyXEh8cxrtpkW1qeNYFiS5k7YoRVb3niWaVyGKzfVXHWs17LgiKd0Xwwul4Ek6I87DYGskgys4OY/3yCX8Z5NKyT2ywaHJqDmPnLTpWGm8Bvcx9d3kNHcnGSb0H3wEgKywbnMede/VVWgC/xifj3vmEQnFti6MuQ0SF2PUjeliOu+ydVjWMwykBz++haDZpOHiLy48TNPHltO/ZDlE7LdwpTjq5yrdwBSbuWhNwVIB+tuzLp7mpwWG4UCTlSAOQj9yvFfaun6Ui2DTBmO7CmHu7pWCVQSh3n4zay73Auy+pGHiGce8HkzuGEVZ5U=</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>"
MAX_ZIP_BYTES = 2 * 1024**3
MAX_PATCH_BYTES = 16 * 1024**2
MAX_METADATA_BYTES = 8 * 1024**2
CHUNK = 4 * 1024**2
ALLOWED_DOWNLOAD_HOSTS = {
    "github.com", "api.github.com", "release-assets.githubusercontent.com",
    "objects.githubusercontent.com", "github-releases.githubusercontent.com",
}
GENERATED_ASSETS = ("roots.patch.zip", "central-directory.bin", "recipe.json")
REVIEWED_ROOT_ADDITIONS = frozenset({
    "Company-ProfileRepair.ps1", "Repair-InstalledChatGPT.ps1", "START-REPAIRED-CHATGPT.cmd",
})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version_tuple(value):
    require(isinstance(value, str) and re.fullmatch(r"(0|[1-9][0-9]{0,8})(?:\.(0|[1-9][0-9]{0,8})){2,3}", value),
            "Version must be x.y.z or x.y.z.w without prefixes, suffixes or leading zeros")
    parts = value.split(".")
    require(all(len(x) <= 9 and int(x) <= 999999999 for x in parts), "Version component is too large")
    # Normalize a missing revision to zero, so 1.1.7 and 1.1.7.0 are equal
    # and a revision release remains older than the next patch.
    result = tuple(int(x) for x in parts)
    return result + (0,) * (4 - len(result))


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def duplicate_free_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON property")
        result[key] = value
    return result


def read_json(path, limit=MAX_METADATA_BYTES):
    require(Path(path).stat().st_size <= limit, "Metadata file exceeds its size limit")
    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=duplicate_free_object)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, separators=(",", ":"), ensure_ascii=True), encoding="utf-8")


def verify_signed_manifest(path, version, repository=REPOSITORY, public_xml=PUBLIC_KEY_XML):
    envelope = read_json(path, 65536)
    require(set(envelope) == {"schema", "payload", "signature"} and envelope["schema"] == 1,
            "Unsupported signed manifest envelope")
    payload_bytes = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signature"], validate=True)
    root = ET.fromstring(public_xml)
    require(root.tag == "RSAKeyValue" and {x.tag for x in root} == {"Modulus", "Exponent"}, "Invalid pinned public key")
    modulus = int.from_bytes(base64.b64decode(root.findtext("Modulus"), validate=True), "big")
    exponent = int.from_bytes(base64.b64decode(root.findtext("Exponent"), validate=True), "big")
    key_bytes = (modulus.bit_length() + 7) // 8
    require(len(signature) == key_bytes and int.from_bytes(signature, "big") < modulus, "Invalid RSA signature length/value")
    # EMSA-PKCS1-v1_5 encoding with the SHA-256 DigestInfo prefix (RFC 8017).
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(payload_bytes).digest()
    expected = b"\x00\x01" + b"\xff" * (key_bytes - len(digest_info) - 3) + b"\x00" + digest_info
    actual = pow(int.from_bytes(signature, "big"), exponent, modulus).to_bytes(key_bytes, "big")
    require(actual == expected, "Release manifest signature verification failed")
    payload = json.loads(payload_bytes.decode("utf-8"), object_pairs_hook=duplicate_free_object)
    expected_fields = {"schema", "version", "repository", "tag", "asset", "sha256", "bytes", "rootFolder", "minUpdaterVersion"}
    require(set(payload) == expected_fields and payload["schema"] == 1, "Unexpected signed payload fields")
    version_tuple(version)
    require(payload["version"] == version and payload["repository"] == repository and payload["tag"] == "v" + version,
            "Signed release version/repository/tag mismatch")
    require(payload["asset"] == f"ChatGPT-Company-{version}-win-x64.zip" and payload["rootFolder"] == ROOT,
            "Unexpected signed release asset/root folder")
    require(type(payload["minUpdaterVersion"]) is int and payload["minUpdaterVersion"] == 1,
            "Unsupported updater version")
    require(type(payload["bytes"]) is int and 0 < payload["bytes"] <= MAX_ZIP_BYTES,
            "Signed ZIP size exceeds bounds")
    require(re.fullmatch(r"[0-9a-f]{64}", payload["sha256"]), "Invalid signed SHA-256")
    return payload


def check_file(path, sha256, size, label):
    require(Path(path).stat().st_size == size, label + " size mismatch")
    require(sha256_file(path) == sha256, label + " SHA-256 mismatch")


def safe_entry_name(name):
    require(isinstance(name, str) and "\\" not in name and ":" not in name and not name.endswith("/"),
            "Only regular forward-slash ZIP file paths are supported")
    parts = name.split("/")
    require(parts[0] == ROOT and all(part not in ("", ".", "..") for part in parts), "Unsafe ZIP entry path")
    require(len(parts) >= 2, "Missing ZIP entry filename")
    return parts


def zip_records(path):
    """Read raw central entries and exact local record spans, rejecting descriptors/ZIP64.

    The production archive has 20,382 entries, no extras/descriptors/ZIP64. Keeping
    these bounds explicit is safer than guessing record offsets for unknown ZIPs.
    """
    records = []
    with zipfile.ZipFile(path) as archive, open(path, "rb") as stream:
        infos = archive.infolist()
        require(0 < len(infos) <= 65535 and not archive.comment, "ZIP64/empty/commented archives are unsupported")
        central_offset = archive.start_dir
        require(central_offset < 0xFFFFFFFF, "ZIP64 central offset is unsupported")
        stream.seek(central_offset)
        central_by_name = {}
        for info in infos:
            safe_entry_name(info.filename)
            require(info.flag_bits in (0, 0x800), "Encrypted ZIPs and data descriptors are unsupported")
            require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "Unsupported ZIP compression")
            require(info.filename.casefold() not in central_by_name, "Duplicate ZIP entry")
            require(max(info.file_size, info.compress_size, info.header_offset) < 0xFFFFFFFF, "ZIP64 entry is unsupported")
            require((info.external_attr >> 16) & 0xF000 != 0xA000, "ZIP symbolic links are unsupported")
            header = stream.read(46)
            require(len(header) == 46 and header[:4] == b"PK\x01\x02", "Malformed central directory")
            name_len, extra_len, comment_len = struct.unpack_from("<HHH", header, 28)
            require(extra_len == 0 and comment_len == 0, "Extra fields/comments are unsupported by this bounded builder")
            name = stream.read(name_len)
            require(name.decode("utf-8" if info.flag_bits & 0x800 else "cp437") == info.filename,
                    "Central directory name mismatch")
            central_by_name[info.filename.casefold()] = (header + name, info)
        footer = stream.read()
        require(len(footer) == 22 and footer[:4] == b"PK\x05\x06", "Malformed ZIP footer")
        physical = sorted(infos, key=lambda info: info.header_offset)
        require(physical[0].header_offset == 0, "Prefixed ZIP files are unsupported")
        for index, info in enumerate(physical):
            end = physical[index + 1].header_offset if index + 1 < len(physical) else central_offset
            stream.seek(info.header_offset)
            local = stream.read(30)
            require(len(local) == 30 and local[:4] == b"PK\x03\x04", "Malformed local ZIP header")
            local_name_len, local_extra_len = struct.unpack_from("<HH", local, 26)
            require(local_extra_len == 0, "Local ZIP extra fields are unsupported")
            require(end - info.header_offset == 30 + local_name_len + info.compress_size, "Unexpected bytes between ZIP records")
            raw_central, _ = central_by_name[info.filename.casefold()]
            records.append({"name": info.filename, "offset": info.header_offset,
                            "bytes": end - info.header_offset, "central": raw_central})
    return records


def copy_span(source, target, offset, size):
    source.seek(offset)
    remaining = size
    while remaining:
        data = source.read(min(CHUNK, remaining))
        require(bool(data), "Unexpected end of source ZIP")
        target.write(data)
        remaining -= len(data)


def vendor_map(manifest):
    require(manifest.get("schema") == 1 and manifest.get("package") == ROOT, "Unsupported package manifest")
    require(isinstance(manifest.get("files"), list), "Missing package manifest files")
    result = {}
    for record in manifest["files"]:
        name = record.get("path", "")
        safe_entry_name(ROOT + "/" + name)
        if name.startswith(("app/", "primary-runtime/")):
            require(name not in result, "Duplicate vendor manifest path")
            result[name] = (record.get("bytes"), record.get("sha256"))
    return result


def prepare(baseline, root_files, version, output_dir, repository=REPOSITORY,
            baseline_sha=BASELINE_SHA256, baseline_size=BASELINE_BYTES):
    require(version_tuple(version) > version_tuple(BASELINE_VERSION), "Target version must be newer than the baseline")
    require(repository == REPOSITORY, "Repository is pinned")
    baseline, root_files, output_dir = Path(baseline), Path(root_files), Path(output_dir)
    require(not output_dir.exists(), "Output directory already exists; use a new directory")
    check_file(baseline, baseline_sha, baseline_size, "Baseline ZIP")
    baseline_records = zip_records(baseline)
    roots = [r for r in baseline_records if len(safe_entry_name(r["name"])) == 2]
    vendors = [r for r in baseline_records if len(safe_entry_name(r["name"])) > 2]
    require(all(safe_entry_name(r["name"])[1] in ("app", "primary-runtime") for r in vendors),
            "Baseline contains unexpected non-root content")
    expected_roots = {r["name"].split("/")[1] for r in roots}
    actual_roots = {p.name for p in root_files.iterdir() if p.is_file()}
    require(expected_roots <= actual_roots and actual_roots - expected_roots <= REVIEWED_ROOT_ADDITIONS,
            "Generated root file set must preserve the baseline and use only reviewed additions")
    expected_roots = actual_roots
    settings = read_json(root_files / "update-settings.json")
    require(settings.get("schema") == 1 and settings.get("repository") == repository and settings.get("version") == version,
            "Root updater settings mismatch")
    new_manifest = read_json(root_files / "PACKAGE-MANIFEST.json")
    require(new_manifest.get("version") == version, "New package manifest version mismatch")
    with zipfile.ZipFile(baseline) as archive:
        old_manifest = json.loads(archive.read(ROOT + "/PACKAGE-MANIFEST.json"))
        old_public = archive.read(ROOT + "/release-public-key.xml")
    require((root_files / "release-public-key.xml").read_bytes() == old_public, "Public signing key changed")
    require(vendor_map(new_manifest) == vendor_map(old_manifest), "Vendor file manifest changed; raw reuse is forbidden")
    # Verify fresh manifest hashes for every generated root except the self-excluded manifest.
    manifest_roots = {r["path"]: r for r in new_manifest["files"] if "/" not in r["path"]}
    require(set(manifest_roots) == expected_roots - {"PACKAGE-MANIFEST.json"}, "Root package manifest entries mismatch")
    for name, record in manifest_roots.items():
        check_file(root_files / name, record["sha256"], record["bytes"], "Root file " + name)
    output_dir.mkdir(parents=True)
    patch = output_dir / "roots.patch.zip"
    with zipfile.ZipFile(patch, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=False) as archive:
        for name in sorted(expected_roots):
            info = zipfile.ZipInfo(ROOT + "/" + name, (2026, 12, 8, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (root_files / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    require(patch.stat().st_size <= MAX_PATCH_BYTES, "Root patch exceeds size limit")
    patch_records = zip_records(patch)
    all_records = [("baseline", r) for r in vendors] + [("patch", r) for r in patch_records]
    segments = []
    central = bytearray()
    offset = 0
    for source, record in all_records:
        header = bytearray(record["central"])
        struct.pack_into("<I", header, 42, offset)
        central.extend(header)
        if segments and segments[-1]["source"] == source and segments[-1]["offset"] + segments[-1]["bytes"] == record["offset"]:
            segments[-1]["bytes"] += record["bytes"]
        else:
            segments.append({"source": source, "offset": record["offset"], "bytes": record["bytes"]})
        offset += record["bytes"]
    footer = struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, len(all_records), len(all_records), len(central), offset, 0)
    central.extend(footer)
    central_path = output_dir / "central-directory.bin"
    central_path.write_bytes(central)
    target = output_dir / f"ChatGPT-Company-{version}-win-x64.zip"
    with open(baseline, "rb") as original, open(patch, "rb") as updated, open(target, "xb") as output:
        for segment in segments:
            copy_span(original if segment["source"] == "baseline" else updated, output, segment["offset"], segment["bytes"])
        output.write(central)
    recipe = {
        "schema": 1, "repository": repository, "version": version,
        "baseline": {"version": BASELINE_VERSION, "bytes": baseline_size, "sha256": baseline_sha},
        "patch": {"bytes": patch.stat().st_size, "sha256": sha256_file(patch)},
        "central": {"bytes": len(central), "sha256": hashlib.sha256(central).hexdigest()},
        "target": {"asset": target.name, "bytes": target.stat().st_size, "sha256": sha256_file(target)},
        "segments": segments,
    }
    require(recipe["target"]["bytes"] <= MAX_ZIP_BYTES, "Target ZIP exceeds bounds")
    write_json(output_dir / "recipe.json", recipe)
    print(json.dumps({"target": str(target), "bytes": recipe["target"]["bytes"], "sha256": recipe["target"]["sha256"],
                      "uploadPatchBytes": patch.stat().st_size + len(central), "segments": len(segments)}))
    return recipe


def assemble(baseline, patch_dir, manifest_path, version, output_path, repository=REPOSITORY,
             baseline_sha=BASELINE_SHA256, baseline_size=BASELINE_BYTES, public_xml=PUBLIC_KEY_XML):
    payload = verify_signed_manifest(manifest_path, version, repository, public_xml)
    recipe = read_json(Path(patch_dir) / "recipe.json")
    require(set(recipe) == {"schema", "repository", "version", "baseline", "patch", "central", "target", "segments"}, "Unexpected recipe fields")
    require(recipe["schema"] == 1 and recipe["repository"] == repository and recipe["version"] == version, "Recipe release mismatch")
    require(recipe["baseline"] == {"version": BASELINE_VERSION, "bytes": baseline_size, "sha256": baseline_sha}, "Recipe baseline differs from pinned release")
    require(recipe["target"] == {"asset": payload["asset"], "bytes": payload["bytes"], "sha256": payload["sha256"]}, "Recipe target differs from signed manifest")
    patch_dir, output_path = Path(patch_dir), Path(output_path)
    require(not output_path.exists(), "Target ZIP already exists")
    require(0 < recipe["patch"]["bytes"] <= MAX_PATCH_BYTES and 0 < recipe["central"]["bytes"] <= MAX_METADATA_BYTES, "Patch metadata exceeds bounds")
    check_file(baseline, baseline_sha, baseline_size, "Baseline ZIP")
    patch = patch_dir / "roots.patch.zip"
    central = patch_dir / "central-directory.bin"
    check_file(patch, recipe["patch"]["sha256"], recipe["patch"]["bytes"], "Root patch")
    check_file(central, recipe["central"]["sha256"], recipe["central"]["bytes"], "Central directory")
    require(isinstance(recipe["segments"], list) and 0 < len(recipe["segments"]) <= 1000, "Invalid segment count")
    total = recipe["central"]["bytes"]
    previous_ends = {"baseline": 0, "patch": 0}
    for segment in recipe["segments"]:
        require(set(segment) == {"source", "offset", "bytes"} and segment["source"] in previous_ends, "Invalid source segment")
        require(type(segment["offset"]) is int and type(segment["bytes"]) is int and segment["offset"] >= 0 and segment["bytes"] > 0,
                "Invalid segment bounds")
        limit = baseline_size if segment["source"] == "baseline" else recipe["patch"]["bytes"]
        require(segment["offset"] >= previous_ends[segment["source"]] and segment["offset"] + segment["bytes"] <= limit,
                "Segment is out of bounds or overlaps an earlier source segment")
        previous_ends[segment["source"]] = segment["offset"] + segment["bytes"]
        total += segment["bytes"]
    require(total == payload["bytes"], "Assembled size differs from signed manifest")
    temporary = output_path.with_suffix(output_path.suffix + ".partial")
    require(not temporary.exists(), "Partial output already exists")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(baseline, "rb") as original, open(patch, "rb") as updated, open(temporary, "xb") as output:
            for segment in recipe["segments"]:
                copy_span(original if segment["source"] == "baseline" else updated, output, segment["offset"], segment["bytes"])
            with open(central, "rb") as stream:
                shutil.copyfileobj(stream, output, CHUNK)
        check_file(temporary, payload["sha256"], payload["bytes"], "Reconstructed signed ZIP")
        zip_records(temporary)
        os.replace(temporary, output_path)
    finally:
        if temporary.exists():
            temporary.unlink()
    print("Verified reconstructed ZIP: " + payload["asset"])
    return payload


def validate_download_url(url):
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname in ALLOWED_DOWNLOAD_HOSTS and parsed.port in (None, 443)
            and not parsed.username and not parsed.password, "Download URL is outside the GitHub allowlist")


class SafeGitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        validate_download_url(newurl)
        redirected = super().redirect_request(request, fp, code, msg, headers, newurl)
        if redirected is not None:
            # Asset redirects must never receive the API authorization header.
            redirected.remove_header("Authorization")
        return redirected


def github_json(url, token):
    require(url.startswith("https://api.github.com/repos/" + PUBLISH_REPOSITORY + "/"), "Unexpected GitHub API URL")
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json", "User-Agent": "Company-Raw-Zip-Assembler/1", "X-GitHub-Api-Version": "2022-11-28"})
    opener = urllib.request.build_opener(SafeGitHubRedirect)
    with opener.open(request, timeout=60) as response:
        data = response.read(MAX_METADATA_BYTES + 1)
    require(len(data) <= MAX_METADATA_BYTES, "GitHub API response exceeds bounds")
    return json.loads(data, object_pairs_hook=duplicate_free_object)


def download(url, destination, maximum, token=None, exact=None):
    validate_download_url(url)
    headers = {"User-Agent": "Company-Raw-Zip-Assembler/1"}
    if token:
        require(url.startswith("https://api.github.com/repos/" + PUBLISH_REPOSITORY + "/releases/assets/"), "Credentials may only go to the pinned asset API")
        headers.update({"Authorization": "Bearer " + token, "Accept": "application/octet-stream", "X-GitHub-Api-Version": "2022-11-28"})
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(SafeGitHubRedirect)
    size = 0
    with opener.open(request, timeout=90) as response, open(destination, "xb") as output:
        validate_download_url(response.url)
        while True:
            block = response.read(CHUNK)
            if not block:
                break
            size += len(block)
            require(size <= maximum, "Download exceeds its size limit")
            output.write(block)
    require(size > 0 and (exact is None or size == exact), "Download length mismatch")


def get_draft(version, token, release_id):
    version_tuple(version)
    require(version_tuple(version) > version_tuple(BASELINE_VERSION), "Target version must be newer than baseline")
    require(type(release_id) is int and release_id > 0, "A positive numeric draft release ID is required")
    # Drafts can be untagged internally; tags/<tag> may return 404 for a valid draft.
    release = github_json(f"https://api.github.com/repos/{PUBLISH_REPOSITORY}/releases/{release_id}", token)
    require(release.get("id") == release_id, "Draft release ID mismatch")
    require(release.get("draft") is True and release.get("tag_name") == "v" + version and release.get("prerelease") is False,
            "Target must be an existing ordinary draft release with the exact version tag")
    require(release.get("html_url", "").startswith("https://github.com/" + PUBLISH_REPOSITORY + "/releases/"), "Unexpected release repository")
    require(not any(a.get("name") == f"ChatGPT-Company-{version}-win-x64.zip" for a in release.get("assets", [])),
            "Target ZIP asset already exists; it will never be overwritten")
    return release


def upload_target(path, version, release_id, payload, token):
    """Stream to the exact release ID. Credentials stay in memory, never argv/logs."""
    require(Path(path).name == payload["asset"], "Unexpected target upload filename")
    connection = http.client.HTTPSConnection("uploads.github.com", timeout=120)
    route = f"/repos/{PUBLISH_REPOSITORY}/releases/{release_id}/assets?name=" + urllib.parse.quote(payload["asset"], safe="")
    try:
        connection.putrequest("POST", route)
        connection.putheader("Authorization", "Bearer " + token)
        connection.putheader("Accept", "application/vnd.github+json")
        connection.putheader("X-GitHub-Api-Version", "2022-11-28")
        connection.putheader("User-Agent", "Company-Raw-Zip-Assembler/1")
        connection.putheader("Content-Type", "application/zip")
        connection.putheader("Content-Length", str(payload["bytes"]))
        connection.endheaders()
        with open(path, "rb") as stream:
            for block in iter(lambda: stream.read(CHUNK), b""):
                connection.send(block)
        response = connection.getresponse()
        data = response.read(MAX_METADATA_BYTES + 1)
        require(response.status == 201 and len(data) <= MAX_METADATA_BYTES, f"Target ZIP upload failed: HTTP {response.status}")
        asset = json.loads(data, object_pairs_hook=duplicate_free_object)
        require(asset.get("name") == payload["asset"] and asset.get("state") == "uploaded"
                and asset.get("size") == payload["bytes"] and asset.get("digest") == "sha256:" + payload["sha256"],
                "Uploaded ZIP state/size/GitHub SHA-256 digest mismatch")
        return asset
    finally:
        connection.close()


def cloud(version, release_id, output_dir):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    require(bool(token), "GH_TOKEN or GITHUB_TOKEN is required for the draft assets")
    release = get_draft(version, token, release_id)
    output_dir = Path(output_dir)
    require(not output_dir.exists(), "Cloud output directory already exists")
    output_dir.mkdir(parents=True)
    needed = {"company-update.json": 65536, "recipe.json": MAX_METADATA_BYTES,
              "roots.patch.zip": MAX_PATCH_BYTES, "central-directory.bin": MAX_METADATA_BYTES}
    assets = release.get("assets", [])
    for name, maximum in needed.items():
        matching = [asset for asset in assets if asset.get("name") == name]
        require(len(matching) == 1 and 0 < matching[0].get("size", 0) <= maximum, "Draft asset missing, duplicate or too large: " + name)
        asset = matching[0]
        require(isinstance(asset.get("id"), int), "Invalid GitHub asset identifier")
        download(f"https://api.github.com/repos/{PUBLISH_REPOSITORY}/releases/assets/{asset['id']}", output_dir / name,
                 maximum, token=token, exact=asset["size"])
    payload = verify_signed_manifest(output_dir / "company-update.json", version)
    baseline = output_dir / "baseline.zip"
    baseline_url = f"https://github.com/{PUBLISH_REPOSITORY}/releases/download/v{BASELINE_VERSION}/ChatGPT-Company-{BASELINE_VERSION}-win-x64.zip"
    print("Downloading the pinned public baseline on the GitHub runner.")
    download(baseline_url, baseline, BASELINE_BYTES, exact=BASELINE_BYTES)
    target = output_dir / payload["asset"]
    assemble(baseline, output_dir, output_dir / "company-update.json", version, target)
    latest = get_draft(version, token, release_id)
    require(latest["id"] == release["id"], "Draft release changed during assembly")
    print("Uploading the verified ZIP to the existing draft; this command cannot publish releases.")
    uploaded = upload_target(target, version, release_id, payload, token)
    latest = github_json(f"https://api.github.com/repos/{PUBLISH_REPOSITORY}/releases/{release_id}", token)
    require(latest.get("draft") is True, "Release was externally published during upload; workflow never publishes")
    target_assets = [a for a in latest.get("assets", []) if a.get("name") == payload["asset"]]
    require(len(target_assets) == 1 and target_assets[0].get("id") == uploaded.get("id")
            and target_assets[0].get("state") == "uploaded" and target_assets[0].get("size") == payload["bytes"]
            and target_assets[0].get("digest") == "sha256:" + payload["sha256"], "Uploaded ZIP read-back state/size/GitHub SHA-256 mismatch")
    print("Signed ZIP uploaded successfully. The release remains a draft for publisher review.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Produce a target ZIP and small raw-reuse patch assets locally")
    prep.add_argument("--baseline", required=True, type=Path)
    prep.add_argument("--root-files", required=True, type=Path)
    prep.add_argument("--version", required=True)
    prep.add_argument("--output-dir", required=True, type=Path)
    asm = commands.add_parser("assemble", help="Verify signed manifest and reconstruct without recompression")
    asm.add_argument("--baseline", required=True, type=Path)
    asm.add_argument("--patch-dir", required=True, type=Path)
    asm.add_argument("--manifest", required=True, type=Path)
    asm.add_argument("--version", required=True)
    asm.add_argument("--output", required=True, type=Path)
    online = commands.add_parser("cloud", help="Download draft patches and public baseline, assemble, upload to draft only")
    online.add_argument("--version", required=True)
    online.add_argument("--release-id", required=True, type=int)
    online.add_argument("--output-dir", required=True, type=Path)
    arguments = parser.parse_args()
    if arguments.command == "prepare":
        prepare(arguments.baseline, arguments.root_files, arguments.version, arguments.output_dir)
    elif arguments.command == "assemble":
        assemble(arguments.baseline, arguments.patch_dir, arguments.manifest, arguments.version, arguments.output)
    else:
        cloud(arguments.version, arguments.release_id, arguments.output_dir)


if __name__ == "__main__":
    main()
