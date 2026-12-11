"""Real Windows helper/process handoff with an offline staging stub.

This checks the production worker's owner/path guards, wait and profile handoff.
It does not establish signed-package or actual Electron restart behavior; those
need the updater signature suite and packaged-app checks respectively.
"""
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


@unittest.skipUnless(os.name == 'nt' and PS.exists() and CSC.exists(), 'Windows process helper required')
class UpdateWorkerTests(unittest.TestCase):
    def test_waits_for_exact_owner_then_starts_selected_bundle_with_same_profile(self):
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
            for location, version in [(install, '1.1.7'), (target, '1.1.8')]:
                (location / 'update-settings.json').write_text(json.dumps({'schema': 1, 'repository': 'CubeixRop/chatgpt-company-releases', 'version': version, 'checkIntervalHours': 6}))
            marker = target / 'launched.json'
            (target / 'Start-Company.ps1').write_text('''param([switch]$SkipUpdate,[string]$CompanyDataDirectory)
if (-not $SkipUpdate) { exit 2 }
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'launched.json'),(ConvertTo-Json @{profile=$CompanyDataDirectory;skip=[bool]$SkipUpdate} -Compress))
''')
            owner = subprocess.Popen([str(executable)], creationflags=subprocess.CREATE_NO_WINDOW)
            worker = None
            try:
                worker = subprocess.Popen([str(PS), '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(install / 'Company-UpdateWorker.ps1'), '-InstallRoot', str(install), '-CompanyDataDirectory', str(profile), '-AppProcessId', str(owner.pid)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
                states = []
                for _ in range(4):
                    value = json.loads(worker.stdout.readline())
                    states.append(value['state'])
                self.assertEqual(states, ['checking', 'downloading', 'verifying', 'ready'])
                self.assertFalse(marker.exists(), 'No relaunch while old app process still runs')
                self.assertIsNone(worker.poll())
                owner.terminate(); owner.wait(timeout=5)
                output, error = worker.communicate(timeout=20)
                self.assertEqual(worker.returncode, 0, error)
                self.assertEqual(output, '')
                self.assertEqual(json.loads(marker.read_text()), {'skip': True, 'profile': str(profile)})
                self.assertEqual((profile / 'history.fixture').read_text(), 'synthetic history must stay unchanged')
                # A PID from a different executable must not reach staging or
                # reuse the otherwise valid company profile.
                wrong = subprocess.run([str(PS), '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', str(install / 'Company-UpdateWorker.ps1'), '-InstallRoot', str(install), '-CompanyDataDirectory', str(profile), '-AppProcessId', str(os.getpid())], capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(wrong.returncode, 1)
                self.assertEqual([json.loads(line)['state'] for line in wrong.stdout.splitlines()], ['unavailable'])
            finally:
                for process in (worker, owner):
                    if process and process.poll() is None:
                        process.terminate(); process.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
