# Graph Report - Cubes-ChatGPT  (2026-12-29)

## Corpus Check
- 121 files · ~256,808 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 48 file(s) not represented in the graph (top: .xml 36, (none) 4, .cmd 4)

## Summary
- 2201 nodes · 5240 edges · 108 communities (62 shown, 46 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 378 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `21d7a932`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- CompanyCli
- Connection
- raw_zip_release.py
- .admin
- BundleStore
- env
- env
- ChatModel
- Cube
- steps
- steps
- assemble_exe.py
- WorkflowTests
- AssemblyTests
- ChunkTests
- test_bundle_store.py
- BundleStoreTests
- Session
- Test-CompanyUpdater.ps1
- test_update_spawn.cjs
- Workspaces.kt
- Small uploads for root-only company updates
- Publisher.Common.ps1
- json
- NativeSettingsTests
- Repository map
- UpdateWorkerTests
- THIRD-PARTY-NOTICES.md
- RawZipTests
- Program
- test_dom.cjs
- test_bridge.cjs
- RepairTests
- Cube-GPT agent instructions
- .keys
- BrokerStartupTests
- LauncherBuildTests
- jobs
- patch_app.py
- Cube-GPT 1.1.8 handoff
- mcp.rs
- keys-preload.js
- PROVIDER-EVIDENCE.md
- .raw
- Upload-CompanyReleaseChunks.py
- Handler
- build-guide.cjs
- update-main.js
- .test_fallback_returned_container_reuse_is_pinned_after_restart
- Chat
- NativeSession
- desktop.rs
- Cube-GPT 1.1.9 release continuation
- tutorial-1.1.7/README.md
- test_updates.cjs
- AgentConfigTests
- .test_parallel_compaction_stays_on_ordered_primary
- BrokerTests
- Cube GPT on Android and Windows PC
- ProviderTests
- steps
- UpdateUi.kt
- portable.yml
- Cube-GPT
- Cube GPT for Android and Windows PC
- HANDOFF.md
- .test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed
- hashlib
- tests.rs
- with
- android_mobile.py
- app
- 1.1.7 image verification
- with
- Session
- lib.rs
- context.rs
- Cube GPT 1.2.2 for Android and Windows
- Pool
- Cube GPT 1.2.0 for Windows and Android
- CredentialStore
- Cube GPT standalone clients
- cube
- Windows 1.1.9
- android-emulator
- AndroidUpdates.kt
- MobileUi
- DraftTests
- android-update
- NativeLauncherTests
- images.rs
- tools.rs
- Gallery.kt
- .turn
- Menu
- Fixture

## God Nodes (most connected - your core abstractions)
1. `BrokerTests` - 120 edges
2. `Program` - 100 edges
3. `CompanyCli` - 56 edges
4. `ChatModel` - 36 edges
5. `BrokerError` - 31 edges
6. `Chat` - 31 edges
7. `BundleStore` - 29 edges
8. `MobileUi` - 28 edges
9. `AssemblyTests` - 28 edges
10. `ChunkTests` - 26 edges

## Surprising Connections (you probably didn't know these)
- `Build and publish` --references--> `sha256()`  [INFERRED]
  publisher/README.md → tests/check_native_compaction.py
- `Repository rename and older installations` --references--> `sha256()`  [INFERRED]
  publisher/README.md → tests/check_native_compaction.py
- `Administration contract` --references--> `discover()`  [INFERRED]
  broker/PROTOCOL.md → ui/keys-preload.js
- `Credential storage` --references--> `discover()`  [INFERRED]
  broker/PROTOCOL.md → ui/keys-preload.js
- `Verified package` --references--> `publish()`  [INFERRED]
  docs/HANDOFF.md → ui/update-main.js

## Import Cycles
- None detected.

## Communities (108 total, 46 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.06
Nodes (9): CubeGpt, ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo (+1 more)

### Community 2 - "raw_zip_release.py"
Cohesion: 0.11
Nodes (26): build(), check_overlay_bytes(), inventory(), main(), overlay_files(), main(), prepare(), assemble() (+18 more)

### Community 4 - "BundleStore"
Cohesion: 0.06
Nodes (16): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+8 more)

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "ChatModel"
Cohesion: 0.06
Nodes (15): ChatModel, Sink, Page, CONNECT, CUSTOMIZE, EXPLORE, FILES, HOME (+7 more)

