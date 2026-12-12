#!/usr/bin/env python3
"""Reconstruct the reviewed Cube-GPT EXE and upload it to an existing draft only.

Python 3.10+ standard library only. The ZIP must already have been reconstructed
by raw_zip_release.py. Publishing and replacing existing assets are unsupported.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import struct
import urllib.parse

REPOSITORY = "CubeixRop/Cubes-ChatGPT"
API_PREFIX = f"/repos/{REPOSITORY}/releases/"
USER_AGENT = "Cube-GPT-EXE-Assembler/1"
MAX_METADATA_BYTES = 64 * 1024
MAX_API_BYTES = 8 * 1024**2
MAX_STUB_BYTES = 16 * 1024**2
MAX_PAYLOAD_BYTES = 2 * 1024**3
CHUNK = 4 * 1024**2
FOOTER = struct.Struct("<8sqqq")
DOWNLOAD_HOSTS = frozenset({
    "release-assets.githubusercontent.com", "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
})
REQUIRED_FIELDS = frozenset({
    "name", "version", "bytes", "sha256", "payloadBytes", "payloadSha256",
    "offset", "stubSha256",
})
OPTIONAL_FIELDS = frozenset({
    "manifestSha256", "apiKeyIncluded", "githubTokenIncluded", "authenticodeSigned",
})


class AssemblyError(ValueError):
    """A static, safe-to-display validation failure."""


def require(condition, message):
    if not condition:
        raise AssemblyError(message)


def validate_version(value):
    require(isinstance(value, str) and re.fullmatch(
        r"(0|[1-9][0-9]{0,8})(?:\.(0|[1-9][0-9]{0,8})){2,3}", value
    ), "Version must be x.y.z or x.y.z.w without prefixes, suffixes or leading zeros")
    require(all(len(part) <= 9 and int(part) <= 999999999 for part in value.split(".")),
            "Version component is too large")
    return value


def validate_release_id(value):
    require(type(value) is int and 0 < value < 2**63,
            "A positive numeric draft release ID is required")
    return value


def release_id_argument(value):
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value):
        raise argparse.ArgumentTypeError("Release ID must contain positive decimal digits only")
    try:
        return validate_release_id(int(value))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON property")
        result[key] = value
    return result


def json_object(data):
    value = json.loads(data, object_pairs_hook=unique_object)
    require(isinstance(value, dict), "Expected a JSON object")
    return value


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def check_file(path, size, digest, label):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), label + " must be a regular file")
    require(path.stat().st_size == size, label + " size mismatch")
    require(sha256_file(path) == digest, label + " SHA-256 mismatch")


def read_metadata(path, version):
    validate_version(version)
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "EXE metadata must be a regular file")
    with path.open("rb") as stream:
        data = stream.read(MAX_METADATA_BYTES + 1)
    require(len(data) <= MAX_METADATA_BYTES, "EXE metadata exceeds 64 KiB")
    metadata = json_object(data)
    require(REQUIRED_FIELDS <= metadata.keys()
            and metadata.keys() <= REQUIRED_FIELDS | OPTIONAL_FIELDS, "Unexpected EXE metadata fields")
    require(metadata["version"] == version and metadata["name"] == f"Cube-GPT-{version}-win-x64.exe",
            "EXE metadata filename/version mismatch")
    for name, maximum in (("offset", MAX_STUB_BYTES), ("payloadBytes", MAX_PAYLOAD_BYTES),
                          ("bytes", MAX_STUB_BYTES + MAX_PAYLOAD_BYTES + FOOTER.size)):
        require(type(metadata[name]) is int and 0 < metadata[name] <= maximum,
                "Invalid EXE metadata size: " + name)
    require(metadata["bytes"] == metadata["offset"] + metadata["payloadBytes"] + FOOTER.size,
            "EXE metadata total size mismatch")
    for name in ("sha256", "payloadSha256", "stubSha256", "manifestSha256"):
        if name in metadata:
            require(isinstance(metadata[name], str) and re.fullmatch(r"[0-9a-f]{64}", metadata[name]),
                    "Invalid EXE metadata SHA-256: " + name)
    for name in ("apiKeyIncluded", "githubTokenIncluded", "authenticodeSigned"):
        if name in metadata:
            require(metadata[name] is False, "Unexpected EXE metadata flag: " + name)
    return metadata


def assemble(stub_path, payload_path, metadata_path, version, output_dir):
    """Verify both inputs and reconstruct the exact locally reviewed EXE bytes."""
    metadata = read_metadata(metadata_path, version)
    check_file(stub_path, metadata["offset"], metadata["stubSha256"], "Launcher stub")
    check_file(payload_path, metadata["payloadBytes"], metadata["payloadSha256"], "Payload ZIP")
    output_dir = Path(output_dir)
    require(output_dir.is_dir() and not output_dir.is_symlink(), "Output directory must already exist")
    target = output_dir / metadata["name"]
    # Exclusive creation also protects existing files and dangling symlinks.
    created = False
    try:
        with target.open("xb") as output:
            created = True
            digest = hashlib.sha256()
            size = 0
            for path in (stub_path, payload_path):
                with Path(path).open("rb") as source:
                    for block in iter(lambda: source.read(CHUNK), b""):
                        output.write(block)
                        digest.update(block)
                        size += len(block)
            footer = FOOTER.pack(b"CUBEGPT1", metadata["offset"], metadata["payloadBytes"], 0)
            output.write(footer)
            digest.update(footer)
            size += len(footer)
        require(size == metadata["bytes"] and target.stat().st_size == size, "Assembled EXE size mismatch")
        require(digest.hexdigest() == metadata["sha256"], "Assembled EXE SHA-256 mismatch")
    except BaseException:
        if created:
            target.unlink(missing_ok=True)
        raise
    return target


def api_headers(token, accept="application/vnd.github+json"):
    require(isinstance(token, str) and token.strip(), "GH_TOKEN is required for draft assets")
    return {"Authorization": "Bearer " + token, "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": USER_AGENT}


def api_json(route, token):
    require(route.startswith(API_PREFIX) and "?" not in route and "#" not in route,
            "Unexpected GitHub API route")
    connection = http.client.HTTPSConnection("api.github.com", timeout=90)
    try:
        connection.request("GET", route, headers=api_headers(token))
        response = connection.getresponse()
        require(response.status == 200, f"GitHub API request failed: HTTP {response.status}")
        data = response.read(MAX_API_BYTES + 1)
        require(len(data) <= MAX_API_BYTES, "GitHub API response exceeds bounds")
        return json_object(data)
    finally:
        connection.close()


def get_draft(version, release_id, token):
    validate_version(version)
    validate_release_id(release_id)
    release = api_json(API_PREFIX + str(release_id), token)
    require(type(release.get("id")) is int and release["id"] == release_id, "Draft release ID mismatch")
    require(release.get("draft") is True and release.get("prerelease") is False
            and release.get("tag_name") == "v" + version, "Expected an ordinary draft with the exact version tag")
    require(isinstance(release.get("assets"), list), "Missing draft assets")
    require(all(isinstance(a, dict) for a in release["assets"]), "Invalid draft asset list")
    require(not any(a.get("name") == f"Cube-GPT-{version}-win-x64.exe" for a in release["assets"]),
            "Target EXE asset already exists; it will never be overwritten")
    return release


def find_asset(release, name, maximum):
    matches = [asset for asset in release["assets"] if isinstance(asset, dict) and asset.get("name") == name]
    require(len(matches) == 1, "Draft asset missing or duplicate: " + name)
    asset = matches[0]
    require(type(asset.get("id")) is int and 0 < asset["id"] < 2**63, "Invalid asset identifier")
    require(type(asset.get("size")) is int and 0 < asset["size"] <= maximum,
            "Draft asset is empty or too large: " + name)
    require(asset.get("state") == "uploaded", "Draft asset is not uploaded: " + name)
    return asset


def anonymous_download_target(url):
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname in DOWNLOAD_HOSTS
            and parsed.port in (None, 443) and parsed.username is None and parsed.password is None
            and not parsed.fragment, "Unapproved asset redirect host")
    return parsed.hostname, urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))


def download_asset(asset, destination, maximum, token):
    """Authenticate only to the pinned API; all approved CDN hops are anonymous."""
    validate_release_id(asset["id"])
    require(type(asset["size"]) is int and 0 < asset["size"] <= maximum, "Invalid asset size")
    host = "api.github.com"
    route = API_PREFIX + f"assets/{asset['id']}"
    headers = api_headers(token, "application/octet-stream")
    destination = Path(destination)
    created = False
    try:
        for hop in range(6):
            connection = http.client.HTTPSConnection(host, timeout=90)
            try:
                connection.request("GET", route, headers=headers)
                response = connection.getresponse()
                if response.status in (301, 302, 303, 307, 308):
                    require(hop < 5, "Too many asset redirects")
                    location = response.getheader("Location")
                    require(isinstance(location, str) and location, "Missing asset redirect location")
                    host, route = anonymous_download_target(location)
                    headers = {"User-Agent": USER_AGENT}
                    continue
                require(response.status == 200, f"Asset download failed: HTTP {response.status}")
                size = 0
                with destination.open("xb") as output:
                    created = True
                    while True:
                        block = response.read(min(CHUNK, maximum - size + 1))
                        if not block:
                            break
                        size += len(block)
                        require(size <= maximum and size <= asset["size"], "Asset download exceeds its size limit")
                        output.write(block)
                require(size == asset["size"], "Asset download length mismatch")
                return
            finally:
                connection.close()
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise


def validate_uploaded_asset(asset, metadata):
    require(type(asset.get("id")) is int and asset["id"] > 0
            and asset.get("name") == metadata["name"] and asset.get("state") == "uploaded"
            and type(asset.get("size")) is int and asset["size"] == metadata["bytes"]
            and asset.get("digest") == "sha256:" + metadata["sha256"],
            "Uploaded EXE state/size/GitHub SHA-256 digest mismatch")


def upload_target(path, release_id, metadata, token):
    validate_release_id(release_id)
    require(Path(path).name == metadata["name"], "Unexpected EXE upload filename")
    check_file(path, metadata["bytes"], metadata["sha256"], "Assembled EXE")
    connection = http.client.HTTPSConnection("uploads.github.com", timeout=120)
    route = API_PREFIX + f"{release_id}/assets?name=" + urllib.parse.quote(metadata["name"], safe="")
    try:
        headers = api_headers(token)
        headers.update({"Content-Type": "application/octet-stream", "Content-Length": str(metadata["bytes"])})
        connection.putrequest("POST", route)
        for key, value in headers.items():
            connection.putheader(key, value)
        connection.endheaders()
        with Path(path).open("rb") as source:
            for block in iter(lambda: source.read(CHUNK), b""):
                connection.send(block)
        response = connection.getresponse()
        require(response.status == 201, f"EXE upload failed: HTTP {response.status}")
        data = response.read(MAX_API_BYTES + 1)
        require(len(data) <= MAX_API_BYTES, "EXE upload response exceeds bounds")
        asset = json_object(data)
        validate_uploaded_asset(asset, metadata)
        return asset
    finally:
        connection.close()


def cloud(version, release_id, output_dir):
    validate_version(version)
    validate_release_id(release_id)
    token = os.environ.get("GH_TOKEN")
    require(bool(token), "GH_TOKEN is required for draft assets")
    output_dir = Path(output_dir)
    require(output_dir.is_dir() and not output_dir.is_symlink(), "Raw ZIP assembly output directory must already exist")
    release = get_draft(version, release_id, token)
    assets = {name: find_asset(release, name, maximum) for name, maximum in (
        ("exe-build.json", MAX_METADATA_BYTES), ("Cube-GPT.stub.exe", MAX_STUB_BYTES)
    )}
    metadata_path = output_dir / "exe-build.json"
    stub_path = output_dir / "Cube-GPT.stub.exe"
    download_asset(assets["exe-build.json"], metadata_path, MAX_METADATA_BYTES, token)
    metadata = read_metadata(metadata_path, version)
    require(assets["Cube-GPT.stub.exe"]["size"] == metadata["offset"], "Draft stub size differs from EXE metadata")
    download_asset(assets["Cube-GPT.stub.exe"], stub_path, MAX_STUB_BYTES, token)
    payload_path = output_dir / f"ChatGPT-Company-{version}-win-x64.zip"
    target = assemble(stub_path, payload_path, metadata_path, version, output_dir)
    latest = get_draft(version, release_id, token)
    for name, asset in assets.items():
        require(find_asset(latest, name, MAX_METADATA_BYTES if name == "exe-build.json" else MAX_STUB_BYTES) == asset,
                "Draft assembly inputs changed")
    print("Uploading the verified EXE to the existing draft.")
    uploaded = upload_target(target, release_id, metadata, token)
    latest = api_json(API_PREFIX + str(release_id), token)
    require(latest.get("draft") is True and latest.get("id") == release_id
            and latest.get("tag_name") == "v" + version, "Release changed or was externally published during upload")
    require(isinstance(latest.get("assets"), list) and all(isinstance(a, dict) for a in latest["assets"]),
            "Invalid uploaded EXE asset list")
    matching = [a for a in latest.get("assets", []) if a.get("name") == metadata["name"]]
    require(len(matching) == 1 and matching[0].get("id") == uploaded["id"], "Uploaded EXE read-back identifier mismatch")
    validate_uploaded_asset(matching[0], metadata)
    print("Verified EXE uploaded successfully. The release remains a draft for publisher review.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    online = commands.add_parser("cloud", help="Assemble and upload the reviewed EXE to an existing draft")
    online.add_argument("--version", required=True)
    online.add_argument("--release-id", required=True, type=release_id_argument)
    online.add_argument("--output-dir", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        cloud(arguments.version, arguments.release_id, arguments.output_dir)
    except (ValueError, OSError, http.client.HTTPException) as error:
        # Do not print server bodies, signed CDN URLs, headers, or credential values.
        message = str(error) if isinstance(error, AssemblyError) else type(error).__name__
        parser.exit(1, "EXE assembly failed: " + message + "\n")


if __name__ == "__main__":
    main()
