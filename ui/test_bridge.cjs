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
  const context = {
    URL, Buffer, Set, Promise, JSON, Error,
    process: { env: { CUBE_GPT_BROKER_SESSION: 'test-session.json' } },
    require(name) {
      if (name === 'electron') return { ipcMain: { handle(channel, callback) { assert.equal(channel, 'cube-gpt:keys'); handler = callback; } } };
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
  console.log(`${tested} native bridge checks passed (offline dependencies).`);
})().catch(error => { console.error(error); process.exitCode = 1; });
