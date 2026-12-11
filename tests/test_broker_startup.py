"""Isolated launch-boundary checks. No provider or billable requests are sent."""
import json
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
        self.assertEqual(override["model_catalog_url"], "http://127.0.0.1:18741/v1/models")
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
                        config = 'model="gpt-6.1-sol"\nmodel_provider="OpenAI"\n[model_providers.OpenAI]\nname="OpenAI"\nbase_url="https://api.openai.com/v1"\nwire_api="responses"\nenv_key="OPENAI_API_KEY"\nrequires_openai_auth=false\n[features]\napi_key_model_discovery=false\n[analytics]\nenabled=false\n'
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

    @unittest.skipUnless((ROOT / "broker/build/company-broker.exe").exists(), "build the broker before startup lifecycle checks")
    def test_powershell_broker_start_owner_transfer_shutdown_and_legacy_migration(self):
        with tempfile.TemporaryDirectory(dir=self.path) as temp:
            temp = Path(temp)
            bundle = temp / "bundle"; bundle.mkdir()
            profile = temp / "profile"; profile.mkdir()
            shutil.copy2(ROOT / "broker/build/company-broker.exe", bundle / "company-broker.exe")
            script = temp / "start.ps1"
            quote = lambda value: "'" + str(value).replace("'", "''") + "'"
            script.write_text("""$ErrorActionPreference='Stop'
Import-Module ([IO.Path]::Combine($PSHOME,'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'))
$tokens=$null; $errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile(SOURCE,[ref]$tokens,[ref]$errors)
foreach($node in $ast.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst]},$false)) { . ([scriptblock]::Create($node.Extent.Text)) }
[IO.File]::WriteAllText(LEGACY,(ConvertFrom-SecureString (ConvertTo-SecureString 'fixture-legacy-credential' -AsPlainText -Force)))
$provider=[pscustomobject]@{BaseUrl='https://api.openai.com/v1'; DefaultModel='gpt-6.1-sol'; ProviderId='OpenAI'}
$session=Start-CompanyBroker BUNDLE PROFILE $provider $false
Invoke-CompanyBrokerAdmin $session @{op='owner';pid=OWNER}
Write-Output 'READY'
""".replace("SOURCE", quote(ROOT / "client/Start-Company.ps1")).replace("LEGACY", quote(profile / "xingchi-key.dpapi")).replace("BUNDLE", quote(bundle)).replace("PROFILE", quote(profile)).replace("OWNER", str(os.getpid())))
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(script)], capture_output=True, text=True, timeout=25)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("READY", result.stdout)
            session = json.loads((profile / "broker-session.json").read_text())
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


if __name__ == "__main__":
    unittest.main()