### Community 9 - "Cube"
Cohesion: 0.13
Nodes (10): ChatError, Disconnected, ImageUnavailable, NoCatalog, Unavailable, ChatTurn, Cube, runtime() (+2 more)

### Community 10 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 11 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 12 - "assemble_exe.py"
Cohesion: 0.20
Nodes (21): anonymous_download_target(), api_headers(), api_json(), assemble(), AssemblyError, check_file(), cloud(), download_asset() (+13 more)

### Community 17 - "BundleStoreTests"
Cohesion: 0.27
Nodes (4): BundleStoreTests, digest(), manifest_bytes(), payload()

### Community 19 - "Test-CompanyUpdater.ps1"
Cohesion: 0.05
Nodes (71): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Repair-CompanyXingchiProvider(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-CompanyBundle() (+63 more)

### Community 20 - "test_update_spawn.cjs"
Cohesion: 0.20
Nodes (6): assert, fs, os, path, { spawn, spawnSync }, bootstrapDirectLaunch()

### Community 21 - "Workspaces.kt"
Cohesion: 0.08
Nodes (3): EffortBar, refreshEffortButton(), OnSeekBarChangeListener

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 25 - "json"
Cohesion: 0.08
Nodes (16): read(), read_startup(), counters(), main(), sha(), admin(), read(), rpc() (+8 more)

### Community 27 - "Repository map"
Cohesion: 0.18
Nodes (11): Android 1.2.3 and PC tutorial, Android 1.2.3 effort control, Commands and prerequisites, Complete tracked path inventory, Final transport review checkpoint, Release evidence and limits, Repository map, Runtime and trust flow (+3 more)

### Community 30 - "RawZipTests"
Cohesion: 0.15
Nodes (7): read_json(), SafeGitHubRedirect, verify_signed_manifest(), write_json(), package_manifest(), RawZipTests, sign_payload()

### Community 31 - "Program"
Cohesion: 0.06
Nodes (16): Assignment, BrokerError, CapacityRule, CatalogProbe, KeyRecord, Library, ObjectOwnerRecord, Pending (+8 more)

### Community 32 - "test_dom.cjs"
Cohesion: 0.14
Nodes (12): assert, broker(), { chromium }, clone(), fs, http, operations, path (+4 more)

### Community 33 - "test_bridge.cjs"
Cohesion: 0.20
Nodes (6): assert, { EventEmitter }, fs, path, source, vm

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 35 - "Cube-GPT agent instructions"
Cohesion: 0.29
Nodes (7): Cube-GPT agent instructions, Preserve a useful handoff, Product and release invariants, Start each run with current evidence, Subagents and repository mapping, Verification and publication, Windows UI work

### Community 40 - "jobs"
Cohesion: 0.18
Nodes (12): defaults, runs-on, runs-on, defaults, runs-on, run, jobs, android (+4 more)

### Community 41 - "patch_app.py"
Cohesion: 0.21
Nodes (13): stream(), Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash() (+5 more)

### Community 42 - "Cube-GPT 1.1.8 handoff"
Cohesion: 0.18
Nodes (11): 1.1.9 audit continuation (December 17, 2026), 1.2.0 bug-fix build, Android signing identity - portable-shared-core after 6335b4f, Changes, Cube-GPT 1.1.8 handoff, On-demand tools for 1.2.0 (portable-shared-core, c4f86df), Portable 1.2.0 release preparation (portable-shared-core, after 554cf8b), Portable preview on portable-shared-core (+3 more)

### Community 43 - "mcp.rs"
Cohesion: 0.14
Nodes (7): CACHE_TTL, MAX_REPLY, PROTOCOL, read_reply(), Registry, Server, SessionState

### Community 44 - "keys-preload.js"
Cohesion: 0.18
Nodes (25): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Parallel generation allocation (1.1.9), Provider transport and recovery, api(), attachMenu() (+17 more)

### Community 47 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.14
Nodes (12): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), NoRedirect, PreparedArchive (+4 more)

