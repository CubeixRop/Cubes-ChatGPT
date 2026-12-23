/* Cube-GPT 1.1.9: signed background updates and automatic normal app restart. */
(() => {
  'use strict';
  const { app, ipcMain, BrowserWindow } = require('electron');
  const { spawn } = require('node:child_process');
  const path = require('node:path');
  const fs = require('node:fs');
  const channel = 'cube-gpt:update-state';
  const allowedStates = new Set(['checking', 'downloading', 'verifying', 'idle', 'unavailable', 'ready']);
  let current = { state: 'checking', version: null }, worker = null, timer = null, quitting = false, restarting = false, restartTimer = null, restartAttempted = false, beforeQuitEvent = null, committed = false, readyNonce = null;
  function trusted(event) {
    if (!event.senderFrame || event.senderFrame !== event.sender.mainFrame) return false;
    try {
      const url = new URL(event.senderFrame.url);
      return url.protocol === 'app:' && url.hostname === '-' && !url.username && !url.password && !url.port &&
        ['/index.html', '/detached-window.html'].includes(url.pathname);
    } catch { return false; }
  }
  function publish(value) {
    current = value;
    for (const window of BrowserWindow.getAllWindows()) {
      if (!window.isDestroyed()) window.webContents.send(channel, current);
    }
  }
  // Read-only IPC. A webview cannot trigger downloads, choose a path or restart.
  ipcMain.handle(channel, event => trusted(event) ? current : { state: 'unavailable', version: null });
  function schedule() {
    if (!quitting && !restarting) timer = setTimeout(check, 60000);
  }
  function cancelWorker() {
    if (!worker) return;
    // The private fixed pipe cancels network IO and lets the helper's finally
    // blocks clean only that attempt's download/stage. Never hard-kill it.
    try { worker.stdin.write('cancel\n'); worker.stdin.end(); } catch { }
  }
  function recoverCancelledQuit() {
    if (committed) return;
    quitting = false; restarting = false; restartAttempted = false; beforeQuitEvent = null; readyNonce = null;
    clearTimeout(restartTimer); cancelWorker();
    publish({ state: 'unavailable', version: null });
    if (!worker) schedule();
  }
  function check() {
    if (quitting || restarting || worker) return;
    const root = path.dirname(path.dirname(process.execPath));
    const profile = process.env.CUBE_GPT_COMPANY_DATA;
    const systemRoot = process.env.SystemRoot;
    const fullyQualified = value => typeof value === 'string' && path.isAbsolute(value) && path.parse(value).root.length > 1;
    if (!fullyQualified(profile) || !fullyQualified(systemRoot)) {
      publish({ state: 'unavailable', version: null }); schedule(); return;
    }
    const helper = path.join(root, 'Company-UpdateWorker.ps1');
    const bridge = path.join(root, 'company-cli.exe');
    try {
      if (!fs.statSync(helper).isFile() || !fs.statSync(bridge).isFile()) throw Error('Missing updater');
      // Never forward provider credentials or the broker capability to this
      // public-download helper. It uses the pinned public signing key only.
      const env = {};
      for (const name of ['SystemRoot', 'SystemDrive', 'WINDIR', 'LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'USERPROFILE', 'PATH', 'PATHEXT', 'COMSPEC']) {
        if (process.env[name]) env[name] = process.env[name];
      }
      publish({ state: 'checking', version: null });
      // The detached native bridge survives libuv's attached-child job cleanup
      // and starts Windows PowerShell with supported hidden console handles.
      worker = spawn(bridge, ['--update-worker', profile, String(process.pid)],
        { cwd: root, env, windowsHide: true, detached: true, stdio: ['pipe', 'pipe', 'ignore'] });
      let buffered = '', invalid = false;
      worker.stdin.on('error', () => {});
      worker.stdout.on('data', chunk => {
        if (invalid || restarting || quitting) return;
        buffered += chunk.toString('utf8');
        if (buffered.length > 16384) { invalid = true; cancelWorker(); return; }
        let newline;
        while ((newline = buffered.indexOf('\n')) >= 0) {
          const line = buffered.slice(0, newline).trim(); buffered = buffered.slice(newline + 1);
          if (!line) continue;
          try {
            const value = JSON.parse(line);
            if (!allowedStates.has(value.state) || (value.version !== null && value.version !== '' && (typeof value.version !== 'string' || !/^(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2,3}$(?![\s\S])/.test(value.version)))) throw Error('Invalid updater state');
            if (value.state === 'ready' && (!value.version || typeof value.nonce !== 'string' || !/^[a-f0-9]{32}$/.test(value.nonce))) throw Error('Missing ready acknowledgement nonce');
            publish({ state: value.state, version: value.version || null });
            if (value.state === 'ready') {
              restarting = true; readyNonce = value.nonce;
              // Leave one visible completion beat for the full ring, then use
              // Electron's normal close/quit handling. The helper waits for us.
              restartTimer = setTimeout(() => {
                restartAttempted = true; app.quit();
              }, 1500);
              break;
            }
          } catch { invalid = true; cancelWorker(); break; }
        }
      });
      worker.on('error', () => { if (!restarting) publish({ state: 'unavailable', version: null }); });
      worker.on('close', () => {
        worker = null;
        if (restarting && !quitting) {
          clearTimeout(restartTimer); restarting = false; restartAttempted = false; readyNonce = null;
          publish({ state: 'unavailable', version: null });
        }
        if (!restarting) { if (current.state !== 'idle') publish({ state: 'unavailable', version: null }); schedule(); }
      });
    } catch { worker = null; publish({ state: 'unavailable', version: null }); schedule(); }
  }
  app.on('before-quit', event => {
    // The vendor deliberately cancels will-quit while draining its services,
    // then calls app.quit() again. Both before-quit events belong to that same
    // operation. Only an actually prevented before-quit invalidates its intent.
    if (beforeQuitEvent && beforeQuitEvent.defaultPrevented) recoverCancelledQuit();
    beforeQuitEvent = event;
    quitting = true; clearTimeout(timer);
    if (!restartAttempted) {
      restarting = false; readyNonce = null; clearTimeout(restartTimer); cancelWorker();
    }
    // Observe prevention after every listener has run, including listeners
    // registered later. The next event and final quit also check synchronously
    // so a manual exit in the same tick cannot reuse canceled restart intent.
    queueMicrotask(() => {
      if (!committed && beforeQuitEvent === event && event && event.defaultPrevented) recoverCancelledQuit();
    });
  });
  // before-quit and will-quit can be canceled by vendor handlers. The final
  // quit event is the only native permission to relaunch after this exit.
  app.on('quit', () => {
    if (beforeQuitEvent && beforeQuitEvent.defaultPrevented) recoverCancelledQuit();
    committed = true; clearTimeout(timer);
    if (restartAttempted && restarting && worker && readyNonce) {
      try { worker.stdin.end(`restart:${readyNonce}\n`); } catch { }
    } else cancelWorker();
  });
  app.whenReady().then(check);
})();
