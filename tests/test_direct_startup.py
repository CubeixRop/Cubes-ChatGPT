"""Actual PS5.1 byte-stream and Windows shortcut checks with synthetic files."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Windows PowerShell and WScript shortcuts")
class DirectStartupTests(unittest.TestCase):
    def run_ps(self, body, values=None):
        payload = base64.b64encode(json.dumps(values or {}).encode()).decode()
        launcher = str(ROOT / "client/Start-Company.ps1").replace("'", "''")
        script = f"""
$ErrorActionPreference = 'Stop'
$values = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')) | ConvertFrom-Json
$tokens = $null; $errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile('{launcher}', [ref]$tokens, [ref]$errors)
if ($errors.Count) {{ throw 'Production launcher does not parse' }}
foreach ($name in @('Get-NormalizedPath','Get-BundleManifest','Write-CompanyBootstrap','Update-CompanyAppShortcut')) {{
    $function = $ast.Find({{ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }}.GetNewClosure(), $true)
    if (-not $function) {{ throw ('Missing production function ' + $name) }}
    . ([scriptblock]::Create($function.Extent.Text))
}}
{body}
"""
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        result = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile",
                                 "-NonInteractive", "-EncodedCommand", encoded],
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf8", errors="replace"))
        return result.stdout

    def test_bootstrap_writes_utf8_despite_non_utf8_console(self):
        profile = "C:/Synthetic/\u6a21\u578b-\u00e9/Profile"
        raw = self.run_ps("""
[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(437)
Write-CompanyBootstrap ([ordered]@{marker='CUBE_GPT_DIRECT_BOOTSTRAP'; profile=$values.profile; consoleCodePage=[Console]::OutputEncoding.CodePage})
""", {"profile": profile})
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        value = json.loads(raw.decode("utf8", errors="strict"))
        self.assertEqual(value["profile"], profile)
        self.assertEqual(value["consoleCodePage"], 437)

    @staticmethod
    def bundle(path, version):
        (path / "app").mkdir(parents=True)
        files = {"app/ChatGPT.exe": b"synthetic app fixture",
                 "release-public-key.xml": b"synthetic recognition key"}
        rows = []
        for name, data in files.items():
            (path / name).write_bytes(data)
            rows.append({"path": name, "bytes": len(data),
                         "sha256": hashlib.sha256(data).hexdigest()})
        (path / "PACKAGE-MANIFEST.json").write_text(json.dumps({
            "schema": 1, "package": "ChatGPT-Company", "version": version,
            "files": rows}), encoding="utf8")

    def test_existing_company_shortcut_migrates_and_other_links_remain(self):
        with tempfile.TemporaryDirectory(prefix="cube-shortcut-") as temp:
            root = Path(temp)
            local = root / "local"
            old = local / "Cube-GPT/App/1.1.8/ChatGPT-Company"
            new = root / "verified-new"
            self.bundle(old, "1.1.8")
            self.bundle(new, "1.1.9")
            desktop = root / "desktop"
            desktop.mkdir()
            output = self.run_ps(r"""
$env:LOCALAPPDATA = $values.local
$shell = New-Object -ComObject WScript.Shell
try {
    $result = @()
    foreach ($kind in @('company','custom-profile','unrelated','unrecognized-store')) {
        $shortcut = Join-Path $values.desktop ($kind + '.lnk')
        $link = $shell.CreateShortcut($shortcut)
        try {
            $target = Join-Path $values.old 'app\ChatGPT.exe'
            if ($kind -eq 'unrecognized-store') { $target = Join-Path $values.new 'app\ChatGPT.exe' }
            $link.TargetPath = $target
            $link.Arguments = ''
            if ($kind -eq 'custom-profile') { $link.Arguments = '--user-data-dir=C:\Other\Profile' }
            $link.Description = 'Open Cube-GPT'
            if ($kind -eq 'unrelated') { $link.Description = 'User shortcut' }
            $link.WorkingDirectory = [IO.Path]::GetDirectoryName($target)
            $link.Save()
            $before = [Convert]::ToBase64String([IO.File]::ReadAllBytes($shortcut))
            Update-CompanyAppShortcut $shortcut $values.new $values.profile
            $unchanged = $before -ceq [Convert]::ToBase64String([IO.File]::ReadAllBytes($shortcut))
        } finally { [Runtime.InteropServices.Marshal]::FinalReleaseComObject($link) | Out-Null }
        $read = $shell.CreateShortcut($shortcut)
        try { $result += [ordered]@{kind=$kind; target=$read.TargetPath; arguments=$read.Arguments; unchanged=$unchanged} }
        finally { [Runtime.InteropServices.Marshal]::FinalReleaseComObject($read) | Out-Null }
    }
    $missing = Join-Path $values.desktop 'missing.lnk'
    Update-CompanyAppShortcut $missing $values.new $values.profile
    if ([IO.File]::Exists($missing)) { throw 'A missing shortcut must not be created' }
    Write-CompanyBootstrap $result
} finally { [Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) | Out-Null }
""", {"local": str(local), "old": str(old), "new": str(new),
      "profile": str(local / "ChatGPT-Company-Xingchi/Profile"), "desktop": str(desktop)})
            rows = json.loads(output.decode("utf8"))
            self.assertEqual(Path(rows[0]["target"]), new / "app/ChatGPT.exe")
            self.assertEqual(rows[0]["arguments"], '--user-data-dir="' + str(local / "ChatGPT-Company-Xingchi/Profile") + '"')
            self.assertFalse(rows[0]["unchanged"])
            for row in rows[1:]:
                self.assertTrue(row["unchanged"], row["kind"])


if __name__ == "__main__":
    unittest.main()