### Community 49 - "build-guide.cjs"
Cohesion: 0.22
Nodes (3): fs, pages, path

### Community 50 - "update-main.js"
Cohesion: 0.39
Nodes (6): Verified package, cancelWorker(), check(), publish(), recoverCancelledQuit(), schedule()

### Community 53 - "NativeSession"
Cohesion: 0.05
Nodes (21): Fixture, Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key (+13 more)

### Community 54 - "desktop.rs"
Cohesion: 0.10
Nodes (14): Chat, credentials_stay_in_the_form_until_connected(), Event, Connection, Finished, Image, Models, Text (+6 more)

### Community 55 - "Cube-GPT 1.1.9 release continuation"
Cohesion: 0.33
Nodes (6): Cube-GPT 1.1.9 release continuation, Final candidate8 artifacts, Implementation, Publication and exact limits, Regression campaign, Verification scope

### Community 57 - "test_updates.cjs"
Cohesion: 0.20
Nodes (7): assert, { EventEmitter }, fs, NONCE, path, source, vm

### Community 61 - "Cube GPT on Android and Windows PC"
Cohesion: 0.25
Nodes (8): Android, Another PC chat, Codex projects, Cube GPT on Android and Windows PC, Model effort, Troubleshooting, Verify your download, Windows PC

### Community 63 - "steps"
Cohesion: 0.40
Nodes (10): steps, steps, steps, steps, steps, if, name, run (+2 more)

### Community 65 - "portable.yml"
Cohesion: 0.25
Nodes (7): name, on, push, workflow_dispatch, permissions, contents, paths

### Community 66 - "Cube-GPT"
Cohesion: 0.18
Nodes (11): 1.1.9 provider setup, Cube-GPT, Cube GPT for Android and Windows PC, First launch, History, ownership and transport, Images, access and compaction, Managed Windows app 1.1.9, Picture tutorial (+3 more)

### Community 67 - "Cube GPT for Android and Windows PC"
Cohesion: 0.29
Nodes (7): Android, Cube GPT for Android and Windows PC, Generate images, Model effort, Updates and tools, Verify downloads, Windows PC

### Community 69 - "HANDOFF.md"
Cohesion: 0.26
Nodes (5): Standalone Android 1.2.3 and Windows setup, Standalone v1.2.0 published - December 28, 2026, Standalone v1.2.2 - Android and Windows, Tutorial update - December 28, 2026, Automatic compaction

### Community 71 - "hashlib"
Cohesion: 0.11
Nodes (8): main(), main(), sha(), validate_version(), Response, sha(), fixture(), PatchTests

### Community 72 - "tests.rs"
Cohesion: 0.14
Nodes (19): catalog_picker_only_offers_returned_ids(), constrained_history(), either_provider_alone_uses_only_its_catalog(), endpoint(), failed_stream_preserves_buffered_text(), images_use_selected_catalog_and_no_chat_text(), lazy_builtin_menu_and_budget(), lazy_mcp_discovery_reuse_and_dispatch() (+11 more)

### Community 73 - "with"
Cohesion: 0.06
Nodes (39): needs, runs-on, steps, timeout-minutes, GH_TOKEN, if, permissions, runs-on (+31 more)

### Community 74 - "android_mobile.py"
Cohesion: 0.17
Nodes (29): check_connect(), check_effort(), click(), effort_sheet(), find(), fixture_history(), hide_ime(), launch() (+21 more)

### Community 76 - "1.1.7 image verification"
Cohesion: 0.50
Nodes (3): 1.1.7 image verification, Live provider blocker, Verified native runtime path

