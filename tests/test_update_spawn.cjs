/* Actual bundled native update bridge, launched detached with redirected pipes.
 * No network, provider credential or installed app profile is used. The fixed
 * PowerShell sibling is a synthetic probe; full Electron update is a separate
 * integration check. Preserve evidence for Windows process-lifetime failures.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn, spawnSync } = require('node:child_process');
if (process.platform !== 'win32') { console.log('Windows-only native update bridge check skipped'); process.exit(0); }
if (process.argv[2] === '--parent') {
  const root = process.argv[3], action = process.argv[4];
  const child = spawn(path.join(root, 'company-cli.exe'), ['--update-worker', root, String(process.pid)], {
    cwd: root, windowsHide: true, detached: true, stdio: ['pipe', 'pipe', 'ignore'],
    env: { ...process.env, OPENAI_API_KEY: 'synthetic-must-be-stripped', GH_TOKEN: 'synthetic-must-be-stripped', CUBE_GPT_BROKER_SESSION: 'synthetic-must-be-stripped' }
  });
  let output = '', sent = false;
  child.stdout.on('data', chunk => {
    output += chunk.toString();
    if (output.includes('accepted')) process.exit(0);
    if (!sent && output.includes('ready')) {
      sent = true;
      if (action === 'close') { child.stdin.end(); process.exit(0); }
      child.stdin.end('restart:synthetic\n');
      if (action === 'immediate-ack') process.exit(0);
    }
  });
  child.on('error', () => process.exit(3));
  setTimeout(() => process.exit(4), 10000);
} else {
  (async () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cube-updater-native-bridge-'));
    try {
      const compiler = path.join(process.env.SystemRoot, 'Microsoft.NET/Framework64/v4.0.30319/csc.exe');
      const source = path.join(__dirname, '../publisher/compaction/CompanyCli.cs');
      const compile = spawnSync(compiler, ['/nologo', '/target:winexe', '/r:System.Web.Extensions.dll', '/out:' + path.join(root, 'company-cli.exe'), source], { windowsHide: true, encoding: 'utf8', timeout: 15000 });
      assert.equal(compile.error, undefined); assert.equal(compile.status, 0, compile.stdout + compile.stderr);
      const helper = `param([string]$InstallRoot,[string]$CompanyDataDirectory,[int]$AppProcessId)
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'entered.txt'),'entered')
if ($InstallRoot.TrimEnd([char]92) -ine $PSScriptRoot.TrimEnd([char]92) -or $CompanyDataDirectory.TrimEnd([char]92) -ine $PSScriptRoot.TrimEnd([char]92)) { exit 3 }
$clean=(-not $env:OPENAI_API_KEY -and -not $env:GH_TOKEN -and -not $env:CUBE_GPT_BROKER_SESSION)
[Console]::Out.WriteLine('ready'); [Console]::Out.Flush()
$line=[Console]::In.ReadLine()
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'received.txt'),[string]$line)
[Console]::Out.WriteLine('accepted'); [Console]::Out.Flush()
$deadline=[DateTime]::UtcNow.AddSeconds(5)
while ((Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue) -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 50 }
if (Get-Process -Id $AppProcessId -ErrorAction SilentlyContinue) { exit 4 }
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'result.json'),(ConvertTo-Json @{parentExited=$true;environmentClean=$clean;ack=($line -ceq 'restart:synthetic')} -Compress))
`;
      fs.writeFileSync(path.join(root, 'Company-UpdateWorker.ps1'), helper);
      // Keep a real helper present so rejection cannot pass only because the
      // sibling script is missing. Invalid roots must fail before launching it.
      for (const args of [[], [root], ['relative', '123'], ['C:relative', '123'], ['\\current-drive', '123'], ['/current-drive', '123'], [root, '0'], [root, '-1'], [root, '0123'], [root, '123', 'arbitrary-script.ps1']]) {
        const r = spawnSync(path.join(root, 'company-cli.exe'), ['--update-worker', ...args], { windowsHide: true, timeout: 15000 });
        assert.equal(r.error, undefined); assert.equal(r.status, 2, 'Malformed bridge arguments cannot select a command');
        assert.equal(fs.existsSync(path.join(root, 'entered.txt')), false, 'Invalid arguments never enter the sibling worker');
      }
      for (const action of ['ack', 'immediate-ack', 'close']) {
        for (const name of ['received.txt', 'result.json']) fs.rmSync(path.join(root, name), { force: true });
        const result = spawnSync(process.execPath, [__filename, '--parent', root, action], { windowsHide: true, stdio: 'ignore', timeout: 15000 });
        assert.equal(result.error, undefined); assert.equal(result.status, 0, 'Production native bridge reaches fixed helper');
        const deadline = Date.now() + 7000;
        while (!fs.existsSync(path.join(root, 'result.json')) && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 50));
        const evidence = JSON.parse(fs.readFileSync(path.join(root, 'result.json'), 'utf8'));
        assert.deepEqual(evidence, { environmentClean: true, parentExited: true, ack: action !== 'close' });
        fs.copyFileSync(path.join(root, 'result.json'), path.join(root, action + '-result.json'));
        assert.equal(fs.readFileSync(path.join(root, 'received.txt'), 'utf8'), action !== 'close' ? 'restart:synthetic' : '');
      }
      console.log('Native detached bridge survived parent exit, relayed ack and EOF, stripped secrets, and rejected malformed arguments.');
    } finally { console.log('Preserved native bridge evidence: ' + root); }
  })().catch(error => { console.error(error); process.exitCode = 1; });
}
