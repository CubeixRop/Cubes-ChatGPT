# Graph Report - Cubes-ChatGPT  (2026-12-28)

## Corpus Check
- 117 files · ~248,084 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 45 file(s) not represented in the graph (top: .xml 32, (none) 5, .cmd 4)

## Summary
- 2032 nodes · 4868 edges · 107 communities (60 shown, 47 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 345 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d74b2e2a`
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
- tempfile
- BundleStoreTests
- Session
- Company-Update.ps1
- test_update_spawn.cjs
- LauncherForm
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
- test_updates.cjs
- RepairTests
- Cube-GPT agent instructions
- .keys
- Upload-CompanyReleaseChunks.py
- BrokerStartupTests
- LauncherBuildTests
- FullReleaseTests
- patch_app.py
- Cube-GPT 1.1.8 handoff
- Registry
- keys-preload.js
- PROVIDER-EVIDENCE.md
- .raw
- Upload-CompanyReleaseChunks.py
- Handler
- build-guide.cjs
- update-main.js
- .test_fallback_returned_container_reuse_is_pinned_after_restart
- mcp.rs
- NativeSession
- desktop.rs
- Cube-GPT 1.1.9 release continuation
- docs/README.md
- Fixture
- AgentConfigTests
- .test_parallel_compaction_stays_on_ordered_primary
- BrokerTests
- Start-Company.ps1
- ProviderTests
- Test-CompanyUpdaterRename.ps1
- Test-ProfileRepair.ps1
- Test-CompanyUpdater.ps1
- Cube-GPT
- Apply-CubeGPT-Repair.ps1
- README.md
- .test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed
- tools.rs
- tests.rs
- with
- android_mobile.py
- app
- 1.1.7 image verification
- with
- .turn
- lib.rs
- .turn
- Cube GPT 1.2.2 · Android test build
- Pool
- Cube GPT 1.2.0 portable preview
- Chat
- Provider
- test_patch.py
- Cube GPT portable preview
- cube
- Windows 1.1.9
- Session
- Company release publisher
- response_sse
- Session
- Menu
- DraftTests
- Fixture
- Cube GPT Android: chat and coding workspace
- chart.md
- Response
- Cube-GPT local request manager

## God Nodes (most connected - your core abstractions)
1. `BrokerTests` - 120 edges
2. `Program` - 100 edges
3. `CompanyCli` - 56 edges
4. `BrokerError` - 31 edges
5. `ChatModel` - 31 edges
6. `BundleStore` - 29 edges
7. `Chat` - 29 edges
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

## Communities (107 total, 47 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.06
Nodes (10): CubeGpt, CredentialStore, ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat (+2 more)

### Community 2 - "raw_zip_release.py"
Cohesion: 0.15
Nodes (27): build(), check_overlay_bytes(), inventory(), main(), overlay_files(), main(), prepare(), assemble() (+19 more)

### Community 4 - "BundleStore"
Cohesion: 0.11
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "ChatModel"
Cohesion: 0.07
Nodes (15): ChatModel, Sink, Page, CONNECT, CUSTOMIZE, EXPLORE, FILES, HOME (+7 more)

### Community 9 - "Cube"
Cohesion: 0.16
Nodes (8): ChatError, Disconnected, ImageUnavailable, NoCatalog, Unavailable, ChatTurn, Cube, ThreadEntry

### Community 10 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 11 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 12 - "assemble_exe.py"
Cohesion: 0.20
Nodes (21): anonymous_download_target(), api_headers(), api_json(), assemble(), AssemblyError, check_file(), cloud(), download_asset() (+13 more)

### Community 16 - "tempfile"
Cohesion: 0.07
Nodes (3): NativeLauncherTests, sha(), test_key()

### Community 17 - "BundleStoreTests"
Cohesion: 0.27
Nodes (4): BundleStoreTests, digest(), manifest_bytes(), payload()

### Community 19 - "Company-Update.ps1"
Cohesion: 0.25
Nodes (21): Assert-CompanyBundle(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle(), Get-CompanyLaunchBundle() (+13 more)

### Community 20 - "test_update_spawn.cjs"
Cohesion: 0.20
Nodes (6): assert, fs, os, path, { spawn, spawnSync }, bootstrapDirectLaunch()

### Community 21 - "LauncherForm"
Cohesion: 0.12
Nodes (6): CompanyProcess, LauncherForm, ProfileCredentials, Program, SettingsFailure, StartupException

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 25 - "json"
Cohesion: 0.10
Nodes (20): main(), main(), sha(), validate_version(), read(), read_startup(), counters(), main() (+12 more)

### Community 27 - "Repository map"
Cohesion: 0.25
Nodes (8): Commands and prerequisites, Complete tracked path inventory, Final transport review checkpoint, Portable preview, Release evidence and limits, Repository map, Runtime and trust flow, Tracked files in the 1.1.9 tree

### Community 30 - "RawZipTests"
Cohesion: 0.15
Nodes (5): SafeGitHubRedirect, write_json(), package_manifest(), RawZipTests, sign_payload()

### Community 31 - "Program"
Cohesion: 0.06
Nodes (16): Assignment, BrokerError, CapacityRule, CatalogProbe, KeyRecord, Library, ObjectOwnerRecord, Pending (+8 more)

### Community 32 - "test_dom.cjs"
Cohesion: 0.14
Nodes (12): assert, broker(), { chromium }, clone(), fs, http, operations, path (+4 more)

### Community 33 - "test_updates.cjs"
Cohesion: 0.11
Nodes (13): assert, { EventEmitter }, fs, path, source, vm, assert, { EventEmitter } (+5 more)

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 35 - "Cube-GPT agent instructions"
Cohesion: 0.29
Nodes (7): Cube-GPT agent instructions, Preserve a useful handoff, Product and release invariants, Start each run with current evidence, Subagents and repository mapping, Verification and publication, Windows UI work

### Community 37 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.14
Nodes (4): NoRedirect, read_json(), unique_object(), verify_signature()

### Community 41 - "patch_app.py"
Cohesion: 0.21
Nodes (13): stream(), Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash() (+5 more)

### Community 42 - "Cube-GPT 1.1.8 handoff"
Cohesion: 0.18
Nodes (11): 1.1.9 audit continuation (December 17, 2026), 1.2.0 bug-fix build, Android signing identity - portable-shared-core after 6335b4f, Changes, Cube-GPT 1.1.8 handoff, On-demand tools for 1.2.0 (portable-shared-core, c4f86df), Portable 1.2.0 release preparation (portable-shared-core, after 554cf8b), Portable preview on portable-shared-core (+3 more)

### Community 43 - "Registry"
Cohesion: 0.25
Nodes (4): read_reply(), Registry, Server, SessionState

### Community 44 - "keys-preload.js"
Cohesion: 0.28
Nodes (19): api(), attachMenu(), close(), confirmDelete(), discover(), error(), move(), mutate() (+11 more)

### Community 47 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.22
Nodes (8): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), PreparedArchive, require()

### Community 49 - "build-guide.cjs"
Cohesion: 0.22
Nodes (3): fs, pages, path

### Community 50 - "update-main.js"
Cohesion: 0.22
Nodes (5): cancelWorker(), check(), publish(), recoverCancelledQuit(), schedule()

### Community 52 - "mcp.rs"
Cohesion: 0.15
Nodes (3): CACHE_TTL, MAX_REPLY, PROTOCOL

### Community 53 - "NativeSession"
Cohesion: 0.12
Nodes (10): main(), call(), calls_sse(), do_GET(), do_POST(), reply(), CadenceSession, new_session() (+2 more)

### Community 54 - "desktop.rs"
Cohesion: 0.12
Nodes (11): Chat, credentials_stay_in_the_form_until_connected(), Event, Connection, Finished, Models, Text, main() (+3 more)

### Community 55 - "Cube-GPT 1.1.9 release continuation"
Cohesion: 0.33
Nodes (6): Cube-GPT 1.1.9 release continuation, Final candidate8 artifacts, Implementation, Publication and exact limits, Regression campaign, Verification scope

### Community 61 - "Start-Company.ps1"
Cohesion: 0.18
Nodes (16): Assert-CompanyClosed(), Assert-RuntimeFiles(), Get-BundleManifest(), Get-CompanyProcessProfile(), Get-CompanyRunningMainProcess(), Get-NormalizedPath(), Get-RuntimeLinkTarget(), Initialize-CompanyRuntime() (+8 more)

### Community 63 - "Test-CompanyUpdaterRename.ps1"
Cohesion: 0.18
Nodes (12): Assert-CompanyCachedProof(), Join-CompanyPath(), Cache-Root(), Reset-Cache(), Cache-Root(), Check(), Fixture-Release(), Make-Archive() (+4 more)

### Community 64 - "Test-ProfileRepair.ps1"
Cohesion: 0.25
Nodes (11): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Repair-CompanyXingchiProvider(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-FailedUnchanged() (+3 more)

### Community 65 - "Test-CompanyUpdater.ps1"
Cohesion: 0.23
Nodes (6): Check(), Fixture-Release(), Make-Archive(), Put(), Reject(), Sign()

### Community 66 - "Cube-GPT"
Cohesion: 0.18
Nodes (11): 1.1.9 provider setup, Cube-GPT, Cube GPT 1.2.0 - Windows and Android, First launch, History, ownership and transport, Images, access and compaction, Managed Windows app 1.1.9, Picture tutorial (+3 more)

### Community 67 - "Apply-CubeGPT-Repair.ps1"
Cohesion: 0.36
Nodes (5): Assert-PlainAncestors(), Assert-Relative(), Get-RepairHash(), Get-RepairInventory(), Get-RepairLongPath()

### Community 69 - "README.md"
Cohesion: 0.30
Nodes (3): Standalone v1.2.0 published - December 28, 2026, Tutorial update - December 28, 2026, Automatic compaction

### Community 71 - "tools.rs"
Cohesion: 0.18
Nodes (8): BUILTINS, compact(), dispatcher(), extract(), js(), page(), public(), Session

### Community 72 - "tests.rs"
Cohesion: 0.13
Nodes (16): catalog_picker_only_offers_returned_ids(), constrained_history(), either_provider_alone_uses_only_its_catalog(), endpoint(), failed_stream_preserves_buffered_text(), images_use_selected_catalog_and_no_chat_text(), lazy_builtin_menu_and_budget(), lazy_mcp_discovery_reuse_and_dispatch() (+8 more)

### Community 73 - "with"
Cohesion: 0.08
Nodes (24): runs-on, steps, timeout-minutes, jobs, emulator, name, on, push (+16 more)

### Community 74 - "android_mobile.py"
Cohesion: 0.29
Nodes (19): check_connect(), click(), find(), fixture_history(), hide_ime(), launch(), main(), screen() (+11 more)

### Community 76 - "1.1.7 image verification"
Cohesion: 0.50
Nodes (3): 1.1.7 image verification, Live provider blocker, Verified native runtime path

### Community 78 - "with"
Cohesion: 0.05
Nodes (47): defaults, needs, runs-on, steps, timeout-minutes, runs-on, steps, runs-on (+39 more)

### Community 80 - "lib.rs"
Cohesion: 0.11
Nodes (5): Catalog, discover_models(), NEXT, runtime(), URLS

### Community 81 - ".turn"
Cohesion: 0.17
Nodes (6): clip(), count(), embed(), files(), prefix(), Session

### Community 82 - "Cube GPT 1.2.2 · Android test build"
Cohesion: 0.40
Nodes (5): Cube GPT 1.2.2 · Android test build, First chat, Installation and testing, Sidebar, Work with code

### Community 84 - "Cube GPT 1.2.0 portable preview"
Cohesion: 0.25
Nodes (8): Android, Connect an MCP server, Cube GPT 1.2.0 for Windows and Android, Download, How keys and history work, On-demand tools, Troubleshooting, Windows

### Community 85 - "Chat"
Cohesion: 0.06
Nodes (20): Chat, SimpleDrawerListener, displayImage(), filters(), grid(), images(), library(), searchBar() (+12 more)

### Community 88 - "Cube GPT portable preview"
Cohesion: 0.29
Nodes (7): Android, Android release APK, Build from source, Cube GPT 1.2.2 standalone clients, On-demand tools and MCP, Verification and scope, Windows

### Community 94 - "Windows 1.1.9"
Cohesion: 0.29
Nodes (7): 1. Open the app, 2. Add your first key, 3. Review where the key will go, 4. Choose a model and send a message, Cube-GPT setup guide, Earlier Windows controls, Windows 1.1.9

### Community 96 - "Company release publisher"
Cohesion: 0.25
Nodes (7): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key

### Community 103 - "Cube GPT Android: chat and coding workspace"
Cohesion: 0.50
Nodes (3): Changes, Cube GPT Android: chat and coding workspace, Reference review

### Community 106 - "Cube-GPT local request manager"
Cohesion: 0.29
Nodes (6): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Parallel generation allocation (1.1.9), Provider transport and recovery

## Knowledge Gaps
- **22 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 638 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **47 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Program` connect `Program` to `CompanyCli`, `json`, `Chat`?**
  _High betweenness centrality (0.210) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.05524752475247525 - nodes in this community are weakly interconnected._
- **Why does `BrokerTests` connect `BrokerTests` to `.admin`, `.keys`, `.start`, `.test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed`, `.test_discovery_failure_does_not_mark_replacement_credential_invalid`, `.raw`, `.test_fallback_returned_container_reuse_is_pinned_after_restart`, `json`, `.test_parallel_compaction_stays_on_ordered_primary`?**
  _High betweenness centrality (0.094) - this node is a cross-community bridge._
- **Should `.admin` be split into smaller, more focused modules?**
  _Cohesion score 0.0967741935483871 - nodes in this community are weakly interconnected._
- **Why does `ProviderTests` connect `ProviderTests` to `json`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Should `BundleStore` be split into smaller, more focused modules?**
  _Cohesion score 0.11008325624421832 - nodes in this community are weakly interconnected._