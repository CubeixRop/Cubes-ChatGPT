# Repository map

Read [../AGENTS.md](../AGENTS.md) and [HANDOFF.md](HANDOFF.md) first. This map was produced through read-only mapping of the entire tracked default-branch and working release trees on 2026-12-12. Check the current branch and inventory before using a path.

## Scope and branch differences

The inspected default-branch commit `c8e3752` has **67 tracked files**. The working `release/1.1.7-multikey` commit `7620547` has **117 tracked files**, including all 67 default-branch paths and 50 additional paths. The content of shared paths can differ. Guidance files added after this inventory are listed separately below.

| Area | Default branch | Working release | Purpose |
| --- | ---: | ---: | --- |
| Root | 2 | 2 | README and ignore rules |
| `.github/` | 2 | 2 | Manual draft assembly workflows |
| `broker/` | 0 | 6 | 1.1.7 credential/request manager |
| `client/` | 13 | 14 | Startup, profile repair, signed updates |
| `docs/` | 12 | 32 | Guides and capture provenance |
| `graphify-out/` | 3 | 3 | Generated navigation graph |
| `launcher/` | 9 | 10 | Native Windows EXE bootstrapper |
| `publisher/` | 17 | 18 | Signing, draft uploads, bundled CLI |
| `tests/` | 4 | 10 | Startup/update/native integration checks |
| `tools/` | 5 | 10 | Exact ZIP/EXE/full/repair builders |
| `ui/` | 0 | 10 | Maintained native model-menu integration |
| **Total** | **67** | **117** | Before guidance additions |

No vendor app/runtime, release EXE, private profile, signing private key, or complete package manifest is tracked. They are authenticated external build inputs or generated outputs. There is no root package/project dependency manifest, solution or project file. Read each component's prerequisites.

## Runtime and trust flow

```mermaid
flowchart TD
    EXE[Native launcher] --> STORE[BundleStore: embedded ZIP and exact inventory]
    STORE --> START[Start-Company.ps1]
    START --> UPDATE[Signed update selection]
    UPDATE --> APP[Native app with isolated company profile]
    APP --> CLI[Bundled company-cli.exe]
    CLI --> NATIVE[Bundled native app-server]
    NATIVE --> BROKER[1.1.7 authenticated loopback broker]
    BROKER --> PROVIDER[Configured provider HTTPS endpoint]
    APP --> MENU[1.1.7 model-menu key panel]
    MENU --> IPC[Restricted native IPC]
    IPC --> BROKER
```

Published 1.1.6 uses its single-credential startup flow; the broker/menu branches above belong to the working 1.1.7 implementation. The maintained UI patch changes vendor ASAR and its executable integrity resource. Both changed files must be covered by the final package manifest and signed update. Original vendor Authenticode no longer covers the modified executable.

The 1.1.7 update controller uses the fixed worker through an early mode of the bundled CLI. It stages a verified package, shows warning/progress, and acknowledges restart only through a private nonce at Electron's final quit. The helper binds the old process path/start time and restarts the verified target with the same profile. Closure alone does not prove replacement launch.

## Complete tracked path inventory

**Root:** `.gitignore` excludes component outputs/caches; `README.md` is the branch-specific user guide. New guidance consists of `AGENTS.md`, `docs/HANDOFF.md`, and this file. Root untracked `build/` and graph caches are not a release input merely because they exist.

**`.github/workflows/`:** `assemble-company-release.yml` reconstructs verified uploaded ZIP parts in an existing draft. `assemble-patched-release.yml` performs exact raw ZIP/EXE assembly. Both are manual `workflow_dispatch`; neither publishes. Inspect the active workflow before copying a publisher template: the older main-branch patched template omits behavior present in the active workflow. No push/PR test CI was found in the inspected default tree.

**`client/`:**

