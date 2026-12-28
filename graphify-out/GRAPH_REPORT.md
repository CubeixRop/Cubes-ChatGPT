# Graph Report - Cubes-ChatGPT  (2026-12-28)

## Corpus Check
- 103 files · ~234,528 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 14 file(s) not represented in the graph (top: (none) 5, .cmd 4, .xml 2)

## Summary
- 1725 nodes · 4093 edges · 97 communities (52 shown, 45 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 169 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `e3158945`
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
- Cube
- DraftTests
- steps
- steps
- assemble_exe.py
- WorkflowTests
- AssemblyTests
- ChunkTests
- pathlib
- BundleStoreTests
- Session
- Company-Update.ps1
- test_update_spawn.cjs
- CompanyBroker.cs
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
- patch_app.py
- BrokerStartupTests
- LauncherBuildTests
- FullReleaseTests
- Session
- Cube-GPT 1.1.8 handoff
- test_bridge.cjs
- keys-preload.js
- PROVIDER-EVIDENCE.md
- .raw
- Upload-CompanyReleaseChunks.py
- Handler
- build-guide.cjs
- update-main.js
- .test_fallback_returned_container_reuse_is_pinned_after_restart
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
- Pool
- Provider
- app
- 1.1.7 image verification
- with
- Company release publisher
- lib.rs
- .turn
- Fixture
- NativeLauncherTests
- Response
- .onCreate
- Registry
- re
- Cube GPT portable preview
- cube
- Menu
- hashlib
- mcp.rs

## God Nodes (most connected - your core abstractions)
1. `BrokerTests` - 120 edges
2. `Program` - 100 edges
3. `CompanyCli` - 56 edges
4. `BrokerError` - 31 edges
5. `BundleStore` - 29 edges
6. `AssemblyTests` - 28 edges
7. `ChunkTests` - 26 edges
8. `WorkflowTests` - 26 edges
9. `require()` - 26 edges
10. `RawZipTests` - 25 edges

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

## Communities (97 total, 45 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.09
Nodes (8): ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo, FakeCodex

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

### Community 8 - "Cube"
Cohesion: 0.32
Nodes (3): Cube, runtime(), Session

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

### Community 19 - "Company-Update.ps1"
Cohesion: 0.25
Nodes (21): Assert-CompanyBundle(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle(), Get-CompanyLaunchBundle() (+13 more)

### Community 20 - "test_update_spawn.cjs"
Cohesion: 0.20
Nodes (6): assert, fs, os, path, { spawn, spawnSync }, bootstrapDirectLaunch()

### Community 21 - "CompanyBroker.cs"
Cohesion: 0.06
Nodes (10): CapacityRule, CubeGpt, CubeGpt.Broker, CredentialStore, CompanyProcess, LauncherForm, ProfileCredentials, Program (+2 more)

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 25 - "json"
Cohesion: 0.09
Nodes (18): read(), read_startup(), counters(), main(), sha(), admin(), read(), rpc() (+10 more)

### Community 27 - "Repository map"
Cohesion: 0.25
Nodes (8): Commands and prerequisites, Complete tracked path inventory, Final transport review checkpoint, Portable preview, Release evidence and limits, Repository map, Runtime and trust flow, Tracked files in the 1.1.9 tree

### Community 30 - "RawZipTests"
Cohesion: 0.17
Nodes (5): SafeGitHubRedirect, write_json(), package_manifest(), RawZipTests, sign_payload()

### Community 31 - "Program"
Cohesion: 0.06
Nodes (14): Assignment, BrokerError, CatalogProbe, KeyRecord, Library, ObjectOwnerRecord, Pending, PendingOpaqueContext (+6 more)

### Community 32 - "test_dom.cjs"
Cohesion: 0.14
Nodes (12): assert, broker(), { chromium }, clone(), fs, http, operations, path (+4 more)

### Community 33 - "test_updates.cjs"
Cohesion: 0.20
Nodes (7): assert, { EventEmitter }, fs, NONCE, path, source, vm

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 35 - "Cube-GPT agent instructions"
Cohesion: 0.29
Nodes (7): Cube-GPT agent instructions, Preserve a useful handoff, Product and release invariants, Start each run with current evidence, Subagents and repository mapping, Verification and publication, Windows UI work

### Community 37 - "patch_app.py"
Cohesion: 0.21
Nodes (13): stream(), Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash() (+5 more)

### Community 42 - "Cube-GPT 1.1.8 handoff"
Cohesion: 0.25
Nodes (8): 1.1.9 audit continuation (December 17, 2026), 1.2.0 bug-fix build, Changes, Cube-GPT 1.1.8 handoff, Portable preview on portable-shared-core, Provider and publication checks, Storage cleanup and next run, Verified package

### Community 43 - "test_bridge.cjs"
Cohesion: 0.20
Nodes (6): assert, { EventEmitter }, fs, path, source, vm

### Community 44 - "keys-preload.js"
Cohesion: 0.18
Nodes (25): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Parallel generation allocation (1.1.9), Provider transport and recovery, api(), attachMenu() (+17 more)

### Community 47 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.15
Nodes (12): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), NoRedirect, PreparedArchive (+4 more)

### Community 49 - "build-guide.cjs"
Cohesion: 0.22
Nodes (3): fs, pages, path

### Community 50 - "update-main.js"
Cohesion: 0.57
Nodes (5): cancelWorker(), check(), publish(), recoverCancelledQuit(), schedule()

### Community 53 - "NativeSession"
Cohesion: 0.12
Nodes (10): main(), call(), calls_sse(), do_GET(), do_POST(), reply(), CadenceSession, new_session() (+2 more)

### Community 54 - "desktop.rs"
Cohesion: 0.16
Nodes (4): Chat, main(), Stream, var()

### Community 55 - "Cube-GPT 1.1.9 release continuation"
Cohesion: 0.33
Nodes (6): Cube-GPT 1.1.9 release continuation, Final candidate8 artifacts, Implementation, Publication and exact limits, Regression campaign, Verification scope

### Community 56 - "docs/README.md"
Cohesion: 0.33
Nodes (3): Cube-GPT picture guide, Cube-GPT 1.1.7 real UI tutorial, Model-menu key management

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
Cohesion: 0.22
Nodes (9): 1.1.9 provider setup, Cube-GPT, First launch, History, ownership and transport, Images, access and compaction, Picture tutorial, Primary, Fallback and parallel requests, Privacy and integrity (+1 more)

### Community 67 - "Apply-CubeGPT-Repair.ps1"
Cohesion: 0.36
Nodes (5): Assert-PlainAncestors(), Assert-Relative(), Get-RepairHash(), Get-RepairInventory(), Get-RepairLongPath()

### Community 71 - "tools.rs"
Cohesion: 0.20
Nodes (7): BUILTINS, compact(), extract(), js(), page(), public(), Session

### Community 72 - "tests.rs"
Cohesion: 0.15
Nodes (12): constrained_history(), endpoint(), failed_stream_preserves_buffered_text(), lazy_builtin_menu_and_budget(), lazy_mcp_discovery_reuse_and_dispatch(), live_cache(), local_session(), Output (+4 more)

### Community 73 - "Pool"
Cohesion: 0.22
Nodes (3): Capture, Pool, Sink

### Community 76 - "1.1.7 image verification"
Cohesion: 0.50
Nodes (3): 1.1.7 image verification, Live provider blocker, Verified native runtime path

### Community 78 - "with"
Cohesion: 0.07
Nodes (34): defaults, runs-on, steps, runs-on, steps, defaults, runs-on, steps (+26 more)

### Community 79 - "Company release publisher"
Cohesion: 0.25
Nodes (7): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key

### Community 81 - ".turn"
Cohesion: 0.18
Nodes (6): clip(), count(), embed(), files(), prefix(), Session

### Community 86 - "Registry"
Cohesion: 0.25
Nodes (4): read_reply(), Registry, Server, SessionState

### Community 88 - "Cube GPT portable preview"
Cohesion: 0.33
Nodes (5): Android, Cube GPT 1.2.0 portable preview, On-demand tools and MCP, Verification and scope, Windows

### Community 94 - "Menu"
Cohesion: 0.30
Nodes (3): dispatcher(), Menu, normalize()

### Community 95 - "hashlib"
Cohesion: 0.33
Nodes (5): main(), main(), sha(), validate_version(), sha()

### Community 96 - "mcp.rs"
Cohesion: 0.20
Nodes (3): CACHE_TTL, MAX_REPLY, PROTOCOL

## Knowledge Gaps
- **7 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+2 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 522 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **45 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Program` connect `Program` to `CompanyCli`, `json`, `CompanyBroker.cs`?**
  _High betweenness centrality (0.194) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _7 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.08908780903665814 - nodes in this community are weakly interconnected._
- **Why does `BrokerTests` connect `BrokerTests` to `.admin`, `.keys`, `.start`, `.test_multiple_queued_requests_preserve_fifo_while_cancelled_waiter_is_removed`, `.test_discovery_failure_does_not_mark_replacement_credential_invalid`, `.raw`, `.test_fallback_returned_container_reuse_is_pinned_after_restart`, `json`, `.test_parallel_compaction_stays_on_ordered_primary`?**
  _High betweenness centrality (0.104) - this node is a cross-community bridge._
- **Should `.admin` be split into smaller, more focused modules?**
  _Cohesion score 0.0967741935483871 - nodes in this community are weakly interconnected._
- **Why does `AssemblyTests` connect `AssemblyTests` to `pathlib`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **Should `BundleStore` be split into smaller, more focused modules?**
  _Cohesion score 0.11008325624421832 - nodes in this community are weakly interconnected._