/* Cube-GPT 1.1.9: model-menu extension in Electron's isolated preload world. */
(() => {
  'use strict';
  if (window.top !== window || !/^app:\/\/-\/(?:index|detached-window)\.html(?:[?#]|$)/.test(window.location.href)) return;
  const { ipcRenderer } = require('electron');
  let activeModel = null, trigger = null, dialog = null, tableHost = null, state = null;
  let modelLabel = null, statusLine = null, panelError = null, pollTimer = null, refreshBusy = false, mutationBusy = false;
  let menuHost = null, renderQueued = false, menuFingerprint = '', lastNotice = '', editorSequence = 0;
  const contextDrafts = new Map();
  let modelCheck = null;
  const node = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  const button = (text, action, className = '') => {
    const element = node('button', text, className);
    element.type = 'button';
    element.addEventListener('click', action);
    return element;
  };
  function close() {
    dialog?.close();
    if (trigger?.isConnected) trigger.focus();
  }
  async function api(op, fields = {}) {
    const value = await ipcRenderer.invoke('cube-gpt:keys', { op, model: activeModel, ...fields });
    if (!value || value.error) throw Error(value?.error?.message || 'The API key manager is unavailable.');
    return value;
  }
  function error(message) {
    if (panelError) { panelError.textContent = message; panelError.hidden = !message; }
    else notice(message);
  }
  function notice(message) {
    if (!message || message === lastNotice) return;
    lastNotice = message;
    let toast = document.getElementById('cube-gpt-key-notice');
    if (!toast) { toast = node('div', '', 'cube-key-notice'); toast.id = 'cube-gpt-key-notice'; toast.setAttribute('role', 'status'); noticeHost().append(toast); }
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(notice.timeout);
    notice.timeout = setTimeout(() => { toast.hidden = true; }, 7000);
  }
  function noticeHost() {
    let host = document.getElementById('cube-gpt-key-notices');
    if (!host) { host = node('div', undefined, 'cube-key-notices'); host.id = 'cube-gpt-key-notices'; document.body.append(host); }
    return host;
  }
  async function refresh() {
    if (!activeModel || refreshBusy || mutationBusy) return;
    refreshBusy = true;
    const requestedModel = activeModel;
    try {
      const next = await api('state');
      if (activeModel !== requestedModel) return;
      state = next;
      renderMenu();
      if (dialog?.open) renderState();
      const timedOut = (state.requests || []).filter(request => request.canRetry);
      renderCapacityDeadlines(timedOut);
      const message = typeof state.status === 'string' ? state.status : state.status?.message;
      if (message) notice(message);
      const waiting = (state.requests || []).filter(request => request.model === activeModel && !request.canRetry && /waiting|capacity/i.test(request.status || ''));
      if (waiting.length) notice('All eligible keys are busy. Waiting for capacity. Open API keys to cancel.');
    } catch (e) {
      if (dialog?.open) error(e.message);
      if (menuHost?.isConnected) renderMenu(e.message);
    } finally { refreshBusy = false; }
  }
  function renderCapacityDeadlines(requests) {
    const active = new Set(requests.map(request => request.requestId));
    for (const toast of document.querySelectorAll('[data-cube-gpt-capacity-deadline]')) {
      if (!active.has(toast.dataset.requestId)) toast.remove();
    }
    for (const request of requests) {
      if (document.querySelector(`[data-cube-gpt-capacity-deadline][data-request-id="${CSS.escape(request.requestId)}"]`)) continue;
      const toast = node('section', undefined, 'cube-key-notice');
      toast.dataset.cubeGptCapacityDeadline = '';
      toast.dataset.requestId = request.requestId;
      toast.setAttribute('role', 'alert');
      toast.append(node('strong', `Capacity recovery ended · ${request.model || 'provider metadata or files'}`));
      toast.append(node('div', request.message || 'The 60-second capacity deadline ended. Your message and attachments are still waiting here.'));
      const message = toast.lastChild;
      const actions = node('div', undefined, 'cube-key-actions');
      const retry = button('Retry', async () => {
        retry.disabled = true;
        try {
          activeModel = request.model || activeModel; state = await api('retry', { requestId: request.requestId });
          toast.remove(); renderState(); renderMenu(); await refresh();
        } catch (e) { message.textContent = e.message; retry.disabled = false; }
      }, 'cube-key-primary');
      const manage = button('Manage API keys…', () => {
        activeModel = request.model || activeModel; state = null; openPanel();
      });
      actions.append(retry, manage);
      if (request.canCancel) actions.append(button('Cancel', async () => {
        try { await api('cancel', { requestId: request.requestId }); toast.remove(); await refresh(); }
        catch (e) { message.textContent = e.message; }
      }));
      toast.append(actions); noticeHost().append(toast);
    }
  }
  async function mutate(op, fields) {
    if (mutationBusy) return;
    mutationBusy = true;
    error('');
    try {
      state = await api(op, fields);
      renderState();
      renderMenu();
    } catch (e) { error(e.message); }
    finally { mutationBusy = false; }
  }
  function toggle(label, checked, action) {
    const wrap = node('label', undefined, 'cube-key-toggle');
    const input = document.createElement('input');
    input.type = 'checkbox'; input.checked = checked;
    input.dataset.action = label;
    input.addEventListener('change', () => action(input.checked));
    wrap.append(input, node('span', label));
    return wrap;
  }
  const assignments = () => state?.pool?.assignments || [];
  const assigned = id => assignments().find(item => item.id === id);
  const keyName = id => state?.keys?.find(key => key.id === id)?.name || 'Not assigned';
  function renderMenu(failure = '') {
    if (!menuHost?.isConnected) return;
    const count = assignments().filter(item => item.enabled).length;
    const summary = failure || `${count} enabled · Primary: ${keyName(state?.pool?.primaryId)}`;
    const fingerprint = JSON.stringify([activeModel, summary, state?.pool?.automaticFallback, state?.pool?.parallelKeys]);
    if (menuFingerprint === fingerprint && menuHost.childElementCount) return;
    const focusedAction = menuHost.contains(document.activeElement) ? document.activeElement?.dataset?.action : null;
    menuFingerprint = fingerprint;
    menuHost.replaceChildren();
    menuHost.append(node('div', 'API keys', 'cube-key-menu-heading'), node('div', summary, 'cube-key-menu-summary'));
    if (!failure && state) {
      const control = toggle('Automatic fallback', !!state.pool.automaticFallback, enabled => mutate('fallback', { enabled }));
      menuHost.append(control);
      menuHost.append(toggle('Use Fallbacks for parallel requests', !!state.pool.parallelKeys, enabled => mutate('parallel', { enabled })));
    }
    menuHost.append(button('Manage API keys…', openPanel, 'cube-key-manage'));
    if (focusedAction) [...menuHost.querySelectorAll('[data-action]')].find(element => element.dataset.action === focusedAction)?.focus();
  }
  function attachMenu() {
    if (!activeModel || !trigger?.isConnected || !document.body) return;
    // These selectors are verified against the pinned model-picker bundle.
    // Limit integration to the model popover instead of unrelated menus.
    const candidates = [...document.querySelectorAll('[class*="ModelPickerDropdownContent-"]')];
    const menu = candidates.find(element => element.getClientRects().length && element.getAttribute('data-state') !== 'closed');
    if (!menu) return;
    const existing = menu.querySelector('[data-cube-gpt-key-menu]');
    if (existing) { menuHost = existing; return; }
    menuHost = node('section', undefined, 'cube-key-menu');
    menuHost.dataset.cubeGptKeyMenu = '';
    menuHost.setAttribute('aria-label', `API keys for ${activeModel}`);
    // Retain pointer and keyboard interaction in the native model menu.
    menuHost.addEventListener('pointerdown', event => event.stopPropagation());
    menuHost.addEventListener('click', event => event.stopPropagation());
    menu.append(menuHost);
    menuFingerprint = '';
    renderMenu(); refresh();
  }
  function move(id, delta) {
    const ids = [...(state.pool.fallbackIds || [])];
    const index = ids.indexOf(id), target = index + delta;
    if (index < 0 || target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    mutate('order', { ids });
  }
  function showEditor(key = null, replacing = false) {
    const detectsProvider = !!state?.detectProviders && (!key || replacing);
    let saving = false;
    const formDialog = node('dialog', undefined, 'cube-keys-editor');
    formDialog.setAttribute('aria-label', key ? (replacing ? 'Replace saved credential' : 'Rename saved key') : 'Add API key');
    const form = node('form'); form.method = 'dialog';
    form.append(node('h3', key ? (replacing ? 'Replace saved credential' : 'Rename saved key') : 'Add API key'));
    const formError = node('div', '', 'cube-key-error'); formError.setAttribute('role', 'alert'); formError.hidden = true;
    form.append(formError);
    const name = document.createElement('input');
    name.type = 'text'; name.maxLength = 100; name.required = true; name.value = key?.name || '';
    if (!replacing) {
      const label = node('label', 'Name'); label.append(name); form.append(label);
    }
    const credential = document.createElement('input');
    credential.type = 'password'; credential.autocomplete = 'new-password'; credential.spellcheck = false;
    credential.maxLength = 8192; credential.required = true;
    if (!key || replacing) {
      credential.id = `cube-gpt-credential-${++editorSequence}`;
      const label = node('label', 'API key'); label.htmlFor = credential.id;
      const entry = node('div', undefined, 'cube-key-credential-entry');
      const visibility = button('', () => {
        const showing = credential.type === 'password';
        credential.type = showing ? 'text' : 'password';
        visibility.setAttribute('aria-label', showing ? 'Hide API key' : 'Show API key');
        visibility.setAttribute('aria-pressed', String(showing));
        visibility.title = showing ? 'Hide API key' : 'Show API key';
        visibilityText.textContent = showing ? 'Hide' : 'Show';
        slash.style.display = showing ? 'none' : '';
      }, 'cube-key-visibility');
      visibility.setAttribute('aria-label', 'Show API key'); visibility.setAttribute('aria-pressed', 'false'); visibility.title = 'Show API key';
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
      const eye = document.createElementNS(svg.namespaceURI, 'path'); eye.setAttribute('d', 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z');
      const pupil = document.createElementNS(svg.namespaceURI, 'circle'); pupil.setAttribute('cx', '12'); pupil.setAttribute('cy', '12'); pupil.setAttribute('r', '3');
      const slash = document.createElementNS(svg.namespaceURI, 'path'); slash.setAttribute('d', 'M3 3 21 21');
      svg.append(eye, pupil, slash);
      const visibilityText = node('span', 'Show'); visibility.append(svg, visibilityText);
      entry.append(credential, visibility); form.append(label, entry);
      form.append(node('p', 'Stored for this Windows user. Only a masked suffix is shown after saving.', 'cube-key-muted'));
    }
    if (replacing) {
      form.append(node('p', `This replaces the credential for every model using “${key.name}”: ${(key.models || []).join(', ') || activeModel}.`, 'cube-key-scope'));
    }
    const consent = document.createElement('input'); consent.type = 'checkbox';
    if (detectsProvider) {
      const destinations = (state.providers || []).map(provider => `${provider.name}: ${provider.endpoint}/models`).join('; ');
      form.append(node('p', `Identify the provider using these model catalogs: ${destinations}. Each provider will receive the entered key.`, 'cube-key-scope'));
      const label = node('label', undefined, 'cube-key-toggle');
      consent.required = true;
      label.append(consent, node('span', 'I agree to send this key to the listed provider catalogs for identification.')); form.append(label);
      if (replacing) form.append(node('p', 'Replacement must identify the same provider. Add a different provider as a separate saved key.', 'cube-key-muted'));
    } else if (state?.endpoint) form.append(node('p', `Provider endpoint: ${state.endpoint}. Use an API key issued for this endpoint.`, 'cube-key-scope'));
    const progress = node('p', '', 'cube-key-muted'); progress.setAttribute('role', 'status'); progress.setAttribute('aria-live', 'polite'); form.append(progress);
    const actions = node('div', undefined, 'cube-key-actions');
    actions.append(button('Cancel', () => formDialog.close()));
    const save = node('button', key ? 'Save changes' : 'Add key', 'cube-key-primary'); save.type = 'submit'; actions.append(save); form.append(actions);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      saving = true; save.disabled = true; formError.hidden = true;
      for (const control of form.querySelectorAll('input, button')) control.disabled = true;
      progress.textContent = detectsProvider ? 'Checking provider catalogs… Saved keys are unchanged until one provider is identified.' : 'Saving key…';
      try {
        const fields = key ? (replacing ? { id: key.id, key: credential.value, confirm: true } : { id: key.id, name: name.value.trim() }) : { name: name.value.trim(), key: credential.value };
        if (detectsProvider) fields.detectConsent = consent.checked;
        state = await api(key ? (replacing ? 'replace' : 'rename') : 'add', fields);
        const saved = key ? state.keys.find(item => item.id === key.id) : state.keys.find(item => item.name === name.value.trim());
        if (detectsProvider) notice(`${saved?.provider || 'Provider'} identified. Key saved. Models are taken from its catalog; reopen the app to refresh the native model picker.`);
        credential.value = ''; formDialog.close(); renderState(); renderMenu();
      } catch (e) { progress.textContent = ''; formError.textContent = e.message; formError.hidden = false; }
      finally { saving = false; for (const control of form.querySelectorAll('input, button')) control.disabled = false; }
    });
    formDialog.append(form); document.body.append(formDialog);
    formDialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
    formDialog.addEventListener('close', () => { credential.type = 'password'; credential.value = ''; formDialog.remove(); }, { once: true });
    formDialog.showModal(); (replacing ? credential : name).focus();
  }
  function confirmDelete(key) {
    const confirmation = node('dialog', undefined, 'cube-keys-editor');
    confirmation.setAttribute('aria-label', 'Delete saved key');
    confirmation.append(node('h3', `Delete “${key.name}”?`));
    confirmation.append(node('p', `This removes the saved credential and all assignments. Affected models: ${(key.models || []).join(', ') || 'None'}.`));
    confirmation.append(node('p', 'This does not revoke the credential at the provider. Accepted requests may finish using their allocated credential.', 'cube-key-muted'));
    const actions = node('div', undefined, 'cube-key-actions');
    actions.append(button('Cancel', () => confirmation.close()), button('Delete saved key', async () => { confirmation.close(); await mutate('delete', { id: key.id, confirm: true }); }, 'cube-key-danger'));
    confirmation.append(actions); document.body.append(confirmation);
    confirmation.addEventListener('close', () => confirmation.remove(), { once: true }); confirmation.showModal();
  }
  async function discover(key) {
    error('');
    const model = activeModel;
    try {
      const result = await api('discover', { id: key.id });
      if (!dialog?.open || activeModel !== model) return;
      const models = result.models || result.data || [];
      const found = models.some(item => (typeof item === 'string' ? item : item?.id) === model);
      modelCheck = { id: key.id, revision: key.revision, model, found, until: Date.now() + 15000 };
      renderState();
    } catch (e) { error(e.message); }
  }
  function renderState() {
    if (!dialog?.open || !state?.pool) return;
    const focus = document.activeElement;
    const focusAction = focus?.dataset?.action, focusId = focus?.dataset?.keyId;
    modelLabel.textContent = activeModel === '__provider_setup__' ? 'API keys' : `API keys for ${activeModel}`;
    tableHost.replaceChildren();
    const tools = node('div', undefined, 'cube-key-toolbar');
    tools.append(toggle('Automatic fallback', !!state.pool.automaticFallback, enabled => mutate('fallback', { enabled })), toggle('Use Fallbacks for parallel requests', !!state.pool.parallelKeys, enabled => mutate('parallel', { enabled })), button('Add API key', () => showEditor(), 'cube-key-primary'));
    tableHost.append(tools);
    tableHost.append(node('p', 'Parallel requests share enabled Primary and Fallback keys on the selected provider when Automatic fallback is on. Requests containing provider-bound context keep its original key. Keys on the same account may share limits.', 'cube-key-muted'));
    if (state.detectProviders) tableHost.append(node('p', 'Each saved key keeps its detected provider. Fallback across providers requires a portable request and a recognized rejection before execution.', 'cube-key-muted'));
    else if (state.endpoint) tableHost.append(node('p', `Provider endpoint: ${state.endpoint}. Keys must be issued for this endpoint.`, 'cube-key-muted'));
    if (modelCheck?.model === activeModel && Date.now() < modelCheck.until) {
      const checked = state.keys?.find(k => k.id === modelCheck.id && k.revision === modelCheck.revision);
      if (checked) {
        const message = modelCheck.found ? 'lists this model. Send a message to confirm access.' : 'does not list this model. Check access with your provider or choose another model.';
        const result = node('p', checked.name + ' ' + message, 'cube-key-muted');
        result.setAttribute('role', 'status');
        tableHost.append(result);
      }
    }
    const scroll = node('div', undefined, 'cube-key-table-scroll'), table = node('table');
    const head = node('thead'), headers = node('tr');
    for (const name of ['Name', ...(state.detectProviders ? ['Provider'] : []), 'Masked API key', 'Enabled', 'Priority', 'Status', 'Actions']) headers.append(node('th', name));
    head.append(headers); table.append(head);
    const body = node('tbody');
    const keys = [...(state.keys || [])].sort((a, b) => {
      const order = id => id === state.pool.primaryId ? -1 : (state.pool.fallbackIds || []).includes(id) ? state.pool.fallbackIds.indexOf(id) : 1000;
      return order(a.id) - order(b.id) || a.name.localeCompare(b.name);
    });
    for (const key of keys) {
      const assignment = assigned(key.id), row = node('tr'), primary = key.id === state.pool.primaryId;
      const index = (state.pool.fallbackIds || []).indexOf(key.id);
      const nameCell = node('td', key.name);
      row.append(nameCell);
      if (state.detectProviders) row.append(node('td', key.provider || 'Configured provider'));
      row.append(node('td', key.masked, 'cube-key-masked'));
      const enabled = node('td');
      if (assignment) {
        const control = toggle(assignment.enabled ? 'On' : 'Off', !!assignment.enabled, value => mutate('enable', { id: key.id, enabled: value }));
        control.querySelector('input').dataset.action = 'enable'; control.querySelector('input').dataset.keyId = key.id; enabled.append(control);
      } else enabled.append(node('span', 'Not assigned', 'cube-key-muted'));
      row.append(enabled, node('td', primary ? 'Primary' : index >= 0 ? `Fallback ${index + 1}` : '—'));
      const status = !assignment ? 'Not assigned' : !assignment.enabled ? 'Off' : key.status || 'Ready';
      row.append(node('td', status, 'cube-key-status'));
      const actions = node('td', undefined, 'cube-key-row-actions');
      const addAction = (label, action, disabled = false) => {
        const control = button(label, action); control.disabled = disabled; control.dataset.keyId = key.id; control.dataset.action = label; actions.append(control);
      };
      if (!assignment && activeModel !== '__provider_setup__') addAction('Assign to this model', () => mutate('assign', { id: key.id }), !!key.catalogModels && !key.catalogModels.includes(activeModel));
      if (assignment && !primary) addAction('Make Primary', () => mutate('primary', { id: key.id }));
      if (index >= 0) {
        addAction('↑', () => move(key.id, -1), index === 0); actions.lastChild.setAttribute('aria-label', `Move ${key.name} up`);
        addAction('↓', () => move(key.id, 1), index === state.pool.fallbackIds.length - 1); actions.lastChild.setAttribute('aria-label', `Move ${key.name} down`);
      }
      addAction('Rename', () => showEditor(key)); addAction('Replace key', () => showEditor(key, true));
      addAction('Check models', () => discover(key));
      if (assignment) addAction('Remove from this model', () => mutate('remove', { id: key.id }));
      addAction('Delete saved key', () => confirmDelete(key));
      row.append(actions); body.append(row);
    }
    const pendingContexts = (state.pendingOpaqueContexts || []).filter(item => item.model === activeModel);
    const contextIds = new Set(pendingContexts.map(item => item.id));
    for (const id of contextDrafts.keys()) if (!contextIds.has(id)) contextDrafts.delete(id);
    for (const item of pendingContexts) {
      const draft = contextDrafts.get(item.id) || { keyId: '', revision: '', confirmed: false };
      if (draft.keyId && (!assigned(draft.keyId) || !keys.some(key => key.id === draft.keyId))) { draft.keyId = ''; draft.confirmed = false; }
      const selectedKey = keys.find(key => key.id === draft.keyId);
      if (selectedKey && draft.revision !== selectedKey.revision) { draft.revision = selectedKey.revision; draft.confirmed = false; }
      contextDrafts.set(item.id, draft);
      const card = node('section', undefined, 'cube-key-context-review');
      card.append(node('strong', `Conversation context ${item.reviewCode || item.id.slice(0, 8)}`), node('p', item.userDeclared ? 'This binding was declared by you. The provider has not verified ownership. Removing this declaration stops further use until you review it again; provider-observed ownership is retained.' : 'Match this review code with the conversation error. Choose the credential used by that conversation. This is your declaration of ownership, not verification by the provider. If you are unsure, start a new chat with readable context.', 'cube-key-muted'));
      if (item.userDeclared) {
        card.append(button('Remove user-declared binding', async () => {
          try { state = await api('release-context', { contextId: item.id, confirm: true }); contextDrafts.delete(item.id); renderState(); notice('User-declared binding removed. Provider-observed ownership was retained.'); } catch (e) { error(e.message); }
        }));
        tableHost.append(card); continue;
      }
      const select = node('select'); select.setAttribute('aria-label', 'Credential used by the original conversation');
      const placeholder = node('option', 'Choose the original key…'); placeholder.value = ''; placeholder.selected = true; select.append(placeholder);
      for (const key of keys) {
        const option = node('option', key.name); option.value = key.id;
        if (!assigned(key.id)) option.disabled = true;
        select.append(option);
      }
      select.value = draft.keyId;
      select.addEventListener('change', () => { draft.keyId = select.value; draft.revision = keys.find(key => key.id === select.value)?.revision || ''; draft.confirmed = false; confirmed.querySelector('input').checked = false; });
      const bind = button('Bind context to selected key', async () => {
        if (!select.value || !assigned(select.value)) { error('Assign the original credential to this model before binding context.'); return; }
        if (!confirmed.querySelector('input').checked) { error('Confirm that the selected key was used in the original conversation.'); return; }
        try { state = await api('claim-context', { contextId: item.id, keyId: select.value, expectedRevision: draft.revision, confirm: true }); contextDrafts.delete(item.id); renderState(); notice('Your context binding was saved. Retry the original message only if you recognize it.'); }
        catch (e) { error(e.message); }
      }, 'cube-key-primary');
      const confirmed = toggle('I recognize the selected key as the original conversation credential', draft.confirmed, value => { draft.confirmed = value; });
      card.append(select, confirmed, bind); tableHost.append(card);
    }
    if (!keys.length) {
      const row = node('tr'), cell = node('td', 'No saved API keys. Add a key to begin.'); cell.colSpan = 6; row.append(cell); body.append(row);
    }
    table.append(body); scroll.append(table); tableHost.append(scroll);
    const requests = (state.requests || []).filter(request => !request.model || request.model === activeModel);
    for (const request of requests) {
      const item = node('div', undefined, 'cube-key-request');
      item.append(node('span', request.message || request.status || 'Request in progress'));
      if (request.canRetry) item.append(button('Retry', async () => {
        try { state = await api('retry', { model: request.model || activeModel, requestId: request.requestId }); renderState(); await refresh(); }
        catch (e) { error(e.message); }
      }, 'cube-key-primary'));
      if (request.canRetry) item.append(button('Manage API keys…', () => { activeModel = request.model || activeModel; openPanel(); }));
      if (request.canCancel && (request.requestId || request.id)) item.append(button('Cancel', () => mutate('cancel', { requestId: request.requestId || request.id })));
      tableHost.append(item);
    }
    const enabledCount = assignments().filter(item => item.enabled).length;
    statusLine.textContent = !state.pool.automaticFallback && (!state.pool.primaryId || !assigned(state.pool.primaryId)?.enabled) ? 'Choose or enable a Primary key.' : `${enabledCount} enabled · Primary: ${keyName(state.pool.primaryId)}`;
    if (focusAction) {
      [...dialog.querySelectorAll('[data-action]')].find(element => element.dataset.action === focusAction && element.dataset.keyId === focusId)?.focus();
    }
  }
  async function openPanel() {
    if (!activeModel) activeModel = '__provider_setup__';
    // Close the model popover first, so its focus trap does not compete with the dialog.
    if (trigger?.getAttribute('aria-expanded') === 'true') trigger.click();
    if (!dialog) {
      dialog = node('dialog', undefined, 'cube-keys-dialog'); dialog.id = 'cube-gpt-keys'; dialog.setAttribute('aria-labelledby', 'cube-gpt-keys-title');
      const header = node('div', undefined, 'cube-key-header');
      modelLabel = node('h2'); modelLabel.id = 'cube-gpt-keys-title';
      header.append(modelLabel, button('Close', close));
      dialog.append(header, node('p', 'Assignments and On/Off controls apply to every chat using this model. Rename and replace affect all models using the saved key.', 'cube-key-muted'));
      panelError = node('div', '', 'cube-key-error'); panelError.setAttribute('role', 'alert'); panelError.hidden = true;
      tableHost = node('div'); statusLine = node('div', '', 'cube-key-summary'); statusLine.setAttribute('role', 'status');
      dialog.append(panelError, tableHost, statusLine, node('p', 'Keys can share provider account or project limits. Adding keys does not guarantee more capacity. Credentials stay protected for this Windows user.', 'cube-key-muted'));
      document.body.append(dialog);
      dialog.addEventListener('close', () => { modelCheck = null; error(''); if (trigger?.isConnected) trigger.focus(); });
    }
    modelLabel.textContent = `API keys for ${activeModel}`;
    if (!dialog.open) dialog.showModal();
    error('');
    if (state?.pool?.model === activeModel) renderState();
    await refresh();
  }
  function start() {
    if (!document.body) return;
    // Dialogs are portals, so inherit the live app's font stack explicitly.
    // Read it again when the theme/host font changes rather than naming a font.
    function inheritAppFont() {
      const family = getComputedStyle(document.body).fontFamily;
      if (document.documentElement.style.getPropertyValue('--cube-gpt-font') !== family) document.documentElement.style.setProperty('--cube-gpt-font', family);
    }
    inheritAppFont();
    document.fonts?.ready.then(inheritAppFont).catch(() => {});
    const css = node('style'); css.textContent = __CUBE_GPT_KEYS_CSS__; document.head.append(css);
    let updateState = { state: 'checking', version: null }, updateIndicator = null;
    function renderUpdate() {
      if (!updateIndicator) {
        updateIndicator = node('div', undefined, 'cube-update-indicator');
        updateIndicator.id = 'cube-gpt-update-indicator';
        updateIndicator.setAttribute('role', 'status'); updateIndicator.setAttribute('aria-live', 'polite');
        const ring = node('span', undefined, 'cube-update-ring'); ring.setAttribute('aria-hidden', 'true');
        const words = node('span', undefined, 'cube-update-words'); words.append(node('strong'), node('span'));
        updateIndicator.append(ring, words); document.body.append(updateIndicator);
      }
      const visible = ['checking', 'downloading', 'verifying', 'ready'].includes(updateState.state);
      updateIndicator.hidden = !visible;
      updateIndicator.dataset.state = updateState.state;
      updateIndicator.classList.toggle('cube-update-complete', updateState.state === 'ready');
      const text = { checking: 'Checking for updates', downloading: 'Downloading update', verifying: 'Verifying update', ready: 'Update ready · restarting' }[updateState.state] || '';
      const heading = updateIndicator.querySelector('strong');
      const detail = updateIndicator.querySelector('.cube-update-words > span');
      if (heading.textContent !== text) heading.textContent = text;
      if (detail.textContent !== 'Cube-GPT will restart automatically') detail.textContent = 'Cube-GPT will restart automatically';
      updateIndicator.title = updateState.version ? `${text} · ${updateState.version}. Cube-GPT will restart automatically.` : `${text}. Cube-GPT will restart automatically when an update is ready.`;
      // Follow the real sidebar title. A fixed fallback remains visible if the
      // sidebar is collapsed or a future vendor layout omits that title.
      const title = [...document.querySelectorAll('button, h1, h2, span')].find(element => {
        if (element.closest('#cube-gpt-update-indicator')) return false;
        const rect = element.getBoundingClientRect();
        return /^(?:ChatGPT(?: Work)?|Cube-GPT|Codex)$/.test(element.textContent.trim()) && rect.width > 30 && rect.width < 280 && rect.height > 10 && rect.height < 64 && rect.left < 320 && rect.top < 160;
      });
      const rect = title?.getBoundingClientRect();
      // Reserve real space in the sidebar header. A fixed card below its title
      // covers New chat and Projects in the shipped vendor layout.
      const titleBar = title?.closest('[class*="navigation-header"]');
      const header = titleBar?.parentElement;
      const inSidebar = header?.closest('nav[aria-label="Home"]');
      const docked = Boolean(header && inSidebar);
      const appMenu = document.querySelector('[role="menubar"][aria-label="Application menu"]');
      const compact = Boolean(!docked && appMenu?.parentElement);
      const container = docked ? header : (compact ? appMenu.parentElement : document.body);
      if (updateIndicator.parentElement !== container) container.append(updateIndicator);
      if (docked && titleBar.nextElementSibling !== updateIndicator) titleBar.after(updateIndicator);
      updateIndicator.classList.toggle('cube-update-docked', docked);
      updateIndicator.classList.toggle('cube-update-titlebar', compact);
      updateIndicator.style.left = docked || compact ? '' : (rect ? `${Math.max(12, rect.left)}px` : '16px');
      updateIndicator.style.top = docked || compact ? '' : (rect ? `${rect.bottom + 12}px` : '56px');
    }
    const onUpdate = (_event, value) => {
      if (!value || !['checking', 'downloading', 'verifying', 'idle', 'unavailable', 'ready'].includes(value.state)) return;
      updateState = value; renderUpdate();
    };
    if (typeof ipcRenderer.on === 'function') {
      ipcRenderer.on('cube-gpt:update-state', onUpdate);
      ipcRenderer.invoke('cube-gpt:update-state').then(value => onUpdate(null, value)).catch(() => {});
    }
    document.addEventListener('click', event => {
      if (!(event.target instanceof Element) || event.target.closest('[data-cube-gpt-key-menu], #cube-gpt-keys')) return;
      const selected = event.target.closest('button, [role="button"]');
      const label = selected?.querySelector('[data-model-selection-label]');
      const model = label?.getAttribute('data-model-selection-label');
      if (!selected || !model || !selected.closest('[data-composer-model-picker]') && !selected.querySelector('[class*="ModelPickerTrigger"]')) return;
      trigger = selected;
      if (activeModel !== model) { activeModel = model; state = null; menuFingerprint = ''; }
      setTimeout(() => { attachMenu(); refresh(); }, 0);
    }, true);
    const observer = new MutationObserver(() => {
      if (renderQueued) return;
      renderQueued = true; queueMicrotask(() => { renderQueued = false; inheritAppFont(); renderUpdate(); detectModel(); attachMenu(); });
    });
    observer.observe(document.body, { subtree: true, childList: true });
    function detectModel() {
      if (dialog?.open) return;
      const labels = [...document.querySelectorAll('[data-composer-model-picker] [data-model-selection-label]')];
      const label = labels.find(element => element.getAttribute('data-model-selection-label') && element.getClientRects().length);
      const selected = label?.closest('button, [role="button"]'), model = label?.getAttribute('data-model-selection-label');
      let setupButton = document.getElementById('cube-gpt-key-setup');
      if (!selected && !setupButton) {
        setupButton = button('Manage API keys…', openPanel, 'cube-key-setup'); setupButton.id = 'cube-gpt-key-setup'; document.body.append(setupButton);
      } else if (selected && setupButton) setupButton.remove();
      if (selected && model && model !== activeModel) { activeModel = model; trigger = selected; state = null; menuFingerprint = ''; refresh(); }
    }
    detectModel();
    pollTimer = setInterval(() => {
      if (activeModel) refresh();
    }, 2000);
    window.addEventListener('resize', renderUpdate);
    window.addEventListener('pagehide', () => { observer.disconnect(); clearInterval(pollTimer); window.removeEventListener('resize', renderUpdate); ipcRenderer.removeListener?.('cube-gpt:update-state', onUpdate); }, { once: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