| Files | Role |
| --- | --- |
| `START-CHATGPT.cmd`, `Start-Company.ps1` | Portable app entry and startup coordinator |
| `CHECK-FOR-UPDATES.cmd` | Explicit update check |
| `CHANGE-API-KEY.cmd` | Legacy credential-change entry; 1.1.7 directs routine changes to the in-app manager |
| `START-REPAIRED-CHATGPT.cmd`, `Repair-InstalledChatGPT.ps1` | Installed-app compatibility repair entry |
| `Company-ProfileRepair.ps1` | TOML preservation, access settings and narrowly matched provider correction |
| `Company-Update.ps1` | Signature, version, download, cache and exact inventory checks |
| `Company-UpdateWorker.ps1` | Release-only native background update/restart helper |
| `company-config.toml` | New-profile defaults; inspect branch-specific provider/access settings |
| `compaction-settings.json` | Per-chat cadence configuration |
| `update-settings.json` | Update trust/version template; overlay must set actual target version |
| `release-public-key.xml` | Public verification key; preserve signing identity |
| `README.txt` | Packaged user guide |

`Start-Company.ps1` chooses a verified bundle, prepares isolated profile/runtime state, starts the broker for supported managed 1.1.7 profiles, configures the bundled CLI, launches the app, and transfers broker lifetime ownership. Custom/inline authorization profiles require their documented compatibility path.

**`launcher/`:** `CubeGpt.cs` is the WinForms entry, local EXE installation, shortcut and access-settings UI. `BundleStore.cs` verifies the `CUBEGPT1` embedded payload footer, pinned manifest, safe paths, exact inventory, extraction/staging, and installed baseline. `CredentialStore.cs` implements legacy CurrentUser-DPAPI compatibility. `app.manifest` supplies as-invoker, long-path and DPI settings. `build_exe.py` compiles/appends the reviewed full ZIP and emits `exe-build.json`. `Test-CredentialStore.ps1` needs a compiled test library. `tests/test_bundle_store.py`, `tests/test_native_auth.py`, and `tests/test_native_settings.py` exercise synthetic native boundaries. Release-only `tests/test_build_exe.py` checks builder version validation.

**`publisher/`:** `Publisher.Common.ps1` holds shared repository/version/package/signing/draft/upload checks. `Initialize-ReleaseSigning.ps1` creates a missing DPAPI signing key and exports its public key; it is not an orientation command. `Publish-CompanyRelease.ps1` prepares signed metadata and optionally creates/uploads/publishes releases. `README.md` documents trust and publication. Release-only `Sign-RepairMetadata.ps1` signs a constrained repair payload. `Test-Publisher.ps1` uses offline temporary keys. `Upload-CompanyReleaseChunks.py` and `Test-ReleaseChunks.py` implement/test verified resumable draft uploads.

**`publisher/compaction/`:** `CompanyCli.cs` transparently bridges the native engine, broker overrides and persistent compaction; current release work adds its fixed native update-worker bridge. `FakeCodex.cs` is an executable test fixture. `build.ps1` compiles the GUI-subsystem bridge and copies `compaction-settings.json`. `README.md` defines turn counts and repair boundaries. `test_proxy.py` exercises compiled protocol/state behavior; `test_real_engine.py` checks actual bundled schema/startup with an external prepared package.

**`publisher/github-workflow/`:** `assemble-company-release.yml`, `assemble-patched-release.yml`, and `test_assemble_workflow.py` are templates and workflow/assembly checks. Active and template copies require deliberate review; historical main copies differ. Workflow tests need PyYAML.

**`tools/`:** `raw_zip_release.py`, `RAW-ZIP-RELEASE.md`, and `test_raw_zip_release.py` cover the older pinned 1.1.0 root-only raw-record recipe. It is not the vendor-changing 1.1.7 build path. `assemble_exe.py` and `test_assemble_exe.py` reconstruct exact reviewed EXE bytes from the stub, ZIP and footer metadata. Release-only `build_full_release.py` / `test_build_full_release.py` build reviewed root/vendor changes over the authenticated 1.1.6 ZIP. Release-only `build_repair.py`, `Apply-CubeGPT-Repair.ps1`, and `test_repair.py` create/apply a signed complete-file repair with source/final inventories and rollback. Repair tests need `cryptography`.