### Community 78 - "with"
Cohesion: 0.12
Nodes (16): with, api-level, arch, disable-animations, distribution, gradle-version, if-no-files-found, java-version (+8 more)

### Community 80 - "lib.rs"
Cohesion: 0.12
Nodes (4): Catalog, EFFORTS, NEXT, URLS

### Community 81 - "context.rs"
Cohesion: 0.17
Nodes (6): clip(), count(), embed(), files(), prefix(), Session

### Community 82 - "Cube GPT 1.2.2 for Android and Windows"
Cohesion: 0.18
Nodes (11): Android, Choose a different model or source folder on PC, Connect an MCP server, Cube GPT 1.2.2 for Android and Windows, Download, On-demand tools, Sidebar, Troubleshooting (+3 more)

### Community 84 - "Cube GPT 1.2.0 for Windows and Android"
Cohesion: 0.25
Nodes (8): Android, Connect an MCP server, Cube GPT 1.2.0 for Windows and Android, Download, How keys and history work, On-demand tools, Troubleshooting, Windows

### Community 88 - "Cube GPT standalone clients"
Cohesion: 0.25
Nodes (8): Android, Android release APK, Build from source, Cube GPT standalone clients, Images, On-demand tools and MCP, Verification and scope, Windows

### Community 94 - "Windows 1.1.9"
Cohesion: 0.29
Nodes (7): 1. Open the app, 2. Add your first key, 3. Review where the key will go, 4. Choose a model and send a message, Cube-GPT setup guide, Earlier Windows controls, Windows 1.1.9

### Community 97 - "android-emulator"
Cohesion: 0.50
Nodes (4): needs, runs-on, timeout-minutes, android-emulator

### Community 98 - "AndroidUpdates.kt"
Cohesion: 0.09
Nodes (6): AndroidRelease, AndroidUpdates, hex(), RateLimited, signer(), verify()

### Community 100 - "MobileUi"
Cohesion: 0.22
Nodes (15): effortButton(), showEffort(), grid(), images(), showSaved(), MobileUi, answer(), connection() (+7 more)

### Community 105 - "android-update"
Cohesion: 0.50
Nodes (4): needs, runs-on, timeout-minutes, android-update

### Community 107 - "images.rs"
Cohesion: 0.18
Nodes (5): decode_image(), image_json(), OMNI, OMNI_IMAGE_MODEL, Session

### Community 108 - "tools.rs"
Cohesion: 0.20
Nodes (7): BUILTINS, compact(), extract(), js(), page(), public(), Session

### Community 109 - "Gallery.kt"
Cohesion: 0.36
Nodes (5): displayImage(), filters(), library(), searchBar(), tile()

### Community 112 - "Menu"
Cohesion: 0.32
Nodes (3): dispatcher(), Menu, normalize()

## Knowledge Gaps
- **22 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 696 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **46 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Program` connect `Program` to `CompanyCli`, `json`, `Workspaces.kt`?**
  _High betweenness centrality (0.198) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.06217858812529219 - nodes in this community are weakly interconnected._
- **Why does `ChatModel` connect `ChatModel` to `AndroidUpdates.kt`?**
  _High betweenness centrality (0.156) - this node is a cross-community bridge._
- **Should `raw_zip_release.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11250873515024458 - nodes in this community are weakly interconnected._
- **Why does `BrokerTests` connect `BrokerTests` to `.admin`, `.keys`, `.start`, `.test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed`, `.test_discovery_failure_does_not_mark_replacement_credential_invalid`, `.raw`, `.test_fallback_returned_container_reuse_is_pinned_after_restart`, `json`, `.test_parallel_compaction_stays_on_ordered_primary`?**
  _High betweenness centrality (0.151) - this node is a cross-community bridge._
- **Should `.admin` be split into smaller, more focused modules?**
  _Cohesion score 0.0967741935483871 - nodes in this community are weakly interconnected._