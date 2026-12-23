/* Cube-GPT 1.1.9: native-only authenticated credential-management bridge. */
(() => {
  'use strict';
  const { app, dialog, ipcMain } = require('electron');
  const fs = require('node:fs');
  const http = require('node:http');
  function bootstrapDirectLaunch() {
    if (process.env.CUBE_GPT_BROKER_SESSION) return;
    if (process.platform !== 'win32' || app.isReady()) throw Error('Cube-GPT could not initialize direct startup.');
    const path = require('node:path');
    const { spawnSync } = require('node:child_process');
    const appDirectory = path.dirname(process.execPath);
    const bundle = path.resolve(appDirectory, '..');
    const expectedApp = path.join(bundle, 'app', 'ChatGPT.exe');
    const localAppData = process.env.LOCALAPPDATA;
    const configuredCompanyData = process.env.CUBE_GPT_COMPANY_DATA;
    const companyData = configuredCompanyData && path.isAbsolute(configuredCompanyData) ? path.resolve(configuredCompanyData) : localAppData && path.join(localAppData, 'ChatGPT-Company-Xingchi');
    const profile = companyData && path.join(companyData, 'Profile');
    const runtime = path.join(bundle, 'primary-runtime');
    const script = path.join(bundle, 'Start-Company.ps1');
    const samePath = (left, right) => path.resolve(left).toLowerCase() === path.resolve(right).toLowerCase();
    if (!samePath(process.execPath, expectedApp) || !companyData || !fs.existsSync(script)) {
      throw Error('Cube-GPT could not verify this app package for direct startup.');
    }
    // Claim the same profile lock used by the host before starting a broker.
    // A second shortcut launch forwards to the first window, even during setup.
    fs.mkdirSync(profile, { recursive: true });
    app.setPath('userData', profile);
    if (!app.requestSingleInstanceLock({ startupTask: false })) {
      app.exit(0);
      return false;
    }
    const args = process.argv.slice(1);
    let profileArgument = null;
    for (let index = 0; index < args.length; index++) {
      const match = /^--user-data-dir(?:=(.*))?$/i.exec(args[index]);
      if (!match) continue;
      const value = match[1] === undefined ? args[++index] : match[1];
      if (profileArgument !== null || typeof value !== 'string' || !path.isAbsolute(value) || !samePath(value, profile)) {
        throw Error('Cube-GPT received a conflicting company profile argument.');
      }
      profileArgument = value;
    }
    const relaunch = executable => {
      process.env.CUBE_GPT_COMPANY_DATA = companyData;
      app.relaunch({ execPath: executable, args: profileArgument === null ? [...args, '--user-data-dir=' + profile] : args });
      app.releaseSingleInstanceLock();
      app.exit(0);
      return false;
    };
    // A real command-line profile makes script reopening observable to Windows.
    // Do this before creating a broker owned by the initial process.
    if (profileArgument === null) return relaunch(process.execPath);
    const powershell = path.join(process.env.SystemRoot || path.win32.join('C:', 'Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
    const environment = { ...process.env };
    for (const name of ['CUBE_GPT_BROKER_SESSION', 'CUBE_GPT_PROVIDER_ID', 'CUBE_GPT_COMPANY_DATA']) delete environment[name];
    const result = spawnSync(powershell, ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', script, '-SkipUpdate', '-DirectLaunchBootstrap', '-OwnerProcessId', String(process.pid), '-CompanyDataDirectory', companyData], {
      cwd: bundle, env: environment, windowsHide: true, encoding: 'utf8', timeout: 900000, maxBuffer: 2 * 1024 * 1024
    });
    if (result.error?.code === 'ETIMEDOUT') throw Error('Windows took too long to verify the app files. Check available disk space and try opening Cube-GPT again.');
    if (result.error || result.status !== 0) throw Error('Cube-GPT could not prepare its local profile for direct startup.');
    const marker = (result.stdout || '').split(/\r?\n/).reverse().find(line => line.startsWith('{"marker":"CUBE_GPT_DIRECT_BOOTSTRAP"'));
    let bootstrap;
    try { bootstrap = JSON.parse(marker || ''); } catch { throw Error('Cube-GPT could not verify its direct-start profile.'); }
    if (!bootstrap || bootstrap.marker !== 'CUBE_GPT_DIRECT_BOOTSTRAP' ||
        !samePath(bootstrap.companyData, companyData) || !samePath(bootstrap.profile, profile)) {
      throw Error('Cube-GPT returned invalid direct-start settings.');
    }
    if (bootstrap.action === 'relaunch') {
      if (typeof bootstrap.bundle !== 'string' || !path.isAbsolute(bootstrap.bundle) || samePath(bootstrap.bundle, bundle)) {
        throw Error('Cube-GPT returned an invalid cached app.');
      }
      const executable = path.join(bootstrap.bundle, 'app', 'ChatGPT.exe');
      const stat = fs.lstatSync(executable);
      if (!stat.isFile() || stat.isSymbolicLink()) throw Error('Cube-GPT returned an invalid cached app.');
      return relaunch(executable);
    }
    const sessionPath = path.join(companyData, 'broker-session.json');
    if (bootstrap.action !== 'ready' || !samePath(bootstrap.bundle, bundle) ||
        !samePath(bootstrap.companyData, companyData) || !samePath(bootstrap.profile, profile) ||
        !samePath(bootstrap.runtime, runtime) ||
        typeof bootstrap.providerId !== 'string' || !bootstrap.providerId || bootstrap.providerId.length > 128 ||
        typeof bootstrap.managedKeyManager !== 'boolean' ||
        (bootstrap.managedKeyManager ? !samePath(bootstrap.sessionPath, sessionPath) : bootstrap.sessionPath !== null)) {
      throw Error('Cube-GPT returned invalid direct-start settings.');
    }
    let session = null;
    if (bootstrap.managedKeyManager) {
      const stat = fs.lstatSync(sessionPath);
      if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 16384) throw Error('Cube-GPT key manager session is invalid.');
      try { session = JSON.parse(fs.readFileSync(sessionPath, 'utf8').replace(/^\uFEFF/, '')); }
      catch { throw Error('Cube-GPT key manager session is invalid.'); }
      const adminUrl = new URL(session.adminUrl);
      if (adminUrl.protocol !== 'http:' || adminUrl.hostname !== '127.0.0.1' || !/^\d+$/.test(adminUrl.port) || adminUrl.pathname !== '/admin' ||
          adminUrl.username || adminUrl.password || adminUrl.search || adminUrl.hash || typeof session.token !== 'string' || !/^[A-Za-z0-9_\-+/=]{24,256}$/.test(session.token)) {
        throw Error('Cube-GPT key manager session is invalid.');
      }
    }
    const home = path.join(companyData, 'Home');
    const runtimeBins = [
      ['dependencies', 'node', 'bin'], ['dependencies', 'python'], ['dependencies', 'python', 'Scripts'],
      ['dependencies', 'native', 'git', 'cmd'], ['dependencies', 'native', 'powershell'],
      ['dependencies', 'native', 'poppler', 'Library', 'bin'], ['dependencies', 'native', 'tectonic']
    ].map(parts => path.join(runtime, ...parts));
    process.env.USERPROFILE = home;
    process.env.HOME = home;
    process.env.CODEX_HOME = path.join(home, '.codex');
    process.env.CODEX_ELECTRON_USER_DATA_PATH = profile;
    process.env.COMPANY_REAL_CODEX = path.join(bundle, 'app', 'resources', 'codex.exe');
    process.env.CODEX_CLI_PATH = path.join(bundle, 'company-cli.exe');
    process.env.COMPANY_COMPACTION_STATE_DIR = path.join(companyData, 'Compaction');
    process.env.CUBE_GPT_COMPANY_DATA = companyData;
    if (session) {
      process.env.CUBE_GPT_BROKER_SESSION = sessionPath;
      process.env.CUBE_GPT_PROVIDER_ID = bootstrap.providerId;
      process.env.OPENAI_API_KEY = session.token;
    }
    process.env.PATH = runtimeBins.join(';') + ';' + (process.env.PATH || '');
  }
  try { if (bootstrapDirectLaunch() === false) return; }
  catch (error) {
    try { dialog.showErrorBox('Cube-GPT could not start', error.message || 'Direct startup failed.'); } catch { }
    app.exit(1);
    return;
  }
  const channel = 'cube-gpt:keys';
  const operations = new Set(['state', 'add', 'rename', 'replace', 'assign', 'enable', 'primary', 'order', 'remove', 'delete', 'fallback', 'parallel', 'discover', 'cancel', 'retry', 'claim-context', 'release-context']);
  function trustedFrame(event) {
    if (!event.senderFrame || event.senderFrame !== event.sender.mainFrame) return false;
    try {
      const url = new URL(event.senderFrame.url);
      return url.protocol === 'app:' && url.hostname === '-' && !url.username && !url.password && !url.port &&
        ['/index.html', '/detached-window.html'].includes(url.pathname);
    } catch { return false; }
  }
  function validate(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input) || !operations.has(input.op)) throw Error('Unsupported API key operation.');
    const body = { op: input.op };
    for (const field of ['model', 'id', 'name', 'key', 'requestId', 'contextId', 'keyId', 'expectedRevision']) {
      if (input[field] !== undefined) {
        if (typeof input[field] !== 'string' || input[field].length > (field === 'key' ? 8192 : 512)) throw Error('Invalid API key request.');
        body[field] = input[field];
      }
    }
    for (const field of ['enabled', 'confirm', 'detectConsent']) {
      if (input[field] !== undefined) {
        if (typeof input[field] !== 'boolean') throw Error('Invalid API key request.');
        body[field] = input[field];
      }
    }
    if (input.ids !== undefined) {
      if (!Array.isArray(input.ids) || input.ids.length > 100 || input.ids.some(id => typeof id !== 'string' || id.length > 512)) throw Error('Invalid fallback order.');
      body.ids = input.ids;
    }
    return body;
  }
  async function request(body) {
    const sessionPath = process.env.CUBE_GPT_BROKER_SESSION;
    if (!sessionPath) throw Error('The API key manager is unavailable for this provider configuration.');
    const stat = fs.lstatSync(sessionPath);
    if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 16384) throw Error('Invalid key-manager session.');
    const session = JSON.parse(fs.readFileSync(sessionPath, 'utf8').replace(/^\uFEFF/, ''));
    const url = new URL(session.adminUrl);
    if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || !/^\d+$/.test(url.port) || url.pathname !== '/admin' ||
        url.username || url.password || url.search || url.hash || typeof session.token !== 'string' || !/^[A-Za-z0-9_\-+/=]{24,256}$/.test(session.token)) {
      throw Error('Invalid key-manager session.');
    }
    const payload = JSON.stringify(body);
    return new Promise((resolve, reject) => {
      const req = http.request(url, { method: 'POST', headers: { Authorization: `Bearer ${session.token}`, 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) } }, res => {
        let length = 0;
        const chunks = [];
        res.on('data', chunk => {
          length += chunk.length;
          if (length > 1048576) { res.destroy(); reject(Error('Key-manager response is too large.')); }
          else chunks.push(chunk);
        });
        res.on('error', () => reject(Error('The key-manager connection closed.')));
        res.on('end', () => {
          try {
            const value = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            if (value.error) reject(Error(typeof value.error.message === 'string' ? value.error.message : 'The key-manager request failed.'));
            else if (res.statusCode < 200 || res.statusCode >= 300) reject(Error('The key-manager request failed.'));
            else resolve(value);
          } catch { reject(Error('The key manager returned an invalid response.')); }
        });
      });
      req.setTimeout(15000, () => req.destroy());
      req.on('error', () => reject(Error('The API key manager is unavailable. Restart Cube-GPT and try again.')));
      req.end(payload);
    });
  }
  ipcMain.handle(channel, async (event, input) => {
    if (!trustedFrame(event)) return { error: { message: 'API key management is available only in the Cube-GPT app.' } };
    try { return await request(validate(input)); }
    catch (error) { return { error: { message: error.message || 'The API key request failed.' } }; }
  });
})();
