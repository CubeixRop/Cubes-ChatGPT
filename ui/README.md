# Model-menu key management

`patch_app.py` extends the pinned native app archive. It appends a narrow native
IPC handler to `.vite/build/early-bootstrap.js` and an isolated-world DOM
extension to `.vite/build/preload.js`. For 1.1.8, `patch_astra.py` also checks the
pristine renderer hash, patches the two reviewed picker and slider modules,
and verifies every other entry. Persistent is available only for 6.3 Astra
when the native catalog advertises the setting. The executable records the
new integrity hashes for both archives.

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
python ui/patch_app.py --source '<original-app.asar>' --output '<new-app.asar>' --report '<new-audit.json>' --source-exe '<original-ChatGPT.exe>' --output-exe '<new-ChatGPT.exe>' --source-webview '<original-webview.asar>' --output-webview '<new-webview.asar>'
```

Run offline integrity and native bridge checks:

```powershell
python -m unittest discover -s ui -p 'test_*.py'
node ui/test_bridge.cjs
node ui/test_updates.cjs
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

`update-main.js` starts the fixed `Company-UpdateWorker.ps1` helper through the
already bundled CLI's detached `--update-worker` mode immediately after Electron
is ready, then checks again 60 seconds after each completed
check. There is no six-hour cache suppression. The running app uses the public
signed manifest directly, avoiding anonymous GitHub REST API limits. Network
availability, GitHub propagation and download time still affect delivery time.
The helper stages and verifies a complete immutable replacement with the same
pinned signing key and package inventory checks as launch-time updates. It does
not modify active files or receive provider credentials or a publisher token.

The sidebar notice shows an animated circular loader and says the app will
restart automatically. Only a fully verified newer bundle fills the circle.
Electron then quits normally; the helper waits for that exact process to exit
and starts the new bundle with the same company profile. A failed check keeps
the current app open. Automatic restart may interrupt active work; the feature
does not claim that an in-flight generation survives a process restart. The
helper does not forcibly terminate processes if a normal quit is refused.
Only Electron's final `quit` event sends a matching per-worker acknowledgement
through a private stdin pipe. A user close, pipe EOF without acknowledgement,
invalid acknowledgement or canceled quit never authorizes relaunch. A prevented
`before-quit` event cancels restart intent. The vendor's legitimate `will-quit`
service drain and subsequent recursive quit retain it, including slow drains.
After the exact owner exits, the helper bounds the final acknowledgement drain.
Cancellation aborts network IO and
cooperatively unwinds hashing/extraction so the existing `finally` blocks remove
only that attempt's incomplete download/stage; it does not hard-kill the helper.
Read-only native update IPC accepts only trusted main frames. All added UI
copies the current app body's computed font family, including dialogs.

The pinned native executable enforces the archive's header hash. The patcher
updates its fixed-size integrity resource to match the new archive rather than
disabling verification. This intentional executable change invalidates the
original vendor Authenticode signature. Cube-GPT's signed package metadata must
cover the resulting executable and archive together.

The 1.1.7 packaged-app check used an isolated profile with fake credentials on a
hidden native Windows desktop. Actual model-menu placement, native IPC, add,
replace, rename, assignment, enabled controls, Primary selection, Fallback order,
removal and deletion were exercised through the app. Nonsecret broker metadata
was read back after the actions. A deliberately prepared second-model assignment
verified the deletion warning and global scope; it was not a provider model.

The finished UI also displayed real broker capacity states from a synthetic
local provider: Primary cooling down, Fallback in use, and queued waiting.
Clicking its actual Cancel control returned `499 cancelled` and left no queued
request. These checks are not live Xingchi concurrency verification.

The app, bundled CLI and broker were then launched from the signed updater's
verified 1.1.7 target, using the same isolated profile. The key library and model
assignments persisted, and the in-app management panel still opened. This empty
demonstration profile does not establish preservation of existing chat history.

Real captures and six rendered tutorial pictures are indexed in
[`docs/tutorial-1.1.7/README.md`](../docs/tutorial-1.1.7/README.md). The tutorial
uses framing and explanatory text around original captures; it does not
fabricate application UI.
