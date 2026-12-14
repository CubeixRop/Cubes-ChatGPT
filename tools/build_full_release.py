#!/usr/bin/env python3
"""Build an audited vendor-changing release from the pinned public 1.1.6 ZIP.

Unchanged records retain their exact compressed bytes. Only reviewed overlay paths
can change; the package inventory is regenerated from the authenticated baseline
and actual overlay bytes. This is a full build, not the root-only raw ZIP recipe.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

from raw_zip_release import (ROOT, check_file, copy_span, require, safe_entry_name,
                             sha256_file, version_tuple, zip_records)

BASE_VERSION = "1.1.6"
BASE_BYTES = 1157238946
BASE_SHA256 = "8874a89202d2e2503b8cd813e2baae20b66e7691fde8a62d2bd7d7119372d8e7"
TARGET_VERSION = "1.1.8"
RUNTIME_01774 = {
    "app/resources/codex.exe": "a7e945068d6eee4c2f6ffbaf0e7532fb1f2fbee787f87c967c0303d81a19b03b",
    "app/resources/codex-code-mode-host.exe": "62e3c8308cdfdb0bfe300108b10ca33fbd8ca1dc9bd6bf8c9d408501f1a85be6",
    "app/resources/codex-command-runner.exe": "b5933ab6a17e6226f36ad45631aa387ae6951d0935a2ab1eeb94f05d23b08a8b",
    "app/resources/codex-windows-sandbox-setup.exe": "f136a2e50461c972a9fd5547aa9a29e5387db9657a4f7088acec691ff3c6a123",
    "app/resources/codex-windows-sandbox-service.exe": "cf4ccbf91524bbaac02470655cee08a6fadb04af9059813fe680feb709fca37e",
}
REVIEWED_CHANGES = frozenset({
    "Start-Company.ps1", "Company-ProfileRepair.ps1", "Company-Update.ps1", "Company-UpdateWorker.ps1",
    "company-config.toml", "company-cli.exe", "compaction-settings.json",
    "update-settings.json", "README.txt", "company-broker.exe",
    "app/resources/app.asar", "app/resources/webview.asar", "app/ChatGPT.exe",
    "app/resources/codex.exe", "app/resources/codex-code-mode-host.exe",
    "app/resources/codex-command-runner.exe", "app/resources/codex-windows-sandbox-setup.exe",
    "app/resources/codex-windows-sandbox-service.exe",
})
REVIEWED_REMOVALS = frozenset({"Start-ChatGPT-Company-Tutorial.png"})
SECRET_PATTERN = re.compile(rb"(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-proj-[A-Za-z0-9_-]{40,}|sk-[A-Fa-f0-9]{64})")


# In two signed 0.177.4 binaries Rust stores the project key prefix adjacent
# to lowercase error labels (including invalid and refresh_token). Check both
# the exact upstream file and the single matched string before allowing it.
def check_overlay_bytes(name, data):
    digest = hashlib.sha256(data).hexdigest()
    matches = SECRET_PATTERN.finditer(data)
    for index, match in enumerate(matches):
        known_literal = (index == 0 and name in ("app/resources/codex.exe", "app/resources/codex-windows-sandbox-service.exe")
                         and digest == RUNTIME_01774[name] and hashlib.sha256(match[0]).hexdigest() ==
                         "50e2c161098486ef7c9c4627785f99b6df0c8c432d9470b558c030cad2dcc171")
        require(known_literal, "Credential pattern in overlay: " + name)
    return digest


def inventory(archive):
    """Check the exact baseline inventory; its whole ZIP hash supplies trust."""
    manifest = json.loads(archive.read(ROOT + "/PACKAGE-MANIFEST.json"))
    require(manifest.get("schema") == 1 and manifest.get("package") == ROOT,
            "Unsupported baseline package manifest")
    entries = {}
    seen = set()
    for row in manifest["files"]:
        name = row["path"]
        safe_entry_name(ROOT + "/" + name)
        require(name.casefold() not in seen, "Duplicate inventory path")
        seen.add(name.casefold())
        require(type(row["bytes"]) is int and row["bytes"] >= 0, "Invalid inventory size")
        require(re.fullmatch("[a-f0-9]{64}", row["sha256"]) is not None, "Invalid inventory hash")
        entries[name] = row
    expected = {ROOT + "/" + n for n in entries} | {ROOT + "/PACKAGE-MANIFEST.json"}
    require(set(archive.namelist()) == expected and len(archive.namelist()) == len(expected),
            "Baseline ZIP inventory mismatch")
    for name, row in entries.items():
        require(archive.getinfo(ROOT + "/" + name).file_size == row["bytes"], "Baseline entry size mismatch")
    return manifest, entries


def overlay_files(root):
    require(root.is_dir() and not root.is_symlink(), "Overlay must be a regular directory")
    files = {}
    for p in root.rglob("*"):
        require(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(), "Overlay links are forbidden")
        if not p.is_file():
            continue
        name = p.relative_to(root).as_posix()
        require(name in REVIEWED_CHANGES, "Unreviewed overlay path: " + name)
        files[name] = p
    require(files, "Overlay is empty")
    return files


def build(baseline, overlay, output, *, baseline_sha=BASE_SHA256,
          baseline_bytes=BASE_BYTES, base_version=BASE_VERSION,
          target_version=TARGET_VERSION, removals=REVIEWED_REMOVALS):
    baseline, overlay, output = map(Path, (baseline, overlay, output))
    require(version_tuple(target_version) > version_tuple(base_version), "Version must increase")
    require(not output.exists(), "Output already exists")
    check_file(baseline, baseline_sha, baseline_bytes, "Pinned baseline")
    records = zip_records(baseline)
    files = overlay_files(overlay)
    require(REVIEWED_CHANGES <= files.keys(), "Incomplete release overlay: " + ", ".join(sorted(REVIEWED_CHANGES - files.keys())))
    with zipfile.ZipFile(baseline) as z:
        old, old_entries = inventory(z)
        require(old.get("version") == base_version, "Baseline version mismatch")
        require(removals <= REVIEWED_REMOVALS, "Unreviewed removal")
        removed = removals & old_entries.keys()
        manifest = copy.deepcopy(old)
        manifest["version"] = target_version
        entries = {n: r for n, r in old_entries.items() if n not in removed}
        for name, path in files.items():
            data = path.read_bytes()
            entries[name] = {"path": name, "bytes": len(data), "sha256": check_overlay_bytes(name, data)}
        if baseline_sha == BASE_SHA256 and target_version == "1.1.8":
            for name, expected in RUNTIME_01774.items():
                require(entries[name]["sha256"] == expected, "Unexpected 0.177.4 runtime file: " + name)
        settings = json.loads(files["update-settings.json"].read_text("utf-8-sig")) if "update-settings.json" in files else json.loads(z.read(ROOT + "/update-settings.json"))
        require(settings == {"schema": 1, "repository": "CubeixRop/chatgpt-company-releases",
                             "version": target_version, "checkIntervalHours": 6}, "Updater settings mismatch")
        manifest["files"] = [entries[n] for n in sorted(entries, key=str.casefold)]
        manifest_data = json.dumps(manifest, indent=2, ensure_ascii=True).encode("utf-8")
    output.mkdir(parents=True)
    patch = output / "reviewed-overlay.zip"
    with zipfile.ZipFile(patch, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=False) as z:
        for name in sorted(set(files) | {"PACKAGE-MANIFEST.json"}):
            info = zipfile.ZipInfo(ROOT + "/" + name, (2026, 12, 11, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, manifest_data if name == "PACKAGE-MANIFEST.json" else files[name].read_bytes(),
                       compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    replacement_names = {ROOT + "/" + n for n in files} | {ROOT + "/PACKAGE-MANIFEST.json"}
    removal_names = {ROOT + "/" + n for n in removed}
    selected = [(baseline, r) for r in records if r["name"] not in replacement_names | removal_names]
    selected += [(patch, r) for r in zip_records(patch)]
    central = bytearray()
    target = output / f"ChatGPT-Company-{target_version}-win-x64.zip"
    try:
        with baseline.open("rb") as original, patch.open("rb") as updated, target.open("xb") as out:
            for source, record in selected:
                header = bytearray(record["central"])
                struct.pack_into("<I", header, 42, out.tell())
                central.extend(header)
                copy_span(original if source == baseline else updated, out, record["offset"], record["bytes"])
            offset = out.tell()
            require(offset < 0xFFFFFFFF and len(selected) <= 65535, "ZIP64 is unsupported")
            out.write(central)
            out.write(struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, len(selected), len(selected), len(central), offset, 0))
        with zipfile.ZipFile(target) as z:
            actual, _ = inventory(z)
            require(actual == manifest and z.testzip() is None, "Target inventory/CRC verification failed")
        audit = {"schema": 1, "version": target_version,
                 "baseline": {"version": base_version, "bytes": baseline_bytes, "sha256": baseline_sha},
                 "target": {"name": target.name, "bytes": target.stat().st_size, "sha256": sha256_file(target)},
                 "changes": [entries[n] for n in sorted(files)], "removals": sorted(removed),
                 "preservedRawRecords": len(selected) - len(files) - 1,
                 "manifestSha256": hashlib.sha256(manifest_data).hexdigest()}
        (output / "full-build-audit.json").write_text(json.dumps(audit, indent=2), "utf-8")
        (output / "PACKAGE-MANIFEST.json").write_bytes(manifest_data)
        return audit
    except Exception:
        if target.exists():
            target.unlink()
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--overlay", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--version", default=TARGET_VERSION, help="Target x.y.z or x.y.z.w release version")
    a = p.parse_args()
    print(json.dumps(build(a.baseline, a.overlay, a.output, target_version=a.version), indent=2))


if __name__ == "__main__":
    main()
