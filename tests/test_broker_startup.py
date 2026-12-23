"""Isolated launch-boundary checks. No provider or billable requests are sent."""
import json
import hashlib
import ctypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import urllib.request
import time
import shutil
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
BROKER_EXE = Path(os.environ.get("COMPANY_BROKER_UNDER_TEST", str(ROOT / "broker/build/company-broker.exe")))


class BrokerStartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="cube-broker-startup-")
        cls.path = Path(cls.temp.name)
        cls.bridge = cls.path / "company-cli.exe"
        cls.probe = cls.path / "engine-probe.exe"
        source = cls.path / "Probe.cs"
        source.write_text('''
using System;
using System.IO;
using System.Web.Script.Serialization;
public static class Probe {
 public static int Main(string[] args) {
  var json = new JavaScriptSerializer();
  File.WriteAllText(Environment.GetEnvironmentVariable("CUBE_PROBE_LOG"), json.Serialize(new {
   args = args, localToken = Environment.GetEnvironmentVariable("CUBE_GPT_LOCAL_TOKEN"),
   openaiToken = Environment.GetEnvironmentVariable("OPENAI_API_KEY")
  }));
  return 0;
 }
}
''')
        for target, inputs in ((cls.bridge, [ROOT / "publisher/compaction/CompanyCli.cs"]), (cls.probe, [source])):
            subprocess.run([str(CSC), "/nologo", "/target:winexe", "/r:System.Web.Extensions.dll", "/out:" + str(target), *map(str, inputs)], check=True, capture_output=True)
        cls.launch_probe = cls.path / "launch-probe.exe"
        launch_source = cls.path / "LaunchProbe.cs"
        launch_source.write_text(r'''
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
public static class LaunchProbe {
 static string Quote(string value) {
  var output = new StringBuilder("\""); int slashes = 0;
  foreach (char c in value) {
   if (c == '\\') { slashes++; continue; }
   if (c == '"') { output.Append('\\', slashes * 2 + 1); output.Append(c); slashes = 0; continue; }
   output.Append('\\', slashes); output.Append(c); slashes = 0;
  }
  output.Append('\\', slashes * 2); output.Append('"'); return output.ToString();
 }
 public static int Main(string[] args) {
  // Use the installed interpreter without copying its runtime or downloading one.
  if (Path.GetFileNameWithoutExtension(Environment.GetCommandLineArgs()[0]) == "python") {
   var command = new StringBuilder(); foreach (string arg in args) command.Append(Quote(arg)).Append(' ');
   using (var process = Process.Start(new ProcessStartInfo(Environment.GetEnvironmentVariable("CUBE_FIXTURE_PYTHON"), command.ToString()) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true })) {
    var output = process.StandardOutput.BaseStream.CopyToAsync(Console.OpenStandardOutput());
    var error = process.StandardError.BaseStream.CopyToAsync(Console.OpenStandardError());
    Console.OpenStandardInput().CopyTo(process.StandardInput.BaseStream); process.StandardInput.Close();
    if (!process.WaitForExit(15000)) { process.Kill(); return 1; }
    output.GetAwaiter().GetResult(); error.GetAwaiter().GetResult(); return process.ExitCode;
   }
  }
  string sessionPath = Environment.GetEnvironmentVariable("CUBE_GPT_BROKER_SESSION");
  var json = new JavaScriptSerializer();
  var session = json.Deserialize<System.Collections.Generic.Dictionary<string, object>>(File.ReadAllText(sessionPath));
  File.WriteAllText(Environment.GetEnvironmentVariable("CUBE_LAUNCH_PROBE_LOG"), json.Serialize(new {
   pid = Process.GetCurrentProcess().Id, args = args,
   codexHome = Environment.GetEnvironmentVariable("CODEX_HOME"),
   profile = Environment.GetEnvironmentVariable("CODEX_ELECTRON_USER_DATA_PATH"),
   systemDrive = Environment.GetEnvironmentVariable("SystemDrive"),
   windowsDrive = Path.GetPathRoot(Environment.SystemDirectory).TrimEnd(Path.DirectorySeparatorChar),
   provider = Environment.GetEnvironmentVariable("CUBE_GPT_PROVIDER_ID"),
   hasLocalCapability = Environment.GetEnvironmentVariable("OPENAI_API_KEY") == (string)session["token"]
  }));
  string stopPath = Environment.GetEnvironmentVariable("CUBE_LAUNCH_PROBE_STOP");
  var deadline = DateTime.UtcNow.AddSeconds(45);
  while (!File.Exists(stopPath) && DateTime.UtcNow < deadline) Thread.Sleep(50);
  return 0;
 }
}
''')
        subprocess.run([str(CSC), "/nologo", "/target:winexe", "/r:System.Web.Extensions.dll", "/out:" + str(cls.launch_probe), str(launch_source)], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_bridge(self, session, provider="OpenAI"):
        with tempfile.TemporaryDirectory(dir=self.path) as temp:
            temp = Path(temp)
            path = temp / "session.json"
            log = temp / "probe.json"
            path.write_text(json.dumps(session))
            env = dict(os.environ, COMPANY_REAL_CODEX=str(self.probe), CUBE_GPT_BROKER_SESSION=str(path), CUBE_GPT_PROVIDER_ID=provider, CUBE_PROBE_LOG=str(log))
            result = subprocess.run([str(self.bridge), "--help"], env=env, capture_output=True, timeout=10)
            return result, json.loads(log.read_text()) if log.exists() else None

    def session(self):
        return {"pid": os.getpid(), "baseUrl": "http://127.0.0.1:18741/v1", "token": "fixture-local-capability-" + "0" * 32}

    def test_child_receives_loopback_overrides_without_upstream_or_token_argv(self):
        result, log = self.run_bridge(self.session(), 'Company.Custom')
        self.assertEqual(result.returncode, 0, result.stderr)
        args = log["args"]
        values = [args[i + 1] for i, arg in enumerate(args[:-1]) if arg == "-c"]
        selected = next(v for v in values if v.startswith("model_providers="))
        override = tomllib.loads(selected)["model_providers"]["Company.Custom"]
        self.assertEqual(override["base_url"], "http://127.0.0.1:18741/v1")
        self.assertEqual(override["model_catalog_url"], "http://127.0.0.1:18741/v1/model-catalog")
        self.assertEqual(override["request_max_retries"], 0)
        self.assertEqual(override["stream_max_retries"], 0)
        self.assertFalse(override["supports_websockets"])
        self.assertIn('features.responses_websockets=false', values)
        self.assertIn('features.responses_websockets_v2=false', values)
        self.assertEqual(log["localToken"], self.session()["token"])
        self.assertEqual(log["openaiToken"], self.session()["token"])
        self.assertNotIn(self.session()["token"], " ".join(args))

    def test_untrusted_endpoint_or_capability_rejected_before_engine(self):
        for changes in ({"baseUrl": "https://example.invalid/v1"}, {"baseUrl": "http://localhost:18741/v1"}, {"baseUrl": "http://127.0.0.1:18741/v1?redirect=1"}, {"baseUrl": "http://user@127.0.0.1:18741/v1"}, {"token": "too-short"}, {"pid": -1}):
            with self.subTest(changes=changes):
                result, log = self.run_bridge(dict(self.session(), **changes))
                self.assertEqual(result.returncode, 1)
                self.assertIsNone(log)
                self.assertNotIn(self.session()["token"].encode(), result.stderr)

    def test_profile_metadata_preserves_configured_upstream(self):
        source = (ROOT / "client/Company-ProfileRepair.ps1").read_text()
        parser = re.search(r"\$script:CompanyProfileParser = @'\n(.*?)\n'@", source, re.S).group(1)
        text = 'model="gpt-6.1-sol"\nmodel_provider="OpenAI"\n[model_providers.OpenAI]\nbase_url="https://api.xingchiapi.com/v1"\nenv_key="OPENAI_API_KEY"\n'
        result = subprocess.run([os.sys.executable, "-I", "-c", parser], input=json.dumps({"text": text, "migrate": True, "managed_auth": True}), text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        metadata = json.loads(result.stdout)
        self.assertEqual(metadata["base_url"], "https://api.xingchiapi.com/v1")
        self.assertEqual(metadata["default_model"], "gpt-6.1-sol")
        self.assertTrue(metadata["broker_eligible"])
        self.assertIn('base_url="https://api.xingchiapi.com/v1"', metadata["text"])
        self.assertNotIn('base_url="http://127.0.0.1', metadata["text"])

    @unittest.skipUnless(os.environ.get("COMPANY_RUNTIME_UNDER_TEST"), "set COMPANY_RUNTIME_UNDER_TEST for actual bundled-runtime fixture checks")
    def test_actual_runtime_uses_authenticated_http_sse_without_cli_replay(self):
        for mode in ("complete", "quota", "partial_disconnect"):
            with self.subTest(mode=mode):
                observed = []
                token = self.session()["token"]
                class Handler(BaseHTTPRequestHandler):
                    def log_message(self, *_):
                        pass
                    def do_POST(self):
                        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                        observed.append({"path": self.path, "model": body.get("model"), "auth": self.headers.get("Authorization") == "Bearer " + token, "upgrade": self.headers.get("Upgrade")})
                        if mode == "quota":
                            data = json.dumps({"error": {"code": "insufficient_quota", "message": "Isolated fixture quota rejection"}}).encode()
                            self.send_response(429); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                            return
                        item = {"type": "message", "role": "assistant", "id": "msg_fixture", "content": [{"type": "output_text", "text": "Fixture response.", "annotations": []}]}
                        events = [{"type": "response.created", "response": {"id": "resp_fixture", "status": "in_progress"}}, {"type": "response.output_item.added", "output_index": 0, "item": {"type": "message", "role": "assistant", "id": "msg_fixture", "content": []}}, {"type": "response.output_text.delta", "item_id": "msg_fixture", "output_index": 0, "content_index": 0, "delta": "Fixture response."}]
                        if mode == "complete":
                            events.extend([{"type": "response.output_item.done", "output_index": 0, "item": item}, {"type": "response.completed", "response": {"id": "resp_fixture", "status": "completed", "output": [item], "usage": {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}}}])
                        data = "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n" for event in events).encode()
                        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    with tempfile.TemporaryDirectory(dir=self.path) as temp:
                        temp = Path(temp)
                        # Keep this transport fixture independent of the native
                        # runtime's unrelated default plugin marketplace clone.
                        config = 'model="gpt-6.1-sol"\nmodel_provider="OpenAI"\n[model_providers.OpenAI]\nname="OpenAI"\nbase_url="https://api.openai.com/v1"\nwire_api="responses"\nenv_key="OPENAI_API_KEY"\nrequires_openai_auth=false\n[features]\nplugins=false\napi_key_model_discovery=false\n[analytics]\nenabled=false\n'
                        (temp / "config.toml").write_text(config)
                        session = dict(self.session(), baseUrl=f"http://127.0.0.1:{server.server_port}/v1")
                        (temp / "session.json").write_text(json.dumps(session))
                        env = dict(os.environ, CODEX_HOME=str(temp), COMPANY_REAL_CODEX=os.environ["COMPANY_RUNTIME_UNDER_TEST"], CUBE_GPT_BROKER_SESSION=str(temp / "session.json"), CUBE_GPT_PROVIDER_ID="OpenAI")
                        result = subprocess.run([str(self.bridge), "exec", "--skip-git-repo-check", "--json", "Return the fixture response."], env=env, cwd=temp, capture_output=True, text=True, timeout=35)
                        self.assertEqual(len(observed), 1, observed)
                        self.assertEqual(observed[0], {"path": "/v1/responses", "model": "gpt-6.1-sol", "auth": True, "upgrade": None})
                        if mode == "complete":
                            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                            self.assertIn('"text":"Fixture response."', result.stdout)
                            self.assertIn('"type":"turn.completed"', result.stdout)
                        else:
                            self.assertNotEqual(result.returncode, 0, result.stdout)
                            self.assertNotIn('"type":"turn.completed"', result.stdout)
                finally:
                    server.shutdown(); server.server_close()

    @unittest.skipUnless(BROKER_EXE.exists(), "build the broker before startup lifecycle checks")
    def test_powershell_broker_start_owner_transfer_shutdown_and_legacy_migration(self):
        with tempfile.TemporaryDirectory(dir=self.path) as temp:
            temp = Path(temp)
            bundle = temp / "bundle"; bundle.mkdir()
            profile = temp / "profile"; profile.mkdir()
            shutil.copy2(BROKER_EXE, bundle / "company-broker.exe")
            script = temp / "start.ps1"
            quote = lambda value: "'" + str(value).replace("'", "''") + "'"
            script.write_text("""$ErrorActionPreference='Stop'
Import-Module ([IO.Path]::Combine($PSHOME,'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'))
$tokens=$null; $errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile(SOURCE,[ref]$tokens,[ref]$errors)
foreach($node in $ast.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst]},$false)) { . ([scriptblock]::Create($node.Extent.Text)) }
[IO.File]::WriteAllText(LEGACY,(ConvertFrom-SecureString (ConvertTo-SecureString 'fixture-legacy-credential' -AsPlainText -Force)))
$provider=[pscustomobject]@{BaseUrl='https://api.openai.com/v1'; DefaultModel='gpt-6.1-sol'; ProviderId='OpenAI'; SensitiveModelCatalogUrl='https://catalog.example.test/models?fixture_private=synthetic'}
$session=Start-CompanyBroker BUNDLE PROFILE $provider $false
Invoke-CompanyBrokerAdmin $session @{op='owner';pid=OWNER}
Write-Output 'READY'
""".replace("SOURCE", quote(ROOT / "client/Start-Company.ps1")).replace("LEGACY", quote(profile / "xingchi-key.dpapi")).replace("BUNDLE", quote(bundle)).replace("PROFILE", quote(profile)).replace("OWNER", str(os.getpid())))
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(script)], capture_output=True, text=True, timeout=25)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("READY", result.stdout)
            session = json.loads((profile / "broker-session.json").read_text())
            self.assertFalse(list(profile.glob('.provider-start-*.dpapi')))
            command = subprocess.run(['powershell.exe', '-NoProfile', '-Command', '(Get-CimInstance Win32_Process -Filter "ProcessId=' + str(session['pid']) + '").CommandLine'], capture_output=True, text=True, check=True).stdout
            self.assertNotIn('fixture_private', command)
            self.assertNotIn('fixture_private', (profile / 'broker-session.json').read_text())
            def admin(body):
                request = urllib.request.Request(session["adminUrl"], json.dumps(body).encode(), {"Authorization": "Bearer " + session["token"], "Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=5) as response:
                    return json.loads(response.read())
            try:
                view = admin({"op": "state", "model": "gpt-6.1-sol"})
                self.assertNotIn("fixture-legacy-credential", json.dumps(view))
                self.assertIn("Primary key", json.dumps(view))
                self.assertTrue((profile / "api-keys.dpapi").exists())
            finally:
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
                kernel.OpenProcess.restype = ctypes.c_void_p
                kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                handle = kernel.OpenProcess(0x100000, 0, session["pid"])
                try:
                    admin({"op": "shutdown"})
                    self.assertTrue(handle)
                    self.assertEqual(kernel.WaitForSingleObject(handle, 5000), 0)
                finally:
                    if handle:
                        kernel.CloseHandle(handle)

    def test_powershell_syntax_and_broker_functions(self):
        script = ROOT / "client/Start-Company.ps1"
        command = "$errors=$null; $tokens=$null; [void][Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$tokens,[ref]$errors); if ($errors.Count) { $errors | ForEach-Object { $_.Message }; exit 1 }"
        # -File is unnecessary; pass the literal path inside a single-quoted PS string.
        command = command.replace("$args[0]", "'" + str(script).replace("'", "''") + "'")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_private_catalog_envelope_acl_and_failure_cleanup(self):
        with tempfile.TemporaryDirectory(dir=self.path) as temp:
            temp = Path(temp); bundle = temp / 'bundle'; bundle.mkdir(); profile = temp / 'profile'; profile.mkdir()
            capture = temp / 'capture.json'; source = temp / 'Capture.cs'
            source.write_text(r'''
using System;using System.IO;using System.Linq;using System.Security.AccessControl;using System.Security.Cryptography;using System.Security.Principal;using System.Text;using System.Web.Script.Serialization;
public static class Capture {
 public static int Main(string[] args) {
  string path=args[Array.IndexOf(args,"--provider-settings-file")+1];
  string json=Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(path),null,DataProtectionScope.CurrentUser));
  var data=new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,string>>(json);
  var acl=File.GetAccessControl(path);var current=WindowsIdentity.GetCurrent().User;var system=new SecurityIdentifier("S-1-5-18");
  bool privateAcl=acl.AreAccessRulesProtected && acl.GetOwner(typeof(SecurityIdentifier)).Equals(current);
  foreach(FileSystemAccessRule r in acl.GetAccessRules(true,true,typeof(SecurityIdentifier))) if(!r.IdentityReference.Equals(current)&&!r.IdentityReference.Equals(system))privateAcl=false;
  File.WriteAllText(Environment.GetEnvironmentVariable("CUBE_CATALOG_CAPTURE"),new JavaScriptSerializer().Serialize(new {privateAcl=privateAcl,catalogCorrect=data["modelCatalogUrl"]=="https://catalog.example.test/models?access=synthetic%2Fvalue%26tail",argvPrivate=!String.Join(" ",args).Contains("access=")}));
  return 1;
 }
}
''')
            subprocess.run([str(CSC), '/nologo', '/target:winexe', '/r:System.Core.dll', '/r:System.Security.dll', '/r:System.Web.Extensions.dll', '/out:' + str(bundle / 'company-broker.exe'), str(source)], check=True, capture_output=True)
            quote = lambda p: "'" + str(p).replace("'", "''") + "'"
            script = temp / 'start.ps1'
            script.write_text("""$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile(SOURCE,[ref]$tokens,[ref]$errors)
foreach($node in $ast.FindAll({param($n)$n -is [Management.Automation.Language.FunctionDefinitionAst]},$false)){. ([scriptblock]::Create($node.Extent.Text))}
$provider=[pscustomobject]@{BaseUrl='https://api.xingchiapi.com/v1';DefaultModel='fixture-model';ProviderId='OpenAI';SensitiveModelCatalogUrl='https://catalog.example.test/models?access=synthetic%2Fvalue%26tail'}
try {$s=Start-CompanyBroker BUNDLE PROFILE $provider $false;throw 'Unexpected startup'} catch {if($_.Exception.Message -notlike 'The local API key manager could not start*'){throw}}
""".replace('SOURCE', quote(ROOT / 'client/Start-Company.ps1')).replace('BUNDLE', quote(bundle)).replace('PROFILE', quote(profile)))
            result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(script)], env=dict(os.environ, CUBE_CATALOG_CAPTURE=str(capture)), capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(capture.read_text()), {'privateAcl': True, 'catalogCorrect': True, 'argvPrivate': True})
            self.assertFalse(list(profile.glob('.provider-start-*.dpapi')))
            self.assertNotIn('synthetic%2Fvalue', result.stdout + result.stderr)

    @unittest.skipUnless(BROKER_EXE.exists(), "build the broker before full startup fixture checks")
    def test_full_powershell_start_opens_with_empty_library_then_manager_adds_primary(self):
        self.check_full_powershell_start()

    @unittest.skipUnless(BROKER_EXE.exists(), "build the broker before full startup fixture checks")
    def test_full_powershell_start_allows_omitted_model_without_inventing_one(self):
        self.check_full_powershell_start(omit_model=True)

    def test_full_powershell_start_explicitly_repairs_116_openai_provider_before_broker(self):
        self.check_full_powershell_start(repair_provider=True)

    def test_full_powershell_start_automatically_corrects_exact_116_provider_default(self):
        self.check_full_powershell_start(repair_provider="automatic")

    def test_full_powershell_start_restores_system_drive_after_restricted_update(self):
        self.check_full_powershell_start(missing_system_drive=True)

    def check_full_powershell_start(self, omit_model=False, repair_provider=False, missing_system_drive=False):
        """Run the real entry script with an isolated profile and a windowless app probe."""
        with tempfile.TemporaryDirectory(dir=self.path) as temporary:
            temp = Path(temporary)
            bundle = temp / "bundle"
            profile = temp / "new-company-profile"
            log, stop = temp / "launch.json", temp / "stop"
            stdout_path, stderr_path = temp / "startup.stdout", temp / "startup.stderr"
            files = {
                "Start-Company.ps1": ROOT / "client/Start-Company.ps1",
                "Company-ProfileRepair.ps1": ROOT / "client/Company-ProfileRepair.ps1",
                "company-config.toml": ROOT / "client/company-config.toml",
                "company-broker.exe": BROKER_EXE,
                "company-cli.exe": self.bridge,
                "app/ChatGPT.exe": self.launch_probe,
                "app/resources/codex.exe": self.probe,
                "primary-runtime/dependencies/python/python.exe": self.launch_probe,
            }
            for relative, source in files.items():
                target = bundle / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            if omit_model:
                template = bundle / "company-config.toml"
                template.write_text(re.sub(r'^model\s*=.*\n', '', template.read_text(), count=1, flags=re.M))
            if repair_provider:
                config = profile / "Home/.codex/config.toml"
                config.parent.mkdir(parents=True)
                faulty = (bundle / "company-config.toml").read_text().replace("api.xingchiapi.com", "api.openai.com").replace('name = "Xingchi"', 'name = "OpenAI"')
                faulty = faulty.replace("supports_websockets = false\n", "")
                config.write_text(faulty)
                history = profile / "Home/.codex/history-fixture.jsonl"
                history.write_text("synthetic-history-fixture\n")
            for relative in ("app/resources/app.asar", "compaction-settings.json", "primary-runtime/runtime.json", "primary-runtime/dependencies/node/bin/node.exe"):
                target = bundle / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("{}")
            manifest = {"schema": 1, "package": "ChatGPT-Company", "version": "1.1.8", "files": [
                {"path": str(path.relative_to(bundle)).replace("\\", "/"), "bytes": path.stat().st_size,
                 "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in bundle.rglob("*") if path.is_file()]}
            (bundle / "PACKAGE-MANIFEST.json").write_text(json.dumps(manifest))
            env = dict(os.environ, CUBE_FIXTURE_PYTHON=os.sys.executable,
                       CUBE_LAUNCH_PROBE_LOG=str(log), CUBE_LAUNCH_PROBE_STOP=str(stop),
                       OPENAI_API_KEY="fixture-parent-credential-must-not-be-used")
            for name in ("CUBE_GPT_BROKER_SESSION", "CUBE_GPT_PROVIDER_ID"):
                env.pop(name, None)
            if missing_system_drive:
                env = {name: value for name, value in env.items() if name.upper() != "SYSTEMDRIVE"}
            session = None
            def admin(payload):
                request = urllib.request.Request(session["adminUrl"], json.dumps(payload).encode(), {"Authorization": "Bearer " + session["token"], "Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=5) as response:
                    return json.loads(response.read())
            try:
                arguments = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(bundle / "Start-Company.ps1"), "-SkipUpdate", "-CompanyDataDirectory", str(profile)]
                if repair_provider is True:
                    arguments.append("-RepairXingchiProvider")
                # The fixture app intentionally outlives the bootstrap while the
                # test exercises broker ownership and state. A captured pipe can
                # be inherited by that child and keep communicate() waiting for
                # the child, so give startup a private file sink instead.
                with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
                    result = subprocess.run(arguments, env=env, stdout=stdout, stderr=stderr, text=True, timeout=35)
                startup_output = stdout_path.read_text(encoding="utf-8") + stderr_path.read_text(encoding="utf-8")
                self.assertEqual(result.returncode, 0, startup_output)
                deadline = time.monotonic() + 5
                while not log.exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertTrue(log.exists(), "The app process was not launched.")
                observed = json.loads(log.read_text())
                if missing_system_drive:
                    self.assertEqual(observed["systemDrive"].lower(), observed["windowsDrive"].lower())
                session = json.loads((profile / "broker-session.json").read_text())
                self.assertTrue(observed["hasLocalCapability"])
                self.assertEqual(observed["provider"], "OpenAI")
                self.assertEqual(Path(observed["codexHome"]), profile / "Home/.codex")
                self.assertEqual(Path(observed["profile"]), profile / "Profile")
                self.assertEqual(observed["args"], ["--user-data-dir=" + str(profile / "Profile")])
                if omit_model:
                    config = tomllib.loads((profile / "Home/.codex/config.toml").read_text())
                    self.assertNotIn("model", config, "Startup must preserve the runtime's model selection.")
                if repair_provider:
                    fixed = tomllib.loads((profile / "Home/.codex/config.toml").read_text())
                    self.assertEqual(fixed["model_providers"]["OpenAI"]["base_url"], "https://api.xingchiapi.com/v1")
                    self.assertEqual(fixed["model_providers"]["OpenAI"]["model_catalog_url"], "https://api.xingchiapi.com/v1/models")
                    self.assertEqual(fixed["model_provider"], "OpenAI")
                    self.assertEqual(history.read_text(), "synthetic-history-fixture\n")
                    self.assertTrue(list((profile / "Home/.codex").glob("config.toml.company-*.dpapi")))
                    # Read only synthetic local DPAPI test state; no real keys.
                    decode = "Add-Type -AssemblyName System.Security;[Console]::Out.Write([Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes('" + str(profile / "api-keys.dpapi").replace("'", "''") + "'),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)))"
                    library = json.loads(subprocess.run(["powershell.exe", "-NoProfile", "-Command", decode], capture_output=True, text=True, check=True).stdout)
                    self.assertEqual(library["endpoint"], "https://api.xingchiapi.com/v1")
                view = admin({"op": "state", "model": "gpt-6.1-sol"})
                self.assertEqual(view["keys"], [])
                self.assertIsNone(view["pool"]["primaryId"])
                self.assertEqual(view["pool"]["fallbackIds"], [])
                if not omit_model:
                    with urllib.request.urlopen(urllib.request.Request(session['baseUrl'] + '/model-catalog',
                            headers={'Authorization': 'Bearer ' + session['token']}), timeout=5) as response:
                        listed = json.load(response)['models']
                    self.assertEqual(listed, [], 'Managed providers list only models returned by saved-key catalogs.')
                    self.assertEqual(admin({'op': 'state', 'model': 'gpt-6.3-astra'})['keys'], [])
                self.assertTrue((profile / "api-keys.dpapi").exists())
                self.assertFalse((profile / "openai-api-key.dpapi").exists())
                self.assertTrue(view['detectProviders'])
                # Never consent to probing the production registry from an
                # offline startup fixture. Local three-provider tests cover the
                # complete consent, detection and save path.
                with self.assertRaises(urllib.error.HTTPError) as rejected:
                    admin({"op": "add", "model": "gpt-6.1-sol", "name": "No consent", "key": "fixture-first-manager-key", "detectConsent": False})
                self.assertEqual(rejected.exception.code, 400)
                self.assertEqual(admin({"op": "state", "model": "gpt-6.1-sol"})['keys'], [])
                self.assertNotIn("fixture-parent-credential-must-not-be-used", startup_output + log.read_text())
            finally:
                session_path = profile / "broker-session.json"
                if session_path.exists():
                    session = json.loads(session_path.read_text())
                    try:
                        admin({"op": "shutdown"})
                    except OSError:
                        pass
                stop.touch()
                # Give our app and its local manager time to release fixture files.
                time.sleep(.5)


if __name__ == "__main__":
    unittest.main()
