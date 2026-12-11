"""Offline tests for the native access-settings view and config migration."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT.parent / "client"
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
POWERSHELL = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"

RUNNER = r'''
using System;
using System.IO;
using System.Reflection;

internal static class Runner {
  static int Main(string[] args) {
   try {
    var assembly = Assembly.LoadFrom(args[0]);
    var type = assembly.GetType("CubeGpt.ProfileCredentials", true);
    var flags = BindingFlags.Static | BindingFlags.NonPublic;
    var ensure = type.GetMethod("EnsureSettingsConfig", flags);
    var config = (string)ensure.Invoke(null, new object[] { args[1], args[2] });
    var get = type.GetMethod("GetAccessMode", flags);
    Console.WriteLine("mode=" + ((bool)get.Invoke(null, new object[] { args[1], config }) ? "full" : "standard"));
    var apply = type.GetMethod("ApplyAccessMode", flags);
    try {
      apply.Invoke(null, new object[] { args[1], config, args[3] });
      Console.WriteLine("result=ok");
      Console.WriteLine("text=" + File.ReadAllText(config).Replace('\r', ' ').Replace('\n', ' '));
    } catch (TargetInvocationException error) {
      Console.WriteLine("result=" + error.InnerException.GetType().Name);
    }
    return 0;
   } catch (Exception error) { Console.WriteLine("fatal=" + error.GetType().Name + ":" + error.Message + ":" + (error.InnerException == null ? "" : error.InnerException.GetType().Name + ":" + error.InnerException.Message)); return 1; }
  }
}
'''


class NativeSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" or not CSC.exists() or not POWERSHELL.exists() or not CLIENT.exists():
            raise unittest.SkipTest("Windows .NET Framework, PowerShell and the reviewed repair fixture are required")
        cls.temp = tempfile.TemporaryDirectory(prefix="CubeGpt-NativeSettings-")
        cls.work = Path(cls.temp.name)
        cls.bundle = cls.work / "bundle"
        python_dir = cls.bundle / "primary-runtime" / "dependencies" / "python"
        python_dir.mkdir(parents=True)
        shutil.copy2(CLIENT / "Company-ProfileRepair.ps1", cls.bundle / "Company-ProfileRepair.ps1")
        shutil.copy2(CLIENT / "company-config.toml", cls.bundle / "company-config.toml")
        shutil.copy2(Path(sys.executable), python_dir / "python.exe")
        # Keep the fixture's isolated Python runnable after relocating its EXE.
        # Use this test interpreter's own libraries, without a machine-specific path.
        python_home = Path(sys.base_prefix)
        for dll in python_home.glob("python*.dll"):
            shutil.copy2(dll, python_dir / dll.name)
        (python_dir / "python._pth").write_text(
            "\n".join(str(python_home / part) for part in ("Lib", "DLLs", ".")) + "\n",
            encoding="utf-8",
        )
        cls.native = cls.work / "CubeGpt.dll"
        cls.runner_source = cls.work / "Runner.cs"
        cls.runner = cls.work / "Runner.exe"
        cls.runner_source.write_text(RUNNER, encoding="utf-8")
        info = cls.work / "BuildInfo.cs"
        info.write_text('namespace CubeGpt { public static class BuildInfo { public const string Version="9.8.7"; public const string PayloadSha256="' + '0' * 64 + '"; public const long PayloadBytes=1L; public const string ManifestSha256="' + '0' * 64 + '"; }}', encoding="utf-8")
        sources = [ROOT / name for name in ("CubeGpt.cs", "CredentialStore.cs", "BundleStore.cs")] + [info]
        common = [
            "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
            "/reference:System.Windows.Forms.dll", "/reference:System.Security.dll",
            "/reference:System.IO.Compression.dll", "/reference:System.Web.Extensions.dll",
            "/reference:System.Management.dll",
        ]
        subprocess.run([str(CSC), "/nologo", "/target:library", "/platform:x64", "/out:" + str(cls.native), *common, *(str(p) for p in sources)], check=True, capture_output=True, text=True)
        subprocess.run([str(CSC), "/nologo", "/target:exe", "/platform:x64", "/out:" + str(cls.runner), str(cls.runner_source)], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_case(self, initial, requested):
        profile = self.work / ("profile-" + requested)
        profile.mkdir()
        config = profile / "config.toml"
        config.write_text(initial, encoding="utf-8")
        result = subprocess.run([str(self.runner), str(self.native), str(self.bundle), str(config), requested], capture_output=True, text=True, check=False)
        return result.stdout, config

    def test_existing_mode_is_read_and_standard_migration_is_atomic(self):
        initial = 'model_provider = "OpenAI"\nsandbox_mode = "danger-full-access"\napproval_policy = "on-request"\n'
        output, config = self.run_case(initial, "standard")
        self.assertIn("mode=full", output)
        self.assertIn("result=ok", output)
        self.assertIn('sandbox_mode = "workspace-write"', config.read_text(encoding="utf-8"))
        self.assertTrue(list(config.parent.glob("config.toml.company-*.dpapi")))
        self.assertNotIn("danger-full-access", config.read_text(encoding="utf-8"))

    def test_standard_profile_can_be_set_to_full(self):
        initial = 'model_provider = "OpenAI"\nsandbox_mode = "workspace-write"\napproval_policy = "on-request"\n'
        output, config = self.run_case(initial, "full")
        self.assertIn("mode=standard", output)
        self.assertIn("result=ok", output)
        self.assertIn('sandbox_mode = "danger-full-access"', config.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
