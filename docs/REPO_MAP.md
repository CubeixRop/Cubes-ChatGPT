# Repository map

Read [../AGENTS.md](../AGENTS.md) and [HANDOFF.md](HANDOFF.md) first. The 1.1.9 tree extends the read-only repository map with the new catalog, renderer patch, two current 1.1.9 desktop captures and five historical 1.1.8 captures. Check the current branch and inventory with `git ls-files` before using a path.

Start with the [setup index](README.md), [standalone 1.2.4 guide](portable-1.2.4.md) or [MCP configuration](portable-1.2.2.md#connect-an-mcp-server). The detailed managed Windows inventory below describes the 1.1.9 release tree.

## Standalone 1.2.4 on portable-shared-core

[Release v1.2.4](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4) uses `6bc940f` for both binaries. [Run 52538799648](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52538799648) ran `.github/workflows/portable.yml`. See [the handoff](HANDOFF.md) for signed upgrade, Windows relaunch, CI and anonymous download evidence.

- `portable/src/bin/desktop.rs` and Android `Workspaces.kt` provide **Add API key** during standalone sign-in or connection. `Chat.kt` owns the mobile workspace switcher, drawer and composer. `ChatModel.generate` and desktop **Images** use `portable/src/images.rs`: only the selected OmniAI provider uses `openai/gpt-image-2.6-flare`. JarvisAI uses the Responses image tool. The managed Windows model-menu key library is separate.
- `AndroidUpdates.kt` checks stable GitHub releases, using [android-updates.json](android-updates.json) on this branch when rate-limited. It verifies size, digest, package, increasing version and signing certificate. `UpdateUi.kt` handles **Customize** and Android installation confirmation. `tests/android_updates.py` exercises package replacement on a disposable emulator. `portable/sign-android.ps1` signs the release APK offline. Keep GitHub Latest on managed Windows 1.1.9.
- `docs/mobile-1.2.4/` contains signed Android connection captures, a workspace and Images walkthrough from CI with the signed app’s post-publication update panel, and a Windows setup diagram. These illustrations accompany the repository guide.

At the 1.2.4 guide update, `git ls-files` lists 235 files: root 4, `.github/` 4, `broker/` 11, `client/` 14, `docs/` 63, `graphify-out/` 3, `launcher/` 10, `portable/` 68, `publisher/` 18, `tests/` 19, `tools/` 10 and `ui/` 11. The three graph outputs are the JSON graph, HTML viewer and report. The 44 PNGs comprise 32 managed guide images and captures, four 1.2.2, five 1.2.3 and three 1.2.4 illustrations.

## Android 1.2.3 and PC tutorial

[Android and PC setup](portable-1.2.3.md) covers the signed Android 1.2.3 APK and standalone Windows 1.2.2 EXE. `mobile-1.2.3/` contains annotated Android connection, model effort and Codex captures from run 52449600640, plus a Windows setup diagram. The 1.2.3 release tag identifies the Android build source. The PC executable comes from the versioned 1.2.2 release.

## Android 1.2.3 effort control

[Effort walkthrough](portable-1.2.3.md) shows `Effort.kt`, the header and composer entry points in `Chat.kt`, and the per-chat setting in `ChatModel.kt`. `portable/src/lib.rs` filters catalog capabilities and eligible routes; `portable/src/context.rs` includes the override when calculating the request budget. `portable/src/tests.rs` checks the request values, and `tests/android_mobile.py` exercises the controls.

## Standalone 1.2.2 inventory

This branch has 216 tracked files at the guide update. Both branches add the 1.2.0 and 1.2.2 setup guides and four illustrations under `docs/mobile-1.2.2/` to the 145-file baseline below. The additional 65 files on `portable-shared-core` are the 61 files under `portable/`, two Android emulator scripts under `tests/` and the `portable.yml` and `android-release-check.yml` workflows.

## Tracked files in the 1.1.9 tree

| Area | Files | Purpose |
| --- | ---: | --- |
| Root | 4 | Git attributes, ignore rules, agent instructions and user guide |
| `.github/` | 2 | Manual draft assembly workflows |
| `broker/` | 11 | Credential manager, request routing, catalog and upstream notices |
| `client/` | 14 | Startup, profile repair, signed updates |
| `docs/` | 46 | Guides, captures and release handoff |
| `graphify-out/` | 3 | Generated navigation graph |
| `launcher/` | 10 | Windows EXE and shortcut |
| `publisher/` | 18 | Signing, draft uploads, bundled CLI |
| `tests/` | 16 | Startup, updates and native integration |
| `tools/` | 10 | ZIP, EXE and repair builders |
| `ui/` | 11 | Model picker, key manager and update integration |
| **Total** | **145** | |

No vendor app/runtime, release EXE, private profile, signing private key, or complete package manifest is tracked. They are authenticated external build inputs or generated outputs. There is no root package/project dependency manifest, solution or project file. Read each component's prerequisites.

## Runtime and trust flow

```mermaid
flowchart TD
    EXE[Native launcher] --> STORE[BundleStore: embedded ZIP and exact inventory]
    DIRECT[Direct ChatGPT.exe] --> START
    STORE --> START[Start-Company.ps1]
    START --> UPDATE[Signed update selection]
    UPDATE --> APP[Native app with isolated company profile]
    APP --> CLI[Bundled company-cli.exe]
    CLI --> NATIVE[Bundled native app-server]
    NATIVE --> BROKER[Authenticated loopback broker]
    BROKER --> PROVIDER[Configured provider HTTPS endpoint]
    APP --> MENU[Native model-menu key panel]
    MENU --> IPC[Restricted native IPC]
    IPC --> BROKER
```

Published 1.1.6 uses its single-credential startup flow; the broker/menu branches above belong to the 1.1.7 and later implementations. The maintained UI patch changes app.asar, webview.asar and both integrity hashes in the executable. All three files must be covered by the final package manifest and signed update. Original vendor Authenticode no longer covers the modified executable.

The update controller uses the fixed worker through an early mode of the bundled CLI. It stages a verified package, shows warning/progress, and acknowledges restart only through a private nonce at Electron's final quit. The helper binds the old process path/start time and restarts the verified target with the same profile. Closure alone does not prove replacement launch.

## Complete tracked path inventory

**Root** - `.gitattributes` preserves the exact upstream catalog, prompt and license bytes. `.gitignore` excludes component outputs/caches; `README.md` is the branch-specific user guide. New guidance consists of `AGENTS.md`, `docs/HANDOFF.md`, and this file. Root untracked `build/` and graph caches are not a release input merely because they exist.

**`.github/workflows/`:** `assemble-company-release.yml` reconstructs verified uploaded ZIP parts in an existing draft. `assemble-patched-release.yml` performs exact raw ZIP/EXE assembly. Both are manual `workflow_dispatch`; neither publishes. Inspect the active workflow before copying a publisher template: the older main-branch patched template omits behavior present in the active workflow. No push/PR test CI was found in the inspected default tree.

**`client/`:**

| Files | Role |
| --- | --- |
| `START-CHATGPT.cmd`, `Start-Company.ps1` | Portable app entry and startup coordinator |
| `CHECK-FOR-UPDATES.cmd` | Explicit update check |
| `CHANGE-API-KEY.cmd` | Legacy credential-change entry; 1.1.7 and later direct routine changes to the in-app manager |
| `START-REPAIRED-CHATGPT.cmd`, `Repair-InstalledChatGPT.ps1` | Installed-app compatibility repair entry |
| `Company-ProfileRepair.ps1` | TOML preservation, access settings and narrowly matched provider correction |
| `Company-Update.ps1` | Signature, version, download, cache and exact inventory checks |
| `Company-UpdateWorker.ps1` | Release-only native background update/restart helper |
| `company-config.toml` | New-profile defaults; inspect branch-specific provider/access settings |
| `compaction-settings.json` | Per-chat cadence configuration |
| `update-settings.json` | Update trust/version template; overlay must set actual target version |
| `release-public-key.xml` | Public verification key; preserve signing identity |
| `README.txt` | Packaged user guide |

`Start-Company.ps1` chooses a verified bundle, prepares isolated profile/runtime state, starts the broker for supported managed profiles, configures the bundled CLI, launches the app, and transfers broker lifetime ownership. Custom/inline authorization profiles require their documented compatibility path.

**`launcher/`:** `CubeGpt.cs` is the WinForms entry, local EXE installation, shortcut and access-settings UI. `BundleStore.cs` verifies the `CUBEGPT1` embedded payload footer, pinned manifest, safe paths, exact inventory, extraction/staging, and installed baseline. `CredentialStore.cs` implements legacy CurrentUser-DPAPI compatibility. `app.manifest` supplies as-invoker, long-path and DPI settings. `build_exe.py` compiles/appends the reviewed full ZIP and emits `exe-build.json`. `Test-CredentialStore.ps1` needs a compiled test library. `tests/test_bundle_store.py`, `tests/test_native_auth.py`, and `tests/test_native_settings.py` exercise synthetic native boundaries. Release-only `tests/test_build_exe.py` checks builder version validation.

**`publisher/`:** `Publisher.Common.ps1` holds shared repository/version/package/signing/draft/upload checks. `Initialize-ReleaseSigning.ps1` creates a missing DPAPI signing key and exports its public key; it is not an orientation command. `Publish-CompanyRelease.ps1` prepares signed metadata and optionally creates/uploads/publishes releases. `README.md` documents trust and publication. Release-only `Sign-RepairMetadata.ps1` signs a constrained repair payload. `Test-Publisher.ps1` uses offline temporary keys. `Upload-CompanyReleaseChunks.py` and `Test-ReleaseChunks.py` implement/test verified resumable draft uploads.

**`publisher/compaction/`:** `CompanyCli.cs` transparently bridges the native engine, broker overrides and persistent compaction; current release work adds its fixed native update-worker bridge. `FakeCodex.cs` is an executable test fixture. `build.ps1` compiles the GUI-subsystem bridge and copies `compaction-settings.json`. `README.md` defines turn counts and repair boundaries. `test_proxy.py` exercises compiled protocol/state behavior; `test_real_engine.py` checks actual bundled schema/startup with an external prepared package.

**`publisher/github-workflow/`:** `assemble-company-release.yml`, `assemble-patched-release.yml`, and `test_assemble_workflow.py` are templates and workflow/assembly checks. Active and template copies require deliberate review; historical main copies differ. Workflow tests need PyYAML.

**`tools/`:** `raw_zip_release.py`, `RAW-ZIP-RELEASE.md`, and `test_raw_zip_release.py` cover the older pinned 1.1.0 root-only raw-record recipe. It is not the vendor-changing 1.1.7 build path. `assemble_exe.py` and `test_assemble_exe.py` reconstruct exact reviewed EXE bytes from the stub, ZIP and footer metadata. Release-only `build_full_release.py` / `test_build_full_release.py` build reviewed root/vendor changes over the authenticated 1.1.6 ZIP. Release-only `build_repair.py`, `Apply-CubeGPT-Repair.ps1`, and `test_repair.py` create/apply a signed complete-file repair with source/final inventories and rollback. Repair tests need `cryptography`.

**`tests/`:** The public, signed v1.1.2 company-update.json under `tests/fixtures/` verifies legacy release trust offline. Shared PowerShell checks are `Test-CompanyUpdater.ps1`, `Test-CompanyUpdaterRename.ps1`, `Test-ProfileRepair.ps1`, and `Test-ReopenCompany.ps1`. Release-only Python checks are `test_broker_startup.py`, `test_update_worker.py`, `check_history_upgrade.py`, `check_image_runtime.py`, `check_native_compaction.py`, and `check_native_cadence.py`. These cover startup/migration, private restart handoff, actual native history continuity, fixture image operations, native compaction/context ownership, and actual 95/190 cadence. `check_*.py` scripts require explicit prepared package/output arguments and are not collected by `test_*.py` discovery. `test_update_spawn.cjs` checks the actual detached bundled CLI with a fixed
synthetic sibling worker, including immediate parent exit after acknowledgement.
`check_cli_pipe.py` checks native-owner exit with a retained pipe writer, Unicode,
line framing, final output draining and actual exit-code propagation.

**`broker/`** - `codex-model-catalog-0.177.4.json` and `codex-default-prompt-0.177.4.txt` are pinned by the builder. See `THIRD-PARTY-NOTICES.md` and `CODEX-APACHE-LICENSE.txt`. The other files are `.gitignore`, `CompanyBroker.cs`, `PROTOCOL.md`, `PROVIDER-EVIDENCE.md`, `build_broker.py`, `test_broker.py`, and `test_providers.py`. The manager owns the DPAPI key library, separate model assignments, atomic allocations, fair waiting/cancellation, the single recovery deadline, scoped cooldown/health records, ownership-pinned remote context and HTTP/SSE transport. The service binds loopback, authenticates session requests, rejects browser origins and unrelated redirects. Provider evidence documents what is established and what remains unverified. Tests use actual compiled code with isolated local fixtures.

**`ui/`** - `patch_astra.py` checks the pinned renderer and enables the sixth slider setting only for Astra when Persistent is supported. See also `README.md`, `patch_app.py`, `main-bridge.js`, `update-main.js`, `keys-preload.js`, `keys.css`, `test_patch.py`, `test_bridge.cjs`, `test_updates.cjs`, and `test_dom.cjs`. The patcher authenticates pristine native entries, appends maintained native/preload extensions, embeds CSS, removes only obsolete bytecode for changed entries, recomputes ASAR integrity and updates its executable resource. The bridge restricts trusted-frame IPC; the preload owns the model-menu panel, key actions, waiting/retry controls, font inheritance and update notice. Tests separate archive integrity, IPC, simulated controller and DOM behavior from actual-app verification.

**`docs/`** - Five `screenshots/1.1.8-*.png` files show the composer, model list, Persistent slider, empty manager and empty editor. `README.md` links the current seven-picture guide and notes that guide files stay out of releases. `build-guide.cjs` generates the guide. `Cube-GPT-Guide.html` and `Cube-GPT-Guide-1.html` through `-7.html` are eight HTML files; `Cube-GPT-Guide-1.png` through `-7.png` are seven rendered images. `screenshots/chat-compose-demo.png`, `screenshots/cube-gpt-1.1.6-access.png`, and `screenshots/cube-gpt-1.1.6-key.png` are three older captures. Release-only `1.1.7-image-verification.md` distinguishes native fixture success from live permission. Release-only `tutorial-1.1.7/README.md` records capture provenance; its fifteen `raw/` captures are `01-model-menu.png` through `15-update-ready.png`. Keep original real UI pixels and label synthetic provider demonstrations. Release descriptions include a short API-key setup tutorial and link to the guide; guide files remain in Git, outside release assets.

**`graphify-out/`:** `graph.json`, `graph.html`, and `GRAPH_REPORT.md` are generated navigation artifacts. No wiki was present. The graph is refreshed with `graphify update .` after source changes; use graph relationships to locate code, then current source to verify behavior. Strict read-only mapping must use in-memory traversal because the CLI query can create a cache stamp.

## Commands and prerequisites

These are effectful commands for the relevant task, **not commands to run automatically on startup**. Read each script's parameters first. Use new isolated output directories; never a personal profile. Windows PowerShell 5.1, the .NET Framework compiler, Python, and Node are component dependencies. DOM/guide checks need Playwright and a browser; native checks need the actual bundled runtime.

```powershell
# 1.1.9 components, absent from published 1.1.6 main.
python broker/build_broker.py --output '<overlay>\company-broker.exe'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File publisher/compaction/build.ps1 -OutputPath '<overlay>\company-cli.exe'
python ui/patch_app.py --source '<pristine>\app\resources\app.asar' --source-exe '<pristine>\app\ChatGPT.exe' --output '<overlay>\app\resources\app.asar' --output-exe '<overlay>\app\ChatGPT.exe' --source-webview '<pristine>/app/resources/webview.asar' --output-webview '<overlay>/app/resources/webview.asar' --report '<evidence>\ui-patch-audit.json'
python tools/build_full_release.py --baseline '<public-1.1.6.zip>' --overlay '<reviewed-overlay>' --output '<new-build>' --version 1.1.9
python launcher/build_exe.py --zip '<new-build>\ChatGPT-Company-1.1.9-win-x64.zip' --output '<new-output>\Cube-GPT-1.1.9-win-x64.exe'

# Synthetic checks; inspect requirements and current parameters.
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File tests/Test-CompanyUpdater.ps1 -Updater .\client\Company-Update.ps1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File publisher/Test-Publisher.ps1
python -m unittest discover -s launcher/tests -p 'test_*.py' -v
python -m unittest discover -s tools -p 'test_*.py' -v
python -m unittest discover -s broker -p 'test_broker.py' -v
python -m unittest discover -s ui -p 'test_*.py' -v
python broker/test_providers.py -v
python tests/test_direct_startup.py -v
node ui/test_bridge.cjs
node ui/test_updates.cjs
node ui/test_dom.cjs
python publisher/Test-ReleaseChunks.py
python -m unittest discover -s publisher/github-workflow -p 'test_*.py' -v
```

Published main has invocation caveats: `Test-CompanyUpdater.ps1` needs the explicit `-Updater` above. `Test-ProfileRepair.ps1` expects client files beside its script in that older tree; a bare invocation is not self-contained. `launcher/Test-CredentialStore.ps1` needs its compiled DLL through `-LibraryPath`. `publisher/compaction/test_real_engine.py` needs `COMPANY_REAL_SMOKE_ROOT` pointing to an external prepared package. Test/build scripts can create local binaries and results; mapping subagents must not run them.

The full 1.1.9 builder requires an exact reviewed overlay: startup/profile/update/worker scripts, company configuration, broker, bundled CLI and its settings, target update settings, README, patched app and webview archives, app executable and five pinned 0.177.4 runtime executables. It removes the obsolete bundled tutorial image and regenerates the complete manifest. The repair supports the exact unmodified extracted 1.1.6 package; EXE caches and other modified/source versions require the full package. Read the audit and actual inventory, not just the builder exit status.

## Release evidence and limits

Use [HANDOFF.md](HANDOFF.md) for current blockers. Offline tests, actual native/runtime checks, actual packaged-app UI/restart checks, live-provider checks and public download hashes answer different questions. Keep source pins, exact binary hashes, commands and terminal exit results. Do not upgrade a historical result to final-source coverage.

The canonical repository is `CubeixRop/Cubes-ChatGPT`; installed signed compatibility trust remains `CubeixRop/chatgpt-company-releases`. Preserve the public key and deliver matching signed ZIP metadata to required feeds. Publisher prepare-only signs locally; uploads/default assembly operate on drafts; publication is an explicit action after required gates. Do not initialize a new signing identity as a routine build step.

Before release, verify complete matching app/UI/broker/CLI artifacts, supported clean/repair/update paths, real restart and history/settings continuity, 95/190 cadence, credential privacy and exact inventories, applicable live provider checks and their limitations, signatures and hashes. After release, verify public links and downloaded bytes. Preserve published 1.1.5 and 1.1.6 assets.

## Final transport review checkpoint

Current transport changes preserve explicit native catalogs through a dedicated fixed loopback route and a private DPAPI startup snapshot. Native stream inactivity remains controlled by the bundled runtime. Generated documentation and graph files are grouped by purpose rather than treated as runtime proof.

1.1.9 adds tests/test_parallel_agent_config.py (preserving native agent defaults/migration) and tests/check_native_agents.py (actual native ten-child scheduling with a local synthetic provider; explicit model/Ultra metadata and catalog wire mapping).

1.1.9 direct startup uses a canonical process profile argument, explicit UTF-8 bootstrap bytes and a cache-only authenticated newer-version handoff before broker creation. Existing recognized default-profile shortcuts migrate only after both package inventories and public-key identity are verified; unrelated and custom-profile shortcuts remain unchanged. `tests/test_direct_startup.py` exercises actual PS5.1 output under code page 437 and real Windows shortcut migration using isolated synthetic files. These helper checks do not replace actual packaged-app relaunch checks.

The two screenshots/1.1.9-*.png files are actual packaged candidate4 UI captures from an isolated empty synthetic profile: empty manager and unchecked provider-consent editor. No key was entered. The app ASAR/UI bytes are unchanged in the later startup-script-only rebuild; source and screenshot provenance are recorded in the release handoff.

## Standalone clients
portable/README.md covers the Rust session, context and tool modules, Android UniFFI build and Windows desktop. .github/workflows/portable.yml builds the standalone clients without release credentials. This target does not consume broker credentials or signed update metadata.

The 1.2.2 portable clients share `portable/src/instructions.txt` and a stable dispatcher in `portable/src/tools.rs`. `portable/src/mcp.rs` reads a private `mcp.json` beside the database, selects configured operations using only the current message, and manages bounded Streamable HTTP discovery and session reuse. On Android, `Chat.kt` handles navigation, `ChatModel.kt` owns session state and document imports, `Workspaces.kt` handles provider settings and projects, and `Gallery.kt` displays images. `tests/android_mobile.py` checks real navigation, import, history and reinstall on an emulator. `portable/src/tests.rs` exercises provider and MCP isolation, selective loading, dispatch, disabled follow-ups and budgets with loopback fixtures.

Portable distribution: `portable/src/bin/desktop.rs` and Android `Workspaces.kt` accept either provider key. `discover_models` in `portable/src/lib.rs` queries only configured providers. Both pickers use returned IDs and preserve the saved model for each conversation. `.github/workflows/portable.yml` builds both the installable Android debug APK and the unsigned non-debug candidate. `portable/sign-android.ps1` performs local signing and signature checks using the publisher's Android release keystore. Only the verified, release-signed APK is intended for distribution.
