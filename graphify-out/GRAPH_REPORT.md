# Graph Report - Cubes-ChatGPT  (2026-12-14)

## Corpus Check
- 84 files · ~215,965 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: .cmd 4, (none) 3, .toml 1)

## Summary
- 1392 nodes · 3395 edges · 56 communities (34 shown, 22 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 148 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- CompanyCli
- Connection
- raw_zip_release.py
- CredentialStore
- BundleStore
- env
- env
- LauncherForm
- Cube-GPT 1.1.8 handoff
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
- Cube-GPT
- Small uploads for root-only company updates
- Publisher.Common.ps1
- json
- NativeSettingsTests
- test_assemble_exe.py
- UpdateWorkerTests
- THIRD-PARTY-NOTICES.md
- RawZipTests
- Program
- test_dom.cjs
- test_updates.cjs
- RepairTests
- BrokerTests
- patch_app.py
- BrokerStartupTests
- hashlib
- Session
- Company release publisher
- test_bridge.cjs
- keys-preload.js
- PROVIDER-EVIDENCE.md
- Upload-CompanyReleaseChunks.py
- Handler
- build-guide.cjs
- update-main.js
- Fixture
- NativeSession
- Fixture
- fixture
- Fixture
- NativeLauncherTests
- Provider

## God Nodes (most connected - your core abstractions)
1. `BrokerTests` - 99 edges
2. `Program` - 84 edges
3. `CompanyCli` - 56 edges
4. `BundleStore` - 29 edges
5. `AssemblyTests` - 28 edges
6. `BrokerError` - 27 edges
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
- `Verified package` --references--> `publish()`  [INFERRED]
  docs/HANDOFF.md → ui/update-main.js
- `Cache-Root()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdater.ps1 → client/Company-Update.ps1

## Import Cycles
- None detected.

## Communities (56 total, 22 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.06
Nodes (9): CubeGpt, ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo (+1 more)

### Community 2 - "raw_zip_release.py"
Cohesion: 0.22
Nodes (20): assemble(), check_file(), cloud(), copy_span(), download(), duplicate_free_object(), get_draft(), github_json() (+12 more)

### Community 4 - "BundleStore"
Cohesion: 0.11
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "LauncherForm"
Cohesion: 0.12
Nodes (6): CompanyProcess, LauncherForm, ProfileCredentials, Program, SettingsFailure, StartupException

### Community 9 - "Cube-GPT 1.1.8 handoff"
Cohesion: 0.50
Nodes (4): Changes, Cube-GPT 1.1.8 handoff, Provider and publication checks, Verified package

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
Nodes (70): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Repair-CompanyXingchiProvider(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-CompanyBundle() (+62 more)

### Community 20 - "test_update_spawn.cjs"
Cohesion: 0.20
Nodes (6): assert, fs, os, path, { spawn, spawnSync }, bootstrapDirectLaunch()

### Community 21 - "Cube-GPT"
Cohesion: 0.05
Nodes (31): Cube-GPT agent instructions, Preserve a useful handoff, Product and release invariants, Start each run with current evidence, Subagents and repository mapping, Verification and publication, Windows UI work, 1.1.7 image verification (+23 more)

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 25 - "json"
Cohesion: 0.08
Nodes (16): main(), read(), read_startup(), counters(), main(), sha(), admin(), read() (+8 more)

### Community 27 - "test_assemble_exe.py"
Cohesion: 0.14
Nodes (5): main(), sha(), validate_version(), DraftTests, Response

### Community 30 - "RawZipTests"
Cohesion: 0.19
Nodes (4): write_json(), package_manifest(), RawZipTests, sign_payload()

### Community 31 - "Program"
Cohesion: 0.06
Nodes (14): Assignment, BrokerError, CapacityRule, KeyRecord, Library, ObjectOwnerRecord, Pending, PendingOpaqueContext (+6 more)

### Community 32 - "test_dom.cjs"
Cohesion: 0.17
Nodes (12): assert, broker(), { chromium }, clone(), fs, http, operations, path (+4 more)

### Community 33 - "test_updates.cjs"
Cohesion: 0.20
Nodes (7): assert, { EventEmitter }, fs, NONCE, path, source, vm

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 36 - "BrokerTests"
Cohesion: 0.06
Nodes (5): BrokerTests, slow(), primary(), await_waiters(), event()

### Community 37 - "patch_app.py"
Cohesion: 0.23
Nodes (12): Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash(), rewrite() (+4 more)

### Community 40 - "hashlib"
Cohesion: 0.15
Nodes (9): build(), check_overlay_bytes(), inventory(), main(), overlay_files(), main(), prepare(), sha256_file() (+1 more)

### Community 42 - "Company release publisher"
Cohesion: 0.25
Nodes (8): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key, sha256()

### Community 43 - "test_bridge.cjs"
Cohesion: 0.15
Nodes (8): assert, { EventEmitter }, fs, path, setupDirectLaunch(), app, source, vm

### Community 44 - "keys-preload.js"
Cohesion: 0.19
Nodes (24): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Provider transport and recovery, api(), attachMenu(), close() (+16 more)

### Community 47 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.14
Nodes (12): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), NoRedirect, PreparedArchive (+4 more)

### Community 49 - "build-guide.cjs"
Cohesion: 0.22
Nodes (3): fs, pages, path

### Community 50 - "update-main.js"
Cohesion: 0.57
Nodes (5): cancelWorker(), check(), publish(), recoverCancelledQuit(), schedule()

### Community 53 - "NativeSession"
Cohesion: 0.26
Nodes (3): CadenceSession, new_session(), NativeSession

### Community 55 - "fixture"
Cohesion: 0.24
Nodes (3): LauncherBuildTests, fixture(), PatchTests

## Knowledge Gaps
- **6 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+1 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 413 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Program` connect `Program` to `CompanyCli`, `json`?**
  _High betweenness centrality (0.223) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.06108442004118051 - nodes in this community are weakly interconnected._
- **Why does `BrokerTests` connect `BrokerTests` to `json`?**
  _High betweenness centrality (0.097) - this node is a cross-community bridge._
- **Should `BundleStore` be split into smaller, more focused modules?**
  _Cohesion score 0.11008325624421832 - nodes in this community are weakly interconnected._
- **Why does `ChunkTests` connect `ChunkTests` to `json`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._
- **Should `env` be split into smaller, more focused modules?**
  _Cohesion score 0.044444444444444446 - nodes in this community are weakly interconnected._