**`tests/`:** Shared PowerShell checks are `Test-CompanyUpdater.ps1`, `Test-CompanyUpdaterRename.ps1`, `Test-ProfileRepair.ps1`, and `Test-ReopenCompany.ps1`. Release-only Python checks are `test_broker_startup.py`, `test_update_worker.py`, `check_history_upgrade.py`, `check_image_runtime.py`, `check_native_compaction.py`, and `check_native_cadence.py`. These cover startup/migration, private restart handoff, actual native history continuity, fixture image operations, native compaction/context ownership, and actual 95/190 cadence. `check_*.py` scripts require explicit prepared package/output arguments and are not collected by `test_*.py` discovery. `test_update_spawn.cjs` checks the actual detached bundled CLI with a fixed
synthetic sibling worker, including immediate parent exit after acknowledgement.
`check_cli_pipe.py` checks native-owner exit with a retained pipe writer, Unicode,
line framing, final output draining and actual exit-code propagation.

**`broker/` (release only):** `.gitignore`, `CompanyBroker.cs`, `PROTOCOL.md`, `PROVIDER-EVIDENCE.md`, `build_broker.py`, and `test_broker.py`. The manager owns the DPAPI key library, separate model assignments, atomic allocations, fair waiting/cancellation, the single recovery deadline, scoped cooldown/health records, ownership-pinned remote context and HTTP/SSE transport. The service binds loopback, authenticates session requests, rejects browser origins and unrelated redirects. Provider evidence documents what is established and what remains unverified. Tests use actual compiled code with isolated local fixtures.

**`ui/` (release only):** `README.md`, `patch_app.py`, `main-bridge.js`, `update-main.js`, `keys-preload.js`, `keys.css`, `test_patch.py`, `test_bridge.cjs`, `test_updates.cjs`, and `test_dom.cjs`. The patcher authenticates pristine native entries, appends maintained native/preload extensions, embeds CSS, removes only obsolete bytecode for changed entries, recomputes ASAR integrity and updates its executable resource. The bridge restricts trusted-frame IPC; the preload owns the model-menu panel, key actions, waiting/retry controls, font inheritance and update notice. Tests separate archive integrity, IPC, simulated controller and DOM behavior from actual-app verification.

**`docs/` (39 tracked release files):** `README.md` records the older guide provenance. `build-guide.cjs` generates the guide. `Cube-GPT-Guide.html` and `Cube-GPT-Guide-1.html` through `-7.html` are eight HTML files; `Cube-GPT-Guide-1.png` through `-7.png` are seven rendered images. Pages/images 4â€“6 are release additions. `screenshots/chat-compose-demo.png`, `screenshots/cube-gpt-1.1.6-access.png`, and `screenshots/cube-gpt-1.1.6-key.png` are three original older captures. Release-only `1.1.7-image-verification.md` distinguishes native fixture success from live permission. Release-only `tutorial-1.1.7/README.md` records capture provenance, and its twelve `raw/` captures are `01-model-menu.png`, `02-manager.png`, `03-add-key.png`, `04-controls-order.png`, `05-primary-off.png`, `06-replace-key.png`, `07-delete-scope.png`, `08-fallback-status.png`, `09-wait-cancel.png`, `10-permissions.png`, `11-updated-restart.png`, and `12-add-key-eye.png`. Keep original real UI pixels and label synthetic provider demonstrations. Guides remain in Git, outside release assets.

**`graphify-out/`:** `graph.json`, `graph.html`, and `GRAPH_REPORT.md` are generated navigation artifacts. No wiki was present. The inspected default graph was built at `0c02dc1c`; the release graph at `7b3b50b7`, behind inspected source. Use graph relationships to locate code, then current source to verify behavior. Strict read-only mapping must use in-memory traversal because the CLI query can create a cache stamp.

## Commands and prerequisites

These are effectful commands for the relevant task, **not commands to run automatically on startup**. Read each script's parameters first. Use new isolated output directories; never a personal profile. Windows PowerShell 5.1, the .NET Framework compiler, Python, and Node are component dependencies. DOM/guide checks need Playwright and a browser; native checks need the actual bundled runtime.

