/* Cube-GPT 1.1.7: signed background updates and automatic normal app restart. */
(() => {
  'use strict';
  const { app, ipcMain, BrowserWindow } = require('electron');
  const { spawn } = require('node:child_process');
  const path = require('node:path');
  const fs = require('node:fs');
  const channel = 'cube-gpt:update-state';
  const allowedStates = new Set(['checking', 'downloading', 'verifying', 'idle', 'unavailable', 'ready']);
  let current = { state: 'checking', version: null }, worker = null, timer = null, quitting = false, restarting = false, restartTimer = null;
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
  function check() {
    if (quitting || restarting || worker) return;
    const root = path.dirname(path.dirname(process.execPath));
    const profile = process.env.CUBE_GPT_COMPANY_DATA;
    const systemRoot = process.env.SystemRoot;
    if (!profile || !path.isAbsolute(profile) || !systemRoot || !path.isAbsolute(systemRoot)) {
      publish({ state: 'unavailable', version: null }); schedule(); return;
    }
    const helper = path.join(root, 'Company-UpdateWorker.ps1');
    try {
      if (!fs.statSync(helper).isFile()) throw Error('Missing updater');
      // Never forward provider credentials or the broker capability to this
      // public-download helper. It uses the pinned public signing key only.
      const env = {};
      for (const name of ['SystemRoot', 'WINDIR', 'LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP', 'USERPROFILE', 'PATH', 'PATHEXT', 'COMSPEC']) {
        if (process.env[name]) env[name] = process.env[name];
      }
      publish({ state: 'checking', version: null });
      worker = spawn(path.join(systemRoot, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe'),
        ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', helper,
          '-InstallRoot', root, '-CompanyDataDirectory', profile, '-AppProcessId', String(process.pid)],
        { cwd: root, env, windowsHide: true, detached: true, stdio: ['ignore', 'pipe', 'ignore'] });
      let buffered = '', invalid = false;
      worker.stdout.on('data', chunk => {
        if (invalid || restarting || quitting) return;
        buffered += chunk.toString('utf8');
        if (buffered.length > 16384) { invalid = true; worker.kill(); return; }
        let newline;
        while ((newline = buffered.indexOf('\n')) >= 0) {
          const line = buffered.slice(0, newline).trim(); buffered = buffered.slice(newline + 1);
          if (!line) continue;
          try {
            const value = JSON.parse(line);
            if (!allowedStates.has(value.state) || (value.version !== null && value.version !== '' && !/^\d{1,9}\.\d{1,9}\.\d{1,9}$/.test(value.version))) throw Error('Invalid updater state');
            if (value.state === 'ready' && !value.version) throw Error('Missing version');
            publish({ state: value.state, version: value.version || null });
            if (value.state === 'ready') {
              restarting = true;
              // Leave one visible completion beat for the full ring, then use
              // Electron's normal close/quit handling. The helper waits for us.
              restartTimer = setTimeout(() => app.quit(), 1500);
              break;
            }
          } catch { invalid = true; worker.kill(); break; }
        }
      });
      worker.on('error', () => { if (!restarting) publish({ state: 'unavailable', version: null }); });
      worker.on('close', () => {
        worker = null;
        if (restarting && !quitting) {
          clearTimeout(restartTimer); restarting = false;
          publish({ state: 'unavailable', version: null });
        }
        if (!restarting) { if (current.state !== 'idle') publish({ state: 'unavailable', version: null }); schedule(); }
      });
    } catch { worker = null; publish({ state: 'unavailable', version: null }); schedule(); }
  }
  app.on('before-quit', () => { quitting = true; clearTimeout(timer); if (worker && !restarting) worker.kill(); });
  app.whenReady().then(check);
})();
