# Model-menu key management

`patch_app.py` extends the pinned native app archive. It appends a narrow native
IPC handler to `.vite/build/early-bootstrap.js` and an isolated-world DOM
extension to `.vite/build/preload.js`. The renderer archive is unchanged.

The extension attaches an API keys section to the actual model popover. It reads
the model identifier from the clicked composer's `data-model-selection-label`,
then opens a native HTML dialog within the same app window. It never substitutes
the default configured model for an unknown selected model.

The main-process bridge accepts requests only from the main frame at
`app://-/index.html` or `app://-/detached-window.html`. The broker's random token
is read in the main process from `CUBE_GPT_BROKER_SESSION`; it is never returned
to the renderer or exposed on `window`. IPC fields and operations are restricted.
The native HTTP client accepts only the loopback `/admin` endpoint and does not
follow redirects.

The patcher pins the original main/preload hashes, recomputes ASAR integrity,
removes only stale bytecode entries for the changed files, and verifies every
unchanged packed entry. It refuses in-place writes, existing output paths, and
unreviewed upstream sources. Keep the resulting JSON audit alongside release
build evidence. It does not establish that the app launches: that requires a
separate packaged-app check.

Build into a new isolated output path:

```powershell
python ui/patch_app.py --source '<original-app.asar>' --output '<new-app.asar>' --report '<new-audit.json>'
```

Run offline integrity and native bridge checks:

```powershell
python -m unittest discover -s ui -p 'test_*.py'
node ui/test_bridge.cjs
```

Run the DOM component checks with Playwright and an available headless browser:

```powershell
$env:PLAYWRIGHT_MODULE = '<absolute-path-to-playwright-package>'
$env:EDGE_PATH = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node ui/test_dom.cjs
```

The DOM harness exercises the production UI code in a real browser with a
simulated native broker. It removes the app-origin early-return solely inside
the harness. It is neither a packaged-app test nor live-provider verification.
The separate bridge checks verify rejection of untrusted frames, invalid
operations, and invalid local endpoints.

Before publishing, verify model-menu placement, actual native IPC, real broker
CRUD, streaming status, cancellation, keyboard interaction, and screenshots in
the packaged app using an isolated demonstration profile.