```powershell
# Working 1.1.7 components, absent from published 1.1.6 main.
python broker/build_broker.py --output '<overlay>\company-broker.exe'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File publisher/compaction/build.ps1 -OutputPath '<overlay>\company-cli.exe'
python ui/patch_app.py --source '<pristine>\app\resources\app.asar' --source-exe '<pristine>\app\ChatGPT.exe' --output '<overlay>\app\resources\app.asar' --output-exe '<overlay>\app\ChatGPT.exe' --report '<evidence>\ui-patch-audit.json'
python tools/build_full_release.py --baseline '<public-1.1.6.zip>' --overlay '<reviewed-overlay>' --output '<new-build>' --version 1.1.7
python launcher/build_exe.py --zip '<new-build>\ChatGPT-Company-1.1.7-win-x64.zip' --output '<new-output>\Cube-GPT-1.1.7-win-x64.exe'

# Synthetic checks; inspect requirements and current parameters.
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File tests/Test-CompanyUpdater.ps1 -Updater .\client\Company-Update.ps1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File publisher/Test-Publisher.ps1
python -m unittest discover -s launcher/tests -p 'test_*.py' -v
python -m unittest discover -s tools -p 'test_*.py' -v
python -m unittest discover -s broker -p 'test_broker.py' -v
python -m unittest discover -s ui -p 'test_*.py' -v
node ui/test_bridge.cjs
node ui/test_updates.cjs
node ui/test_dom.cjs
python publisher/Test-ReleaseChunks.py
python -m unittest discover -s publisher/github-workflow -p 'test_*.py' -v
```

Published main has invocation caveats: `Test-CompanyUpdater.ps1` needs the explicit `-Updater` above. `Test-ProfileRepair.ps1` expects client files beside its script in that older tree; a bare invocation is not self-contained. `launcher/Test-CredentialStore.ps1` needs its compiled DLL through `-LibraryPath`. `publisher/compaction/test_real_engine.py` needs `COMPANY_REAL_SMOKE_ROOT` pointing to an external prepared package. Test/build scripts can create local binaries and results; mapping subagents must not run them.

The full 1.1.7 builder requires an exact reviewed overlay: startup/profile/update/worker scripts, company configuration, broker, bundled CLI and its settings, target update settings, README, patched ASAR and app executable. It removes the obsolete bundled tutorial image and regenerates the complete manifest. The repair supports the exact unmodified extracted 1.1.6 package; EXE caches and other modified/source versions require the full package. Read the audit and actual inventory, not just the builder exit status.

## Release evidence and limits

Use [HANDOFF.md](HANDOFF.md) for current blockers. Offline tests, actual native/runtime checks, actual packaged-app UI/restart checks, live-provider checks and public download hashes answer different questions. Keep source pins, exact binary hashes, commands and terminal exit results. Do not upgrade a historical result to final-source coverage.

The canonical repository is `CubeixRop/Cubes-ChatGPT`; installed signed compatibility trust remains `CubeixRop/chatgpt-company-releases`. Preserve the public key and deliver matching signed ZIP metadata to required feeds. Publisher prepare-only signs locally; uploads/default assembly operate on drafts; publication is an explicit action after required gates. Do not initialize a new signing identity as a routine build step.

Before release, verify complete matching app/UI/broker/CLI artifacts, supported clean/repair/update paths, real restart and history/settings continuity, 95/190 cadence, credential privacy and exact inventories, remaining live provider/image gates, signatures and hashes. After release, verify public links and downloaded bytes. Preserve published 1.1.5 and 1.1.6 assets.

## Final transport review checkpoint

The df6a965 source inventory has 127 tracked files: root3, .github2, broker6, client14, docs39, graphify-out3, launcher10, publisher18, tests12, tools10 and ui10. The earlier table records historical mapping counts. Current transport changes preserve explicit native catalogs through a dedicated fixed loopback route and a private DPAPI startup snapshot. Native stream inactivity remains controlled by the bundled runtime. All 111 paths changed from released1.1.6 to df6a965 were accounted for by the final read-only mapping; generated documentation/graphs were grouped by purpose rather than treated as runtime proof.
