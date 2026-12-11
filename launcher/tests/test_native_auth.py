"""Offline tests for the native launcher's provider-aware credential gate.

The fixture PowerShell parser emits metadata only. It contains no credentials,
does not start the application, and all files are created below a temp folder.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
POWERSHELL = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"


RUNNER = r'''
using System;
using System.IO;
using System.Reflection;

internal static class Runner {
  static int Main(string[] args) {
    var assembly = Assembly.LoadFrom(args[0]);
    var type = assembly.GetType("CubeGpt.ProfileCredentials", true);
    var flags = BindingFlags.Static | BindingFlags.NonPublic;
    var needs = type.GetMethod("NeedsInitialKey", flags);
    var config = args[1];
    var key = args[2];
    Console.WriteLine("needs=" + (bool)needs.Invoke(null, new object[] { config, key }));
    var prepare = type.GetMethod("PrepareLaunch", flags);
    Func<bool> running = delegate { return args[5] == "running"; };
    object value = args[4] == "<null>" ? null : (object)args[4];
    try {
      prepare.Invoke(null, new object[] { args[3], config, key, value, running });
      Console.WriteLine("result=ok");
    } catch (TargetInvocationException error) {
      Console.WriteLine("result=" + error.InnerException.GetType().Name);
    }
    return 0;
  }
}
'''


PARSER = r'''
function Get-CompanyProfileProvider {
  param([string]$ConfigPath, [string]$PythonPath)
  $text = [IO.File]::ReadAllText($ConfigPath)
  $kind = 'Missing'; $env = ''
  if ($text.Contains('CUSTOM_PROVIDER_KEY')) { $kind = 'Environment'; $env = 'CUSTOM_PROVIDER_KEY' }
  elseif ($text.Contains('OPENAI_API_KEY')) { $kind = 'Environment'; $env = 'OPENAI_API_KEY' }
  elseif ($text.Contains('XINGCHI_API_KEY')) { $kind = 'Environment'; $env = 'XINGCHI_API_KEY' }
  [pscustomobject]@{ Applies = $true; AuthKind = $kind; EnvKey = $env; SecureKey = $null }
}
'''


class NativeAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" or not CSC.exists() or not POWERSHELL.exists():
            raise unittest.SkipTest("Windows .NET Framework and PowerShell are required")
        cls.temp = tempfile.TemporaryDirectory(prefix="CubeGpt-NativeAuth-")
        cls.work = Path(cls.temp.name)
        cls.bundle = cls.work / "bundle"
        (cls.bundle / "primary-runtime" / "dependencies" / "python").mkdir(parents=True)
        (cls.bundle / "Company-ProfileRepair.ps1").write_text(PARSER, encoding="utf-8")
        # IsManaged passes this path to the parser. The fixture does not invoke it,
        # but retaining the expected bundle layout catches path regressions.
        (cls.bundle / "primary-runtime" / "dependencies" / "python" / "python.exe").write_bytes(b"fixture")
        cls.managed = cls.work / "managed.toml"
        cls.custom = cls.work / "custom.toml"
        cls.missing = cls.work / "missing.toml"
        cls.legacy = cls.work / "legacy.toml"
        cls.managed.write_text('base_url = "https://api.openai.com/v1"\nenv_key = "OPENAI_API_KEY"\n', encoding="utf-8")
        cls.custom.write_text('base_url = "https://api.openai.com/v1"\nenv_key = "CUSTOM_PROVIDER_KEY"\n', encoding="utf-8")
        cls.missing.write_text('base_url = "https://api.openai.com/v1"\n', encoding="utf-8")
        cls.legacy.write_text('base_url = "https://api.xingchiapi.com/v1"\nenv_key = "XINGCHI_API_KEY"\n', encoding="utf-8")
        cls.native = cls.work / "CubeGpt.dll"
        cls.runner_source = cls.work / "Runner.cs"
        cls.runner = cls.work / "Runner.exe"
        cls.runner_source.write_text(RUNNER, encoding="utf-8")
        info = cls.work / "BuildInfo.cs"
        info.write_text('namespace CubeGpt { public static class BuildInfo { public const string Version="9.8.7"; public const string PayloadSha256="' + '0' * 64 + '"; public const long PayloadBytes=1L; public const string ManifestSha256="' + '0' * 64 + '"; }}', encoding="utf-8")
        sources = [ROOT / name for name in ("CubeGpt.cs", "CredentialStore.cs", "BundleStore.cs")] + [info]
        subprocess.run([
            str(CSC), "/nologo", "/target:library", "/platform:x64", "/out:" + str(cls.native),
            "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
            "/reference:System.Windows.Forms.dll", "/reference:System.Security.dll",
            "/reference:System.IO.Compression.dll", "/reference:System.Web.Extensions.dll",
            "/reference:System.Management.dll", *(str(path) for path in sources),
        ], check=True, capture_output=True, text=True)
        subprocess.run([
            str(CSC), "/nologo", "/target:exe", "/platform:x64", "/out:" + str(cls.runner),
            str(cls.runner_source),
        ], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_case(self, config, value, state="closed"):
        key = self.work / (config.stem + ".dpapi")
        if key.exists():
            key.unlink()
        result = subprocess.run([
            str(self.runner), str(self.native), str(config), str(key), str(self.bundle),
            value, state,
        ], capture_output=True, text=True, check=True)
        return result.stdout, key

    def test_existing_profile_does_not_force_key_and_custom_write_is_refused(self):
        output, key = self.run_case(self.custom, "synthetic-only-key")
        self.assertIn("needs=False", output)
        self.assertIn("result=CustomProfileException", output)
        self.assertFalse(key.exists())

    def test_managed_profile_without_key_requests_key(self):
        output, key = self.run_case(self.missing, "<null>")
        self.assertIn("needs=False", output)
        self.assertIn("result=CredentialRequiredException", output)
        self.assertFalse(key.exists())

    def test_existing_library_allows_in_app_recovery_without_legacy_key(self):
        # This gate checks only whether to open setup. The broker owns DPAPI
        # validation and must be allowed to present an intentionally empty pool.
        library = self.work / "api-keys.dpapi"
        library.write_bytes(b"opaque-protected-library-fixture")
        try:
            output, key = self.run_case(self.managed, "<null>")
            self.assertIn("result=ok", output)
            self.assertFalse(key.exists())
        finally:
            library.unlink()

    def test_running_guard_precedes_managed_key_write(self):
        output, key = self.run_case(self.managed, "synthetic-only-key", "running")
        self.assertIn("result=StartupException", output)
        self.assertFalse(key.exists())

    def test_managed_key_is_saved_as_ciphertext(self):
        output, key = self.run_case(self.managed, "synthetic-only-key")
        self.assertIn("result=ok", output)
        self.assertTrue(key.exists())
        self.assertNotIn("synthetic-only-key", key.read_text(encoding="utf-8"))

    def test_legacy_managed_profile_accepts_replacement_key_before_migration(self):
        output, key = self.run_case(self.legacy, "synthetic-only-key")
        self.assertIn("result=ok", output)
        self.assertTrue(key.exists())
        self.assertNotIn("synthetic-only-key", key.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
