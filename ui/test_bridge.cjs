/* Native bridge protocol checks. No provider calls or real credentials. */
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, 'main-bridge.js'), 'utf8');
const fakeToken = 'test-session-token-for-offline-test-only';
function setup(sessionOverrides = {}) {
  let handler, sent;
  const session = { adminUrl: 'http://127.0.0.1:12345/admin', token: fakeToken, ...sessionOverrides };
  const app = { isReady: () => false, setPath: () => {}, exit: code => { throw Error('Unexpected app exit ' + code); } };
  const context = {
    URL, Buffer, Set, Promise, JSON, Error,
    process: { env: { CUBE_GPT_BROKER_SESSION: 'test-session.json' } },
    require(name) {
      if (name === 'electron') return { app, dialog: { showErrorBox() {} }, ipcMain: { handle(channel, callback) { assert.equal(channel, 'cube-gpt:keys'); handler = callback; } } };
      if (name === 'node:fs') return { lstatSync() { return { isFile: () => true, isSymbolicLink: () => false, size: 200 }; }, readFileSync() { return JSON.stringify(session); } };
      if (name === 'node:http') return { request(url, options, receive) {
        const req = new EventEmitter(); req.setTimeout = () => {}; req.destroy = () => {};
        req.end = payload => {
          sent = { url: url.href, options, payload: JSON.parse(payload) };
          const res = new EventEmitter(); res.statusCode = 200; receive(res);
          queueMicrotask(() => { res.emit('data', Buffer.from(JSON.stringify({ keys: [{ name: 'Primary key', masked: '••••TEST' }], pool: { model: 'test-model' } }))); res.emit('end'); });
        };
        return req;
      } };
      throw Error(`Unexpected dependency ${name}`);
    }
  };
  vm.runInNewContext(source, context);
  const frame = { url: 'app://-/index.html' }, event = { senderFrame: frame, sender: { mainFrame: frame } };
  return { handler, event, sent: () => sent };
}
function setupDirectLaunch(output = null, lockAvailable = true) {
  let handler, captured, configuredProfile, appExit, shownError;
  const localAppData = path.win32.join('C:', 'Users', 'Fixture', 'AppData', 'Local');
  const bundle = path.win32.join('C:', 'Fixture', 'Cube-GPT', 'ChatGPT-Company');
  const companyData = path.win32.join(localAppData, 'ChatGPT-Company-Xingchi');
  const profile = path.win32.join(companyData, 'Profile');
  const sessionPath = path.win32.join(companyData, 'broker-session.json');
  const session = { adminUrl: 'http://127.0.0.1:12345/admin', token: fakeToken };
  const app = { isReady: () => false, setPath(name, value) { assert.equal(name, 'userData'); configuredProfile = value; }, exit(code) { appExit = code; } };
  const windowsRoot = path.win32.join('C:', 'Windows');
  app.requestSingleInstanceLock = () => { assert.equal(configuredProfile, profile); return lockAvailable; };
  const env = { LOCALAPPDATA: localAppData, SystemRoot: windowsRoot, PATH: path.win32.join(windowsRoot, 'System32'), OPENAI_API_KEY: 'fixture-custom-provider-key' };
  const success = JSON.stringify({ marker: 'CUBE_GPT_DIRECT_BOOTSTRAP', bundle, companyData, profile, runtime: path.win32.join(bundle, 'primary-runtime'), sessionPath, managedKeyManager: true, providerId: 'OpenAI' });
  const context = {
    URL, Buffer, Set, Promise, JSON, Error,
    process: { platform: 'win32', pid: 456, execPath: path.win32.join(bundle, 'app', 'ChatGPT.exe'), env },
    require(name) {
      if (name === 'electron') return { app, dialog: { showErrorBox(title, message) { shownError = { title, message }; } }, ipcMain: { handle(channel, callback) { assert.equal(channel, 'cube-gpt:keys'); handler = callback; } } };
      if (name === 'node:path') return path;
      if (name === 'node:child_process') return { spawnSync(file, args, options) { captured = { file, args, options }; return { status: 0, stdout: output === null ? success : output, error: null }; } };
      if (name === 'node:fs') return { mkdirSync(dir) { assert.equal(dir, profile); }, existsSync: () => true, lstatSync: () => ({ isFile: () => true, isSymbolicLink: () => false, size: 128 }), readFileSync: () => JSON.stringify(session) };
      if (name === 'node:http') return { request(url, options, receive) {
        const req = new EventEmitter(); req.setTimeout = () => {}; req.destroy = () => {};
        req.end = payload => { const res = new EventEmitter(); res.statusCode = 200; receive(res); queueMicrotask(() => { res.emit('data', Buffer.from(JSON.stringify({ keys: [] }))); res.emit('end'); }); };
        return req;
      } };
      throw Error('Unexpected dependency ' + name);
    }
  };
  vm.runInNewContext(source, context);
  const frame = { url: 'app://-/index.html' }, event = { senderFrame: frame, sender: { mainFrame: frame } };
  return { handler, event, captured: () => captured, env, configuredProfile: () => configuredProfile, appExit: () => appExit, shownError: () => shownError };
}
(async () => {
  let tested = 0;
  for (const url of ['https://example.com/index.html', 'app://evil/index.html', 'app://-/assets/a.html', 'file:///index.html', 'app://user@-/index.html']) {
    const test = setup(); test.event.senderFrame.url = url;
    assert.match((await test.handler(test.event, { op: 'state', model: 'test-model' })).error.message, /only/);
    assert.equal(test.sent(), undefined); tested++;
  }
  {
    const test = setup(); test.event.senderFrame = { url: 'app://-/index.html' };
    assert.ok((await test.handler(test.event, { op: 'state' })).error); assert.equal(test.sent(), undefined); tested++;
  }
  for (const input of [{ op: 'arbitrary-http', url: 'https://evil.invalid' }, { op: 'add', key: 'x'.repeat(8193) }, { op: 'enable', enabled: 'true' }, { op: 'order', ids: [1] }]) {
    const test = setup(); assert.ok((await test.handler(test.event, input)).error); assert.equal(test.sent(), undefined); tested++;
  }
  for (const adminUrl of ['http://localhost:12345/admin', 'https://127.0.0.1:12345/admin', 'http://127.0.0.1:12345/admin?redirect=evil', 'http://127.0.0.1:12345/other', 'http://user:pass@127.0.0.1:12345/admin']) {
    const test = setup({ adminUrl }); assert.ok((await test.handler(test.event, { op: 'state' })).error); assert.equal(test.sent(), undefined); tested++;
  }
  {
    const test = setup();
    const result = await test.handler(test.event, { op: 'state', model: 'test-model', url: 'https://evil.invalid', authorization: 'not-allowed' });
    assert.equal(test.sent().url, 'http://127.0.0.1:12345/admin');
    assert.equal(test.sent().options.headers.Authorization, `Bearer ${fakeToken}`);
    assert.deepEqual(test.sent().payload, { op: 'state', model: 'test-model' });
    assert.equal(JSON.stringify(result).includes(fakeToken), false); tested++;
  }
  {
    const test = setupDirectLaunch();
    assert.equal(test.appExit(), undefined);
    assert.equal(test.configuredProfile(), path.win32.join(test.env.LOCALAPPDATA, 'ChatGPT-Company-Xingchi', 'Profile'));
    assert.equal(test.captured().args.includes('-DirectLaunchBootstrap'), true);
    assert.equal(test.captured().args.includes('456'), true, 'Bootstrap is bound to the current packaged app process');
    assert.equal(test.env.CUBE_GPT_BROKER_SESSION, path.win32.join(test.env.LOCALAPPDATA, 'ChatGPT-Company-Xingchi', 'broker-session.json'));
    assert.equal(test.env.OPENAI_API_KEY, fakeToken, 'The local broker capability stays in the trusted main process');
    assert.equal((await test.handler(test.event, { op: 'state', model: 'test-model' })).error, undefined);
    assert.equal(test.shownError(), undefined); tested++;
  }
  {
    const localAppData = path.win32.join('C:', 'Users', 'Fixture', 'AppData', 'Local');
    const companyData = path.win32.join(localAppData, 'ChatGPT-Company-Xingchi');
    const custom = JSON.stringify({ marker: 'CUBE_GPT_DIRECT_BOOTSTRAP',
      bundle: path.win32.join('C:', 'Fixture', 'Cube-GPT', 'ChatGPT-Company'), companyData,
      profile: path.win32.join(companyData, 'Profile'), runtime: path.win32.join('C:', 'Fixture', 'Cube-GPT', 'ChatGPT-Company', 'primary-runtime'),
      sessionPath: null, managedKeyManager: false, providerId: 'CustomProvider' });
    const test = setupDirectLaunch(custom);
    assert.equal(test.appExit(), undefined, 'A custom-auth profile must still open directly');
    assert.equal(test.env.OPENAI_API_KEY, 'fixture-custom-provider-key', 'Direct startup preserves custom environment credentials');
    assert.equal(test.env.CUBE_GPT_BROKER_SESSION, undefined, 'An unmanaged profile receives no broker capability');
    const result = await test.handler(test.event, { op: 'state', model: 'test-model' });
    assert.match(result.error.message, /provider configuration/);
    assert.equal(test.shownError(), undefined); tested++;
  }
  {
    const test = setupDirectLaunch(null, false);
    assert.equal(test.appExit(), 0);
    assert.equal(test.captured(), undefined, 'A second instance cannot start another broker');
    assert.equal(test.shownError(), undefined); tested++;
  }
  {
    const test = setupDirectLaunch('not a trusted bootstrap result');
    assert.equal(test.appExit(), 1, 'Invalid bootstrap output aborts app startup');
    assert.match(test.shownError().message, /verify its direct-start profile/);
    assert.equal(test.handler, undefined, 'Key IPC is not registered after invalid bootstrap'); tested++;
  }
  console.log(`${tested} native bridge checks passed (offline dependencies).`);
})().catch(error => { console.error(error); process.exitCode = 1; });
