"""Offline checks that the native launcher opens before API-key setup."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"


RUNNER = r'''
using System;
using System.Linq;
using System.Reflection;
using System.Windows.Forms;

internal static class Runner {
  static int Main(string[] args) {
    var assembly = Assembly.LoadFrom(args[0]);
    var type = assembly.GetType("CubeGpt.LauncherForm", true);
    using (var form = (Form)Activator.CreateInstance(type, new object[] { false, false })) {
      bool hasKeyInput = form.Controls.Cast<Control>().Any(control => control is TextBox || control is MaskedTextBox);
      var flags = BindingFlags.Instance | BindingFlags.NonPublic;
      var description = (Label)type.GetField("description", flags).GetValue(form);
      var start = (Button)type.GetField("start", flags).GetValue(form);
      Console.WriteLine("hasStartupKeyInput=" + hasKeyInput);
      Console.WriteLine("description=" + description.Text);
      Console.WriteLine("start=" + start.Text);
    }
    return 0;
  }
}
'''


class NativeLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" or not CSC.exists():
            raise unittest.SkipTest("Windows .NET Framework is required")
        cls.temp = tempfile.TemporaryDirectory(prefix="CubeGpt-FirstLaunch-")
        cls.work = Path(cls.temp.name)
        cls.native = cls.work / "CubeGpt.dll"
        cls.runner_source = cls.work / "Runner.cs"
        cls.runner = cls.work / "Runner.exe"
        cls.runner_source.write_text(RUNNER, encoding="utf-8")
        info = cls.work / "BuildInfo.cs"
        info.write_text(
            'namespace CubeGpt { public static class BuildInfo { public const string Version="9.8.7"; '
            'public const string PayloadSha256="' + '0' * 64 + '"; public const long PayloadBytes=1L; '
            'public const string ManifestSha256="' + '0' * 64 + '"; }}',
            encoding="utf-8")
        sources = [ROOT / name for name in ("CubeGpt.cs", "CredentialStore.cs", "BundleStore.cs")] + [info]
        subprocess.run([
            str(CSC), "/nologo", "/target:library", "/platform:x64", "/out:" + str(cls.native),
            "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
            "/reference:System.Windows.Forms.dll", "/reference:System.Security.dll",
            "/reference:System.IO.Compression.dll", "/reference:System.Web.Extensions.dll",
            "/reference:System.Management.dll", *(str(path) for path in sources),
        ], check=True, capture_output=True, text=True)
        subprocess.run([
            str(CSC), "/nologo", "/target:exe", "/platform:x64",
            "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
            "/reference:System.Windows.Forms.dll", "/out:" + str(cls.runner), str(cls.runner_source),
        ], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_first_launch_offers_manage_api_keys_without_a_key_entry_form(self):
        result = subprocess.run([str(self.runner), str(self.native)], capture_output=True,
                                text=True, encoding='utf-8', check=True)
        self.assertIn("hasStartupKeyInput=False", result.stdout)
        self.assertIn("Manage API keys in the model menu", result.stdout)
        self.assertIn("start=Opening", result.stdout)


if __name__ == "__main__":
    unittest.main()
