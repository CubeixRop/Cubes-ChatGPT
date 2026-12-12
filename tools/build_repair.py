"""Prepare a signed, version-restricted repair without reading a user profile."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

from build_full_release import BASE_BYTES, BASE_SHA256, BASE_VERSION, TARGET_VERSION, inventory
from raw_zip_release import PUBLIC_KEY_XML, ROOT, check_file, require, sha256_file, version_tuple

HERE = Path(__file__).resolve().parent


def prepare(baseline, target, output, *, target_version=TARGET_VERSION):
    baseline, target, output = map(Path, (baseline, target, output))
    require(version_tuple(target_version) > version_tuple(BASE_VERSION), "Repair target must be newer than the source")
    check_file(baseline, BASE_SHA256, BASE_BYTES, "Pinned repair baseline")
    require(not output.exists(), "Repair output directory already exists")
    output.mkdir(parents=True)
    files = []
    with zipfile.ZipFile(baseline) as old, zipfile.ZipFile(target) as new:
        old_manifest, old_entries = inventory(old)
        new_manifest, new_entries = inventory(new)
        require(old_manifest["version"] == BASE_VERSION and new_manifest["version"] == target_version, "Unsupported repair range")
        changes = [n for n, row in new_entries.items() if old_entries.get(n) != row]
        changes.append("PACKAGE-MANIFEST.json")
        for name in changes:
            data = new.read(ROOT + "/" + name)
            path = output / "repair-payload" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            files.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        metadata = {"schema": 1, "kind": "Cube-GPT-portable-repair", "sourceVersion": BASE_VERSION, "targetVersion": target_version,
                    "sourceManifestSha256": hashlib.sha256(old.read(ROOT + "/PACKAGE-MANIFEST.json")).hexdigest(),
                    "targetManifestSha256": hashlib.sha256(new.read(ROOT + "/PACKAGE-MANIFEST.json")).hexdigest(),
                    "files": files, "removals": sorted(old_entries.keys() - new_entries.keys())}
    script = (HERE / "Apply-CubeGPT-Repair.ps1").read_text("utf-8")
    require(script.count("__PINNED_PUBLIC_KEY_XML__") == 1, "Repair key insertion point changed")
    require("__TARGET_VERSION__" in script, "Repair target insertion point changed")
    script = script.replace("__PINNED_PUBLIC_KEY_XML__", PUBLIC_KEY_XML).replace("__TARGET_VERSION__", target_version)
    (output / "Apply-CubeGPT-Repair.ps1").write_text(script, "utf-8-sig")
    (output / "APPLY-REPAIR.cmd").write_text('@echo off\r\npowershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Apply-CubeGPT-Repair.ps1"\r\npause\r\n', "ascii")
    (output / "APPLY-XINGCHI-REPAIR.cmd").write_text('@echo off\r\npowershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Apply-CubeGPT-Repair.ps1" -RepairXingchiProvider\r\npause\r\n', "ascii")
    (output / "READ-ME-FIRST.txt").write_text(
        f"CUBE-GPT {target_version} REPAIR\n\n"
        "Supported source: the unmodified extracted 1.1.6 full ZIP only.\n"
        f"For EXE-managed installations or other versions, download the full {target_version} EXE or ZIP.\n\n"
        "Close Cube-GPT completely. Extract this repair into its own folder.\n"
        "Run APPLY-REPAIR.cmd, then select your existing ChatGPT-Company folder.\n"
        "Do not extract repair-payload over your application folder manually.\n"
        "The installer verifies the repair signature, source version and files before applying changes.\n"
        "It verifies the completed installation and retains a rollback backup beside it.\n"
        "After repair, run START-CHATGPT.cmd in the application folder.\n"
        "If 1.1.6 incorrectly changed your company provider to OpenAI, use APPLY-XINGCHI-REPAIR.cmd instead.\n"
        f"It first installs {target_version}, then explicitly corrects the isolated company profile to Xingchi and starts it.\n"
        "First launch also automatically corrects the exact released 1.1.6 company OpenAI default before key-library migration.\n"
        "Use a Xingchi credential. Other configured providers, custom authentication and custom catalogs are preserved.\n"
        "An existing 1.1.7 OpenAI-bound key library is not rebound; use a separate Xingchi company profile in that case.\n"
        "Chats and saved credentials are kept outside the application folder and are not included here.\n", "utf-8")
    payload = output / "repair-payload.json"
    payload.write_text(json.dumps(metadata, separators=(",", ":")), "utf-8")
    return payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--target", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--zip", type=Path, required=True)
    p.add_argument("--version", default=TARGET_VERSION, help="Target x.y.z or x.y.z.w release version")
    a = p.parse_args()
    require(not a.zip.exists(), "Repair ZIP already exists")
    payload = prepare(a.baseline, a.target, a.output, target_version=a.version)
    subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File",
                    str(HERE.parent / "publisher/Sign-RepairMetadata.ps1"), "-PayloadPath", str(payload),
                    "-OutputPath", str(a.output / "repair-update.json"), "-TargetVersion", a.version], check=True)
    with zipfile.ZipFile(a.zip, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(a.output.rglob("*")):
            if path.is_file() and path != payload:
                z.write(path, path.relative_to(a.output).as_posix())
    with zipfile.ZipFile(a.zip) as z:
        require(z.testzip() is None, "Repair archive CRC failure")
    print(json.dumps({"name": a.zip.name, "bytes": a.zip.stat().st_size, "sha256": sha256_file(a.zip),
                      "supportedSource": "unmodified extracted 1.1.6 ZIP", "target": a.version}, indent=2))


if __name__ == "__main__":
    main()
