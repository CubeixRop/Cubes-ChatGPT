/* Native update controller protocol checks with simulated OS/Electron plumbing.
 * Signed ZIP integrity and live-stage behavior are tested by Test-CompanyUpdater.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { EventEmitter } = require('node:events');
const source = fs.readFileSync(path.join(__dirname, 'update-main.js'), 'utf8');
const NONCE = 'a'.repeat(32);
function setup(overrides = {}, quitRefused = false) {
  const app = new EventEmitter(); let quitCount = 0, handler;
  app.whenReady = () => Promise.resolve(); app.quit = () => {
    quitCount++;
    const event = { defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } };
    app.emit('before-quit', event);
    if (quitRefused) event.preventDefault();
    if (!event.defaultPrevented) app.emit('quit');
  };
  const sent = [], calls = [], timers = [];
  const env = { SystemRoot: 'C:\\Windows', SystemDrive: 'C:', LOCALAPPDATA: 'C:\\Local', CUBE_GPT_COMPANY_DATA: 'C:\\Company Data',
    OPENAI_API_KEY: 'fixture-secret-never-forward', CUBE_GPT_BROKER_SESSION: 'fixture-capability-file', GH_TOKEN: 'fixture-publisher-never-forward', PATH: 'C:\\Windows', ...overrides };
  const child = () => { const value = new EventEmitter(); value.stdout = new EventEmitter(); value.kills = 0; value.kill = () => value.kills++; value.controls = []; value.stdin = new EventEmitter(); value.stdin.write = data => value.controls.push(data); value.stdin.end = data => { if (data) value.controls.push(data); }; return value; };
  const context = {
    URL, Set, JSON, String, Error, queueMicrotask, process: { execPath: 'C:\\Cube\\app\\ChatGPT.exe', env, pid: 4321 },
    setTimeout(fn, ms) { const timer = { fn, ms, cancelled: false }; timers.push(timer); return timer; },
    clearTimeout(timer) { if (timer) timer.cancelled = true; },
    require(name) {
      if (name === 'electron') return { app, ipcMain: { handle(channel, fn) { assert.equal(channel, 'cube-gpt:update-state'); handler = fn; } }, BrowserWindow: { getAllWindows: () => [{ isDestroyed: () => false, webContents: { send: (channel, value) => sent.push({ channel, value }) } }] } };
      if (name === 'node:path') return path.win32;
      if (name === 'node:fs') return { statSync: () => ({ isFile: () => true }) };
      if (name === 'node:child_process') return { spawn(exe, args, options) { const process = child(); calls.push({ exe, args, options, process }); return process; } };
      throw Error(name);
    },
  };
  vm.runInNewContext(source, context);
  const frame = { url: 'app://-/index.html' }, event = { senderFrame: frame, sender: { mainFrame: frame } };
  return { calls, sent, timers, app, event, read: (...args) => handler(...args), quitCount: () => quitCount,
    emit(value) { calls.at(-1).process.stdout.emit('data', Buffer.from(JSON.stringify(value) + '\n')); } };
}
(async () => {
  let tested = 0;
  const test = setup(); await Promise.resolve();
  assert.equal(test.calls.length, 1, 'First discovery starts as soon as app is ready');
  assert.equal(test.calls[0].exe, 'C:\\Cube\\company-cli.exe');
  assert.deepEqual(Array.from(test.calls[0].args), ['--update-worker', 'C:\\Company Data', '4321']);
  assert.equal(test.calls[0].options.windowsHide, true); assert.equal(test.calls[0].options.shell, undefined);
  assert.equal(test.calls[0].options.detached, true, 'The fixed native bridge must outlive Electron job cleanup');
  assert.equal(test.calls[0].options.env.SystemDrive, 'C:', 'Windows drive reaches the native update bridge');
  for (const key of ['OPENAI_API_KEY', 'CUBE_GPT_BROKER_SESSION', 'GH_TOKEN']) assert.equal(test.calls[0].options.env[key], undefined);
  assert.equal(test.calls[0].args.includes('fixture-secret-never-forward'), false); tested++;
  for (const url of ['https://evil.invalid/index.html', 'app://user@-/index.html', 'app://-/other.html']) {
    const frame = { url }; const event = { senderFrame: frame, sender: { mainFrame: frame } };
    assert.equal(test.read(event).state, 'unavailable');
  }
  assert.equal(test.read({ senderFrame: {}, sender: { mainFrame: {} } }).state, 'unavailable');
  assert.equal(test.calls.length, 1, 'Read-only IPC cannot spawn work or pass commands'); tested++;
  for (const state of ['checking', 'downloading', 'verifying']) {
    test.emit({ state, version: '1.2.0', nonce: NONCE }); assert.equal(test.read(test.event).state, state); assert.equal(test.quitCount(), 0);
  }
  test.emit({ state: 'ready', version: '1.2.0', nonce: NONCE });
  assert.equal(test.quitCount(), 0); assert.equal(test.read(test.event).state, 'ready');
  test.emit({ state: 'ready', version: '1.2.0', nonce: NONCE });
  assert.equal(test.timers.filter(t => t.ms === 1500).length, 1, 'One completion beat and one automatic restart');
  test.timers.find(t => t.ms === 1500).fn(); assert.equal(test.quitCount(), 1);
  assert.deepEqual(test.calls[0].process.controls, [`restart:${NONCE}\n`], 'Only final quit emits a private restart acknowledgement');
  assert.equal(JSON.stringify(test.read(test.event)).includes(NONCE), false, 'Ready nonce never reaches renderer state'); tested++;
  const fail = setup(); await Promise.resolve(); fail.emit({ state: 'verifying', version: '1.2.0', nonce: NONCE });
  fail.emit({ state: 'unavailable', version: null }); fail.calls[0].process.emit('close', 1);
  assert.equal(fail.quitCount(), 0); assert.equal(fail.timers.at(-1).ms, 60000);
  fail.timers.at(-1).fn(); assert.equal(fail.calls.length, 2);
  fail.timers.at(-1).fn(); assert.equal(fail.calls.length, 2, 'An active worker prevents overlapping polls'); tested++;
  const offline = setup(); await Promise.resolve(); offline.calls[0].process.emit('error', Error('offline')); offline.calls[0].process.emit('close', 1);
  assert.equal(offline.quitCount(), 0); assert.equal(offline.read(offline.event).state, 'unavailable'); tested++;
  const invalid = setup(); await Promise.resolve(); invalid.emit({ state: 'ready', version: 'https://evil.invalid' });
  assert.deepEqual(invalid.calls[0].process.controls, ['cancel\n']); assert.equal(invalid.calls[0].process.kills, 0); assert.equal(invalid.quitCount(), 0); tested++;
  const died = setup(); await Promise.resolve(); died.emit({ state: 'ready', version: '1.2.0', nonce: NONCE }); died.calls[0].process.emit('close', 1);
  assert.equal(died.timers.find(t => t.ms === 1500).cancelled, true, 'A dead restart helper cannot strand the app by quitting it');
  assert.equal(died.quitCount(), 0); tested++;
  const closing = setup(); await Promise.resolve(); closing.app.emit('before-quit');
  assert.deepEqual(closing.calls[0].process.controls, ['cancel\n']); assert.equal(closing.calls[0].process.kills, 0, 'Normal user quit requests cleanup without killing its worker'); tested++;
  const refused = setup({}, true); await Promise.resolve(); refused.emit({ state: 'ready', version: '1.2.0', nonce: NONCE });
  refused.timers.find(t => t.ms === 1500).fn();
  assert.equal(refused.quitCount(), 1); assert.deepEqual(refused.calls[0].process.controls, [], 'Canceled quit never acknowledges restart');
  await Promise.resolve();
  assert.equal(refused.read(refused.event).state, 'unavailable');
  assert.deepEqual(refused.calls[0].process.controls, ['cancel\n']);
  refused.calls[0].process.emit('close', 0);
  const resumedPoll = refused.timers.filter(t => t.ms === 60000 && !t.cancelled).at(-1);
  assert.ok(resumedPoll, 'Canceled normal quit resets lifecycle and resumes checks after cleanup');
  resumedPoll.fn(); assert.equal(refused.calls.length, 2);
  refused.app.emit('quit');
  assert.equal(refused.calls[0].process.controls.some(value => value.startsWith('restart:')), false, 'Later user exit cannot reuse the old ready acknowledgement'); tested++;
  const earlyExit = setup({}, true); await Promise.resolve(); earlyExit.emit({ state: 'ready', version: '1.1.7.5', nonce: NONCE });
  earlyExit.timers.find(t => t.ms === 1500).fn();
  earlyExit.app.emit('before-quit'); earlyExit.app.emit('quit');
  assert.equal(earlyExit.calls[0].process.controls.some(value => value.startsWith('restart:')), false, 'User exit immediately after a canceled automatic quit never reopens the app');
  assert.ok(earlyExit.calls[0].process.controls.includes('cancel\n')); tested++;
  const drained = setup(); await Promise.resolve();
  drained.app.quit = () => {
    const before = () => ({ defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } });
    drained.app.emit('before-quit', before());
    const will = before(); will.preventDefault(); // Vendor drains, then re-enters quit.
    drained.app.emit('will-quit', will);
    setTimeout(() => {
      drained.app.emit('before-quit', before());
      drained.app.emit('will-quit', before()); drained.app.emit('quit');
    }, 1);
  };
  drained.emit({ state: 'ready', version: '1.1.7.5', nonce: NONCE });
  drained.timers.find(t => t.ms === 1500).fn();
  assert.equal(drained.calls[0].process.controls.length, 0, 'No restart before vendor shutdown finishes');
  assert.equal(drained.timers.some(t => t.ms === 15000 && !t.cancelled), false, 'A timer cannot revoke a valid slow shutdown');
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.deepEqual(drained.calls[0].process.controls, [`restart:${NONCE}\n`], 'Vendor will-quit drain and recursive quit retain the one automatic restart'); tested++;
  const laterPrevention = setup(); await Promise.resolve();
  laterPrevention.app.on('before-quit', event => event.preventDefault());
  laterPrevention.emit({ state: 'ready', version: '1.1.7.5', nonce: NONCE });
  laterPrevention.timers.find(t => t.ms === 1500).fn(); await Promise.resolve();
  assert.equal(laterPrevention.read(laterPrevention.event).state, 'unavailable');
  assert.deepEqual(laterPrevention.calls[0].process.controls, ['cancel\n'], 'A later listener canceling before-quit is observed after dispatch'); tested++;
  const finalBypass = setup({}, true); await Promise.resolve();
  finalBypass.emit({ state: 'ready', version: '1.1.7.5', nonce: NONCE });
  finalBypass.timers.find(t => t.ms === 1500).fn(); finalBypass.app.emit('quit');
  assert.equal(finalBypass.calls[0].process.controls.some(value => value.startsWith('restart:')), false, 'Final quit before the cancellation microtask cannot acknowledge a prevented before-quit'); tested++;
  const manual = setup(); await Promise.resolve(); manual.emit({ state: 'ready', version: '1.2.0', nonce: NONCE });
  manual.app.emit('before-quit'); manual.app.emit('quit');
  assert.equal(manual.timers.find(t => t.ms === 1500).cancelled, true);
  assert.equal(manual.calls[0].process.controls.some(value => value.startsWith('restart:')), false, 'User close during the completion beat does not reopen app'); tested++;
  const patch = setup(); await Promise.resolve(); patch.emit({ state: 'ready', version: '1.1.7.5', nonce: NONCE });
  assert.equal(patch.read(patch.event).version, '1.1.7.5');
  patch.timers.find(t => t.ms === 1500).fn();
  assert.equal(patch.quitCount(), 1); assert.deepEqual(patch.calls[0].process.controls, [`restart:${NONCE}\n`]); tested++;
  for (const version of ['1.1.7.05', '1.1.7.5.0', '01.1.7.5', '1.1.7-beta', '1.1.7\n', '1.1.7.5\n', '1.1.7.5\r\n', 1175, ['1.1.7.5']]) {
    const malformed = setup(); await Promise.resolve(); malformed.emit({ state: 'ready', version, nonce: NONCE });
    assert.equal(malformed.quitCount(), 0); assert.deepEqual(malformed.calls[0].process.controls, ['cancel\n']);
  }
  tested++;
  for (const overrides of [{ CUBE_GPT_COMPANY_DATA: 'C:relative' }, { CUBE_GPT_COMPANY_DATA: '\\current-drive' }, { SystemRoot: '\\Windows' }]) {
    const relative = setup(overrides); await Promise.resolve();
    assert.equal(relative.calls.length, 0, 'Drive-relative roots cannot launch an updater');
    assert.equal(relative.read(relative.event).state, 'unavailable');
  }
  tested++;
  console.log(`${tested} native update-controller scenarios passed (simulated Electron/OS plumbing).`);
})().catch(error => { console.error(error); process.exitCode = 1; });
