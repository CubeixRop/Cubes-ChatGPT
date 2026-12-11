/* Cube-GPT 1.1.7: native-only authenticated credential-management bridge. */
(() => {
  'use strict';
  const { ipcMain } = require('electron');
  const fs = require('node:fs');
  const http = require('node:http');
  const channel = 'cube-gpt:keys';
  const operations = new Set(['state', 'add', 'rename', 'replace', 'assign', 'enable', 'primary', 'order', 'remove', 'delete', 'fallback', 'discover', 'cancel', 'retry']);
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
    for (const field of ['model', 'id', 'name', 'key', 'requestId']) {
      if (input[field] !== undefined) {
        if (typeof input[field] !== 'string' || input[field].length > (field === 'key' ? 8192 : 512)) throw Error('Invalid API key request.');
        body[field] = input[field];
      }
    }
    for (const field of ['enabled', 'confirm']) {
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
    if (!sessionPath) throw Error('The API key manager is unavailable. Start Cube-GPT through its launcher.');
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
