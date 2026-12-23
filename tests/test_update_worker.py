"""Real Windows helper handoff/cancellation; no personal profile or network.

Owner/nonce handoff uses a staging stub. Cancellation exercises the production
staging coordinator/finally cleanup with locally signed packages and controlled
download/extraction pauses. This is not actual Electron restart verification.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
PS = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
CSC = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


@unittest.skipUnless(os.name == 'nt' and PS.exists() and CSC.exists(), 'Windows process helper required')
class UpdateWorkerTests(unittest.TestCase):
    def test_native_bridge_supplies_windows_drive_without_forwarding_credentials(self):
        with tempfile.TemporaryDirectory(prefix='cube-update-environment-') as directory:
            root = Path(directory)
            bridge = root / 'company-cli.exe'
            subprocess.run([str(CSC), '/nologo', '/target:winexe', '/r:System.Web.Extensions.dll',
                            '/out:' + str(bridge), str(ROOT / 'publisher/compaction/CompanyCli.cs')],
                           check=True, capture_output=True)
            (root / 'Company-UpdateWorker.ps1').write_text('''param([string]$InstallRoot,[string]$CompanyDataDirectory,[int]$AppProcessId)
$blocked=$false
foreach($name in @('OPENAI_API_KEY','GH_TOKEN','GITHUB_TOKEN','CUBE_GPT_BROKER_SESSION')) {
 if ([Environment]::GetEnvironmentVariable($name,'Process')) { $blocked=$true }
}
[Console]::Out.WriteLine((ConvertTo-Json @{drive=$env:SystemDrive;windowsDrive=[IO.Path]::GetPathRoot([Environment]::SystemDirectory).TrimEnd([char]92);credentialsPresent=$blocked} -Compress))
''', encoding='utf-8')
            for drive in (None, os.environ.get('SystemDrive', Path(os.environ['SystemRoot']).anchor.rstrip(chr(92)))):
                with self.subTest(system_drive=drive):
                    env = {name: value for name, value in os.environ.items() if name.lower() != 'systemdrive'}
                    if drive is not None:
                        env['SystemDrive'] = drive
                    for name in ('OPENAI_API_KEY', 'GH_TOKEN', 'GITHUB_TOKEN', 'CUBE_GPT_BROKER_SESSION'):
                        env[name] = 'synthetic-must-not-reach-worker'
                    result = subprocess.run([str(bridge), '--update-worker', str(root / 'profile'), str(os.getpid())],
                                            input='', capture_output=True, text=True, env=env,
                                            timeout=30, creationflags=FLAGS)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    observed = json.loads(result.stdout)
                    self.assertTrue(observed['drive'])
                    self.assertEqual(observed['drive'].lower(), observed['windowsDrive'].lower())
                    self.assertFalse(observed['credentialsPresent'])

    @contextmanager
    def fixture(self):
        with tempfile.TemporaryDirectory(prefix='cube-update-worker-') as directory:
            root = Path(directory)
            install, target, profile = root / 'old bundle', root / 'new bundle', root / 'company profile'
            (install / 'app').mkdir(parents=True)
            target.mkdir(); (profile / 'Profile').mkdir(parents=True)
            (profile / 'history.fixture').write_text('synthetic history must stay unchanged')
            source = root / 'Host.cs'
            source.write_text('class Host { static void Main() { System.Threading.Thread.Sleep(System.Threading.Timeout.Infinite); } }')
            executable = install / 'app/ChatGPT.exe'
            subprocess.run([str(CSC), '/nologo', '/target:winexe', '/out:' + str(executable), str(source)], check=True, capture_output=True)
            shutil.copy2(ROOT / 'client/Company-UpdateWorker.ps1', install)
            for location, version in [(install, '1.1.7'), (target, '1.1.8')]:
                (location / 'update-settings.json').write_text(json.dumps({'schema': 1, 'repository': 'CubeixRop/chatgpt-company-releases', 'version': version, 'checkIntervalHours': 6}))
            (target / 'Start-Company.ps1').write_text('''param([switch]$SkipUpdate,[string]$CompanyDataDirectory)
if (-not $SkipUpdate) { exit 2 }
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'launched.json'),(ConvertTo-Json @{profile=$CompanyDataDirectory;skip=[bool]$SkipUpdate} -Compress))
''')
            yield root, install, target, profile, executable

    def start(self, root, install, profile, executable):
        owner = subprocess.Popen([str(executable)], creationflags=FLAGS)
        env = {**os.environ, 'LOCALAPPDATA': str(root / 'local')}
        worker = subprocess.Popen([str(PS), '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(install / 'Company-UpdateWorker.ps1'), '-InstallRoot', str(install), '-CompanyDataDirectory', str(profile), '-AppProcessId', str(owner.pid)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, creationflags=FLAGS)
        return owner, worker

    def stop(self, owner, worker):
        for process in (worker, owner):
            if process and process.poll() is None:
                process.terminate(); process.communicate(timeout=5)

    def test_only_matching_native_ack_and_exact_owner_exit_allow_relaunch(self):
        with self.fixture() as (root, install, target, profile, executable):
            updater = (ROOT / 'client/Company-Update.ps1').read_text('utf-8-sig')
            updater += '''
function Get-CompanyLaunchBundle {
 param([string]$InstallRoot,[switch]$Force,[switch]$StageOnly,[scriptblock]$Progress)
 if (-not $Force -or -not $StageOnly) { throw 'Must use forced live staging' }
 & $Progress 'checking' $null
 & $Progress 'downloading' '1.1.8'
 & $Progress 'verifying' '1.1.8'
 & $Progress 'ready' '1.1.8'
 return '%s'
}
''' % str(target).replace("'", "''")
            (install / 'Company-Update.ps1').write_text(updater, 'utf-8')
            for action in ('ack', 'slow-shutdown-ack', 'owner-exit-before-ack', 'normal-close', 'cancel-ready', 'cancel-stale-ack', 'wrong-ack'):
                with self.subTest(action=action):
                    marker = target / 'launched.json'; marker.unlink(missing_ok=True)
                    owner, worker = self.start(root, install, profile, executable)
                    try:
                        messages = [json.loads(worker.stdout.readline()) for _ in range(4)]
                        self.assertEqual([v['state'] for v in messages], ['checking', 'downloading', 'verifying', 'ready'])
                        nonce = messages[-1]['nonce']; self.assertRegex(nonce, '^[a-f0-9]{32}$')
                        self.assertFalse(marker.exists(), 'No relaunch while old app still runs')
                        if action == 'slow-shutdown-ack':
                            # Keep the exact native owner and pipe alive beyond
                            # the former 30-second helper deadline.
                            time.sleep(31)
                            self.assertIsNone(worker.poll(), 'Valid slow shutdown must retain its restart helper')
                            self.assertFalse(marker.exists())
                        if action == 'owner-exit-before-ack':
                            owner.terminate(); owner.wait(timeout=5)
                            time.sleep(1)
                            self.assertIsNone(worker.poll(), 'Owner exit must allow the final control acknowledgement to drain')
                        if action in ('ack', 'slow-shutdown-ack', 'owner-exit-before-ack'):
                            worker.stdin.write('restart:' + nonce + '\n'); worker.stdin.flush()
                        elif action == 'cancel-ready':
                            worker.stdin.write('cancel\n'); worker.stdin.flush()
                        elif action == 'cancel-stale-ack':
                            worker.stdin.write('cancel\nrestart:' + nonce + '\n'); worker.stdin.flush()
                        elif action == 'wrong-ack':
                            worker.stdin.write('restart:' + ('0' * 32) + '\n'); worker.stdin.flush()
                        worker.stdin.close(); worker.stdin = None
                        owner.terminate(); owner.wait(timeout=5)
                        output, error = worker.communicate(timeout=15)
                        self.assertEqual(worker.returncode, 0, error)
                        if action in ('ack', 'slow-shutdown-ack', 'owner-exit-before-ack'):
                            self.assertEqual(output, '')
                            self.assertEqual(json.loads(marker.read_text()), {'skip': True, 'profile': str(profile)})
                        else:
                            self.assertFalse(marker.exists(), 'User close/cancellation must never reopen the app')
                        self.assertEqual((profile / 'history.fixture').read_text(), 'synthetic history must stay unchanged')
                    finally:
                        self.stop(owner, worker)
            wrong = subprocess.run([str(PS), '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(install / 'Company-UpdateWorker.ps1'), '-InstallRoot', str(install), '-CompanyDataDirectory', str(profile), '-AppProcessId', str(os.getpid())], capture_output=True, text=True, timeout=15, creationflags=FLAGS)
            self.assertEqual(wrong.returncode, 1)
            self.assertEqual([json.loads(line)['state'] for line in wrong.stdout.splitlines()], ['unavailable'])

    def test_cancel_during_download_or_stage_cleans_only_its_temporary_files(self):
        for phase in ('download', 'stage'):
            with self.subTest(phase=phase), self.fixture() as (root, install, target, profile, executable):
                shutil.copy2(ROOT / 'client/Company-Update.ps1', install)
                test_source = (ROOT / 'tests/Test-CompanyUpdater.ps1').read_text('utf-8-sig')
                functions = test_source[test_source.index('function Put('):test_source.index('function Activate-Fixture(')]
                # Keep this cancellation fixture short enough for Python cleanup;
                # the updater suite independently exercises extended-length paths.
                functions = functions.replace("('very-long-runtime-subdirectory/' * 10)", "('very-long-runtime-subdirectory/' * 1)")
                setup = root / 'prepare.ps1'
                setup.write_text("param([string]$Install)\n$ErrorActionPreference='Stop'\n. (Join-Path $Install 'Company-Update.ps1')\nInitialize-CompanyUpdater\n$script:fixture=$Install\n$script:repo='CubeixRop/chatgpt-company-releases'\n$script:privateKey=New-Object Security.Cryptography.RSACryptoServiceProvider(2048,(New-Object Security.Cryptography.CspParameters(24)))\n$script:privateKey.PersistKeyInCsp=$false\n$script:publicXml=$script:privateKey.ToXmlString($false)\n" + functions + "\n$r=Fixture-Release '1.1.8'\nWrite-CompanyJson (Join-Path $Install 'remote-envelope.json') $r.Envelope\n[IO.File]::Copy($r.Archive,(Join-Path $Install 'remote.zip'))\n[IO.File]::WriteAllText((Join-Path $Install 'release-public-key.xml'),$script:publicXml)\n$script:privateKey.Dispose()\n", 'utf-8')
                subprocess.run([str(PS), '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(setup), '-Install', str(install)], check=True, capture_output=True, text=True, timeout=20, creationflags=FLAGS)
                override = '''
function Get-CompanyRelease($Settings,[string]$KeyXml,[switch]$Direct) {
 $envelope=Read-CompanyJson (Join-Path $PSScriptRoot 'remote-envelope.json')
 $payload=Get-CompanySignedPayload $envelope $KeyXml $Settings.repository
 return [pscustomobject]@{Payload=$payload;Envelope=$envelope;Url='https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.8/ChatGPT-Company-1.1.8-win-x64.zip'}
}
function Save-CompanyDownload([string]$Url,[string]$Destination,[long]$ExpectedBytes) {
 [IO.File]::Copy((Join-Path $PSScriptRoot 'remote.zip'),$Destination)
''' + ('''
 [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'paused.fixture'),$Destination)
 while($true) { [CompanyUpdater.Control]::ThrowIfCancelled(); Start-Sleep -Milliseconds 25 }
''' if phase == 'download' else '') + '\n}\n'
                if phase == 'stage':
                    override += '''
$script:realExpand=${function:Expand-CompanyArchive}
function Expand-CompanyArchive([string]$ZipPath,[string]$StageRoot,[string]$RootFolder) {
 & $script:realExpand $ZipPath $StageRoot $RootFolder
 [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'paused.fixture'),$StageRoot)
 while($true) { [CompanyUpdater.Control]::ThrowIfCancelled(); Start-Sleep -Milliseconds 25 }
}
'''
                with (install / 'Company-Update.ps1').open('a', encoding='utf-8') as stream:
                    stream.write(override)
                owner, worker = self.start(root, install, profile, executable)
                try:
                    pause = install / 'paused.fixture'
                    deadline = time.monotonic() + 20
                    while not pause.exists() and time.monotonic() < deadline:
                        if worker.poll() is not None:
                            self.fail(worker.communicate())
                        time.sleep(.025)
                    self.assertTrue(pause.exists(), 'Real coordinator reached the controlled phase')
                    temporary_path = Path(pause.read_text())
                    self.assertTrue(temporary_path.exists())
                    unrelated = temporary_path.parent / '.unrelated.fixture'; unrelated.write_text('preserve')
                    worker.stdin.write('cancel\n'); worker.stdin.flush(); worker.stdin.close(); worker.stdin = None
                    output, error = worker.communicate(timeout=15)
                    self.assertEqual(worker.returncode, 0, error)
                    self.assertFalse(temporary_path.exists(), 'Production finally removes its incomplete temp path')
                    self.assertEqual(unrelated.read_text(), 'preserve')
                    self.assertEqual(list((root / 'local').rglob('.download-*')), [])
                    self.assertEqual(list((root / 'local').rglob('.stage-*')), [])
                    self.assertFalse((target / 'launched.json').exists())
                    self.assertIsNone(owner.poll(), 'Cancellation never kills the app owner')
                finally:
                    self.stop(owner, worker)


if __name__ == '__main__':
    unittest.main()
