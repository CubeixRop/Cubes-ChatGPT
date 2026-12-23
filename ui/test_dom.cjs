/* Real headless browser DOM checks with a simulated native broker.
 * This is not a packaged-app or live-provider test.
 * Set PLAYWRIGHT_MODULE if playwright is outside normal Node resolution.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const source = fs.readFileSync(path.join(__dirname, 'keys-preload.js'), 'utf8');
const guard = "  if (window.top !== window || !/^app:\\/\\/-\\/(?:index|detached-window)\\.html(?:[?#]|$)/.test(window.location.href)) return;";
assert.equal(source.split(guard).length, 2, 'Pinned app-origin guard must remain present exactly once');
const payload = source.replace(guard, '  /* App-origin guard checked separately; HTTP DOM harness only. */')
  .replace('__CUBE_GPT_KEYS_CSS__', JSON.stringify(fs.readFileSync(path.join(__dirname, 'keys.css'), 'utf8')));
const clone = value => JSON.parse(JSON.stringify(value));
let state = {
  keys: [{ id: 'p', revision: 'primary-rev1', name: 'Main', masked: '••••MAIN', models: ['test-model'], status: 'Ready' }, { id: 'f', revision: 'fallback-rev1', name: 'Backup', masked: '••••BACK', models: ['test-model'], status: 'Ready' }],
  pool: { model: 'test-model', primaryId: 'p', fallbackIds: ['f'], automaticFallback: true, assignments: [{ id: 'p', enabled: true }, { id: 'f', enabled: true }] }, endpoint: 'https://api.xingchiapi.com/v1', requests: [], status: ''
};
const operations = [];
let nextId = 0;
let failNextDetection = true;
let updateState = { state: 'idle', version: null };
async function broker(_channel, body) {
  if (_channel === 'cube-gpt:update-state') return clone(updateState);
  assert.equal(_channel, 'cube-gpt:keys'); assert.equal(body.model, 'test-model');
  operations.push(body.op);
  const key = state.keys.find(item => item.id === body.id);
  switch (body.op) {
    case 'state': break;
    case 'discover': return { models: body.id === 'p' ? ['test-model'] : [] };
    case 'claim-context':
      assert.equal(body.confirm, true); assert.equal(body.keyId, 'p'); assert.equal(body.expectedRevision, 'primary-rev2');
      state.pendingOpaqueContexts.find(item => item.id === body.contextId).userDeclared = true; break;
    case 'release-context':
      assert.equal(body.confirm, true); state.pendingOpaqueContexts = []; break;
    case 'fallback': state.pool.automaticFallback = body.enabled; break;
    case 'parallel': state.pool.parallelKeys = body.enabled; break;
    case 'enable': state.pool.assignments.find(item => item.id === body.id).enabled = body.enabled; break;
    case 'primary': {
      const previous = state.pool.primaryId;
      state.pool.primaryId = body.id;
      state.pool.fallbackIds = state.pool.fallbackIds.filter(id => id !== body.id);
      if (previous) state.pool.fallbackIds.unshift(previous);
      break;
    }
    case 'order': state.pool.fallbackIds = [...body.ids]; break;
    case 'rename': key.name = body.name; break;
    case 'replace': assert.equal(body.confirm, true); assert.equal(body.detectConsent, true); assert.equal(body.key, 'fake-replacement'); key.masked = '••••ment'; break;
    case 'add': {
      assert.equal(body.key, 'fake-new-key');
      assert.equal(body.detectConsent, true);
      await new Promise(resolve => setTimeout(resolve, 350));
      if (failNextDetection) { failNextDetection = false; return { error: { message: 'Provider detection is incomplete. Saved credentials were not changed.' } }; }
      const id = `added-${++nextId}`;
      state.keys.push({ id, name: body.name, provider: 'JarvisAI', masked: '••••-key', models: ['test-model'], status: 'Ready' });
      state.pool.assignments.push({ id, enabled: true }); state.pool.fallbackIds.push(id); break;
    }
    case 'remove':
      state.pool.assignments = state.pool.assignments.filter(item => item.id !== body.id);
      state.pool.fallbackIds = state.pool.fallbackIds.filter(id => id !== body.id);
      if (state.pool.primaryId === body.id) state.pool.primaryId = null;
      key.models = []; break;
    case 'retry':
      assert.equal(body.requestId, 'deadline-request');
      state.requests = state.requests.filter(item => item.requestId !== body.requestId); break;
    case 'cancel':
      state.requests = state.requests.filter(item => item.requestId !== body.requestId); break;
    case 'delete':
      assert.equal(body.confirm, true);
      state.keys = state.keys.filter(item => item.id !== body.id);
      state.pool.assignments = state.pool.assignments.filter(item => item.id !== body.id);
      state.pool.fallbackIds = state.pool.fallbackIds.filter(id => id !== body.id);
      if (state.pool.primaryId === body.id) state.pool.primaryId = null;
      break;
    default: throw Error(`Unexpected operation ${body.op}`);
  }
  return clone(state);
}
(async () => {
  const server = http.createServer((_req, res) => {
    res.setHeader('Content-Type', 'text/html');
    res.end('<!doctype html><html data-theme="dark"><head><title>Cube-GPT UI harness</title></head><body style="font-family:Georgia,serif"><h1>ChatGPT Work</h1><div data-composer-model-picker><button id="model" aria-expanded="false"><span data-model-selection-label="test-model" class="ModelPickerTriggerLabel-fixture">Test model</span></button></div><script>document.getElementById("model").onclick=function(){let m=document.getElementById("native-menu");if(m){m.remove();this.setAttribute("aria-expanded","false")}else{m=document.createElement("div");m.id="native-menu";m.className="ModelPickerDropdownContent-fixture";m.textContent="Select model";document.body.append(m);this.setAttribute("aria-expanded","true")}}</script></body></html>');
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await chromium.launch({ headless: true, ...(process.env.EDGE_PATH ? { executablePath: process.env.EDGE_PATH } : {}) });
    const page = await browser.newPage({ viewport: { width: 1400, height: 1000 }, colorScheme: 'dark' });
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.exposeFunction('__nativeRequest', broker);
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.evaluate(() => { window.require = name => { if (name !== 'electron') throw Error('Unexpected import'); return { ipcRenderer: { invoke: (...args) => window.__nativeRequest(...args), on: (channel, callback) => { window.__updateCallback = callback; }, removeListener: () => {} } }; }; });
    await page.addScriptTag({ content: payload });
    await page.evaluate(() => window.__updateCallback(null, { state: 'downloading', version: '1.2.0' }));
    const update = page.locator('#cube-gpt-update-indicator');
    await update.waitFor();
    assert.match(await update.innerText(), /restart automatically/);
    assert.equal(await update.getAttribute('data-state'), 'downloading');
    const font = await page.evaluate(() => ({body:getComputedStyle(document.body).fontFamily, update:getComputedStyle(document.getElementById('cube-gpt-update-indicator')).fontFamily, animation:getComputedStyle(document.querySelector('.cube-update-ring')).animationName}));
    assert.equal(font.update, font.body); assert.equal(font.animation, 'cube-update-spin');
    assert.equal(await update.locator('button').count(), 0, 'Restart is automatic');
    assert.equal(await update.evaluate(element => element.classList.contains('cube-update-complete')), false);
    await page.evaluate(() => window.__updateCallback(null, { state: 'verifying', version: '1.2.0' }));
    assert.equal(await update.evaluate(element => element.classList.contains('cube-update-complete')), false, 'Download completion alone does not fill the circle');
    await page.evaluate(() => window.__updateCallback(null, { state: 'ready', version: '1.2.0' }));
    assert.equal(await update.evaluate(element => element.classList.contains('cube-update-complete')), true);
    assert.equal(await update.locator('.cube-update-ring').evaluate(element => getComputedStyle(element).animationName), 'none');
    await page.evaluate(() => window.__updateCallback(null, { state: 'unavailable', version: null }));
    assert.equal(await update.isVisible(), false);
    await page.locator('#model').click();
    await page.getByRole('button', { name: 'Manage API keys…' }).waitFor();
    assert.match(await page.locator('[data-cube-gpt-key-menu]').innerText(), /2 enabled/);
    const menuParallel = page.locator('[data-cube-gpt-key-menu]').getByLabel('Use Fallbacks for parallel requests', { exact: true });
    assert.equal(await menuParallel.isChecked(), false, 'Legacy pool has parallel use off');
    await menuParallel.focus();
    await menuParallel.press('Space');
    assert.equal(state.pool.parallelKeys, true);
    await menuParallel.evaluate(el => { if (document.activeElement !== el) throw Error('Menu toggle lost keyboard focus'); });
    state.pool.parallelKeys = false;
    await page.waitForFunction(() => [...document.querySelectorAll('[data-cube-gpt-key-menu] label')].find(el => el.textContent.includes('Use Fallbacks for parallel requests'))?.querySelector('input')?.checked === false);
    state.pool.parallelKeys = true;
    await page.waitForFunction(() => [...document.querySelectorAll('[data-cube-gpt-key-menu] label')].find(el => el.textContent.includes('Use Fallbacks for parallel requests'))?.querySelector('input')?.checked === true);
    await page.getByRole('button', { name: 'Manage API keys…' }).click();
    const panel = page.locator('#cube-gpt-keys'); await panel.waitFor({ state: 'visible' });
    assert.equal(await panel.evaluate(element => getComputedStyle(element).fontFamily), font.body, 'API key manager inherits the ChatGPT font');
    const panelTheme = await page.evaluate(() => ({
      panelSurface: getComputedStyle(document.querySelector('#cube-gpt-keys')).backgroundColor,
      updateSurface: getComputedStyle(document.querySelector('#cube-gpt-update-indicator')).backgroundColor,
      panelText: getComputedStyle(document.querySelector('#cube-gpt-keys')).color,
      updateText: getComputedStyle(document.querySelector('#cube-gpt-update-indicator')).color
    }));
    assert.equal(panelTheme.panelSurface, 'rgb(33, 33, 33)', 'API key manager matches the native ChatGPT settings-dialog surface');
    assert.notEqual(panelTheme.panelSurface, 'rgb(32, 34, 32)', 'API key manager does not use the old green-tinted surface');
    assert.equal(panelTheme.panelText, panelTheme.updateText, 'API key manager uses the same neutral text color as the ChatGPT update panel');
    const addAction = panel.getByRole('button', { name: 'Add API key', exact: true });
    assert.equal(await addAction.evaluate(el => getComputedStyle(el).color), panelTheme.panelText,
      'Add API key stays readable on a dark host without the legacy --text-primary token');
    assert.equal(await panel.getByRole('heading').innerText(), 'API keys for test-model');
    await panel.getByRole('button', { name: 'Check models' }).first().click();
    await panel.getByText(/lists this model/).waitFor();
    await panel.getByRole('button', { name: 'Check models' }).last().click();
    await panel.getByText(/does not list this model/).waitFor();
    assert.equal(await panel.getByText(/lists this model/).count(), 0);
    assert.equal(await page.locator('#native-menu').count(), 0, 'Native model menu closes before manager opens');
    assert.match(await panel.innerText(), /Provider endpoint: https:\/\/api\.xingchiapi\.com\/v1/);
    state.pendingOpaqueContexts = [{ id: 'review1', model: 'test-model', reviewCode: 'ABCD1234', itemCount: 2, userDeclared: false }];
    const context = panel.locator('.cube-key-context-review'); await context.waitFor();
    assert.match(await context.innerText(), /ABCD1234/);
    await context.getByRole('combobox').selectOption('p');
    await context.getByRole('checkbox').check();
    const pollBefore = operations.filter(op => op === 'state').length;
    await page.waitForFunction(() => document.querySelector('.cube-key-context-review select')?.value === 'p');
    await page.waitForTimeout(2400);
    assert.ok(operations.filter(op => op === 'state').length > pollBefore);
    assert.equal(await context.getByRole('combobox').inputValue(), 'p', 'Polling retains the chosen original credential');
    assert.equal(await context.getByRole('checkbox').isChecked(), true, 'Polling retains confirmation for the same key revision');
    state.keys[0].revision = 'primary-rev2';
    await page.waitForFunction(() => !document.querySelector('.cube-key-context-review input[type=checkbox]')?.checked);
    await context.getByRole('checkbox').check();
    await context.getByRole('button', { name: 'Bind context to selected key' }).click();
    await context.getByRole('button', { name: 'Remove user-declared binding' }).waitFor();
    assert.match(await context.innerText(), /provider has not verified ownership/);
    await context.getByRole('button', { name: 'Remove user-declared binding' }).click();
    await context.waitFor({ state: 'detached' });
    const parallelControl = panel.getByLabel('Use Fallbacks for parallel requests', { exact: true });
    assert.equal(await parallelControl.isChecked(), true, 'Menu flag persists into the full panel');
    await parallelControl.focus();
    await parallelControl.press('Space');
    assert.equal(state.pool.parallelKeys, false);
    await parallelControl.evaluate(el => { if (document.activeElement !== el) throw Error('Panel toggle lost keyboard focus'); });
    await parallelControl.check();
    assert.equal(state.pool.parallelKeys, true);
    state.pool.parallelKeys = false;
    await page.waitForFunction(() => [...document.querySelectorAll('#cube-gpt-keys label')].find(el => el.textContent.includes('Use Fallbacks for parallel requests'))?.querySelector('input')?.checked === false);
    await parallelControl.check();
    assert.equal(state.pool.parallelKeys, true);
    await parallelControl.uncheck();
    assert.equal(state.pool.parallelKeys, false);
    await panel.getByLabel('Automatic fallback').uncheck();
    await page.waitForFunction(() => document.querySelector('#cube-gpt-keys input[type=checkbox]')?.checked === false);
    assert.equal(state.pool.automaticFallback, false);
    await panel.getByRole('row').filter({ has: page.getByRole('cell', { name: 'Main', exact: true }) }).getByLabel('On', { exact: true }).click();
    await page.waitForFunction(() => document.querySelector('.cube-key-summary')?.textContent === 'Choose or enable a Primary key.');
    assert.equal(state.pool.primaryId, 'p', 'Disabling does not promote Fallback');
    state.detectProviders = true;
    state.providers = [
      { name: 'Xingchi', endpoint: 'https://api.xingchiapi.com/v1' },
      { name: 'JarvisAI', endpoint: 'https://jarvisai.to/v1' },
      { name: 'OmniAI', endpoint: 'https://sub.omniai.cc/v1' }
    ];
    await panel.getByText(/Each saved key keeps its detected provider/).waitFor();
    await panel.getByRole('button', { name: 'Add API key', exact: true }).click();
    let editor = page.locator('.cube-keys-editor');
    assert.equal(await editor.getByRole('button', { name: 'Add key', exact: true }).evaluate(el => getComputedStyle(el).color), panelTheme.panelText);
    for (const provider of state.providers) assert.ok((await editor.innerText()).includes(provider.endpoint + '/models'));
    const consent = editor.getByRole('checkbox');
    assert.equal(await consent.isChecked(), false, 'Sending a key to three providers requires an explicit choice');
    await editor.getByLabel('Name', { exact: true }).fill('<img src=x onerror=alert(1)>');
    await editor.getByLabel('API key', { exact: true }).fill('fake-new-key');
    const newCredential = editor.getByLabel('API key', { exact: true });
    assert.equal(await newCredential.getAttribute('type'), 'password');
    await editor.getByRole('button', { name: 'Show API key', exact: true }).click();
    assert.equal(await newCredential.getAttribute('type'), 'text');
    assert.equal(await newCredential.inputValue(), 'fake-new-key');
    assert.equal(await editor.getByRole('button', { name: 'Hide API key', exact: true }).getAttribute('aria-pressed'), 'true');
    await editor.getByRole('button', { name: 'Hide API key', exact: true }).click();
    assert.equal(await newCredential.getAttribute('type'), 'password');
    await editor.getByRole('button', { name: 'Add key', exact: true }).click();
    assert.equal(operations.filter(op => op === 'add').length, 0, 'Unchecked consent prevents IPC and network work');
    await consent.check();
    await editor.getByRole('button', { name: 'Add key', exact: true }).click();
    assert.match(await editor.getByRole('status').innerText(), /Checking provider catalogs/);
    assert.equal(await newCredential.isDisabled(), true);
    assert.equal(await editor.getByRole('button', { name: 'Cancel', exact: true }).isDisabled(), true);
    await page.keyboard.press('Escape');
    assert.equal(await editor.isVisible(), true, 'Escape does not discard a pending save');
    await editor.getByRole('alert').getByText(/Provider detection is incomplete/).waitFor();
    assert.equal(await newCredential.inputValue(), 'fake-new-key', 'Failed detection retains the unsaved entry');
    assert.equal(state.keys.length, 2, 'Failed detection leaves prior saved keys intact');
    await editor.getByRole('button', { name: 'Add key', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('#cube-gpt-keys tbody tr').length === 3);
    assert.equal(await panel.locator('img').count(), 0, 'Names use textContent, not HTML');
    assert.equal(await panel.locator('input[type=password]').count(), 0, 'Saved credential entry removed');
    const added = panel.getByRole('row').filter({ has: page.getByRole('cell', { name: '<img src=x onerror=alert(1)>', exact: true }) });
    await added.getByRole('button', { name: 'Rename', exact: true }).click();
    editor = page.locator('.cube-keys-editor'); await editor.getByLabel('Name', { exact: true }).fill('Fallback Two');
    await editor.getByRole('button', { name: 'Save changes' }).click();
    const renamed = panel.getByRole('row').filter({ has: page.getByRole('cell', { name: 'Fallback Two', exact: true }) });
    await renamed.waitFor();
    await renamed.getByRole('button', { name: 'Move Fallback Two up' }).click();
    await page.waitForFunction(() => [...document.querySelectorAll('#cube-gpt-keys tbody tr')].some(row => row.textContent.includes('Fallback Two') && row.textContent.includes('Fallback 1')));
    assert.equal(state.pool.fallbackIds[0], 'added-1');
    await renamed.getByRole('button', { name: 'Replace key', exact: true }).click();
    editor = page.locator('.cube-keys-editor');
    assert.match(await editor.innerText(), /every model/);
    await editor.getByLabel('API key', { exact: true }).fill('fake-replacement');
    await editor.getByRole('checkbox').check();
    assert.equal(await editor.getByLabel('API key', { exact: true }).getAttribute('type'), 'password', 'A new replacement editor starts masked');
    await editor.getByRole('button', { name: 'Show API key', exact: true }).click();
    assert.equal(await editor.getByLabel('API key', { exact: true }).getAttribute('type'), 'text');
    await editor.getByRole('button', { name: 'Save changes' }).click();
    await page.waitForFunction(() => document.querySelector('#cube-gpt-keys')?.textContent.includes('••••ment'));
    await renamed.getByRole('button', { name: 'Delete saved key', exact: true }).click();
    editor = page.locator('.cube-keys-editor'); assert.match(await editor.innerText(), /Affected models: test-model/);
    await editor.getByRole('button', { name: 'Cancel', exact: true }).click();
    assert.equal(state.keys.length, 3);
    await renamed.getByRole('button', { name: 'Delete saved key', exact: true }).click();
    await page.locator('.cube-keys-editor').getByRole('button', { name: 'Delete saved key', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('#cube-gpt-keys tbody tr').length === 2);
    assert.equal(state.keys.length, 2);
    await panel.getByRole('button', { name: 'Add API key', exact: true }).click();
    editor = page.locator('.cube-keys-editor');
    assert.equal(await editor.getByLabel('API key', { exact: true }).inputValue(), '', 'Saved plaintext never repopulates a new editor');
    assert.equal(await editor.getByLabel('API key', { exact: true }).getAttribute('type'), 'password');
    await editor.getByRole('button', { name: 'Cancel', exact: true }).click();
    state.requests = [{ requestId: 'deadline-request', model: 'test-model', canRetry: true, canCancel: true, status: 'Capacity recovery timed out', message: 'Recovery ended. Message and attachments retained.' }];
    const retryRequest = panel.locator('.cube-key-request');
    await retryRequest.getByRole('button', { name: 'Retry', exact: true }).waitFor();
    await retryRequest.getByRole('button', { name: 'Manage API keys…', exact: true }).click();
    assert.equal(await panel.isVisible(), true, 'Manage can reopen an already open modal without InvalidStateError');
    await panel.getByRole('button', { name: 'Close', exact: true }).click();
    const deadline = page.locator('[data-cube-gpt-capacity-deadline]');
    await deadline.waitFor();
    await page.waitForTimeout(7200);
    assert.equal(await deadline.isVisible(), true, 'Explicit deadline recovery controls do not auto-dismiss');
    await deadline.getByRole('button', { name: 'Retry', exact: true }).click();
    await deadline.waitFor({ state: 'detached' });
    assert.equal(operations.filter(op => op === 'retry').length, 1, 'Retry sends one explicit request action');
    state.requests = [{ requestId: 'cancel-request', model: '', canRetry: true, canCancel: true, status: 'Capacity recovery timed out' }];
    await deadline.waitFor();
    await deadline.getByRole('button', { name: 'Manage API keys…', exact: true }).click();
    await panel.waitFor();
    await panel.locator('.cube-key-request').getByRole('button', { name: 'Cancel', exact: true }).click();
    await page.waitForFunction(() => !document.querySelector('.cube-key-request'));
    assert.equal(state.requests.length, 0);
    assert.deepEqual(errors, []);
    const setupPage = await browser.newPage();
    await setupPage.goto('http://127.0.0.1:' + server.address().port);
    await setupPage.locator('[data-composer-model-picker]').evaluate(element => element.remove());
    await setupPage.exposeFunction('__setupRequest', (_channel, body) => ({ keys: [], requests: [], detectProviders: true, providers: state.providers, pool: { model: body.model, primaryId: null, fallbackIds: [], assignments: [], automaticFallback: true } }));
    await setupPage.evaluate(() => { window.require = () => ({ ipcRenderer: { invoke: (...args) => window.__setupRequest(...args), on() {}, removeListener() {} } }); });
    await setupPage.addScriptTag({ content: payload });
    await setupPage.getByRole('button', { name: 'Manage API keys…' }).click();
    await setupPage.locator('#cube-gpt-keys').waitFor();
    await setupPage.getByRole('button', { name: 'Add API key', exact: true }).click();
    assert.equal(await setupPage.locator('.cube-keys-editor input[type=password]').count(), 1, 'An empty native catalog still has a usable key setup entry');
    await setupPage.close();
    assert.ok(['state', 'fallback', 'enable', 'add', 'rename', 'order', 'replace', 'delete', 'retry', 'cancel'].every(op => operations.includes(op)));
    console.log('Model-menu integration and 10 action paths, including persistent deadline recovery, passed in headless browser with simulated broker.');
  } finally { if (browser) await browser.close(); await new Promise(resolve => server.close(resolve)); }
})().catch(error => { console.error(error); process.exitCode = 1; });
