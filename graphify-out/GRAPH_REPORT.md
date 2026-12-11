# Graph Report - Cubes-ChatGPT  (2026-12-11)

## Corpus Check
- 69 files · ~81,243 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: .cmd 4, (none) 3, .toml 1)

## Summary
- 1198 nodes · 2803 edges · 50 communities (27 shown, 23 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 126 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `292f2d6b`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- CompanyCli
- Connection
- json
- Test-CompanyUpdater.ps1
- BundleStore
- CompanyBroker.cs
- env
- env
- Start-Company.ps1
- Upload-CompanyReleaseChunks.py
- steps
- steps
- assemble_exe.py
- WorkflowTests
- AssemblyTests
- ChunkTests
- json
- BundleStoreTests
- Session
- LauncherForm
- Company release publisher
- Cube-GPT
- Small uploads for root-only company updates
- CubeGpt.cs
- NativeSession
- NativeSettingsTests
- DraftTests
- Response
- raw_zip_release.py
- RawZipTests
- Program
- keys-preload.js
- hashlib
- RepairTests
- docs/README.md
- BrokerTests
- patch_app.py
- BrokerStartupTests
- test_patch.py
- FullReleaseTests
- Session
- Fixture
- CredentialStore
- keys-preload.js
- PROVIDER-EVIDENCE.md
- tutorial-1.1.7/README.md
- FakeCodex
- Handler
- CompanyProcess

## God Nodes (most connected - your core abstractions)
1. `Program` - 66 edges
2. `BrokerTests` - 64 edges
3. `CompanyCli` - 48 edges
4. `BundleStore` - 29 edges
5. `AssemblyTests` - 27 edges
6. `WorkflowTests` - 25 edges
7. `require()` - 25 edges
8. `BrokerError` - 24 edges
9. `ChunkTests` - 24 edges
10. `RawZipTests` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Build and publish` --references--> `sha256()`  [INFERRED]
  publisher/README.md → tests/check_native_compaction.py
- `Repository rename and older installations` --references--> `sha256()`  [INFERRED]
  publisher/README.md → tests/check_native_compaction.py
- `Administration contract` --references--> `discover()`  [INFERRED]
  broker/PROTOCOL.md → ui/keys-preload.js
- `Cache-Root()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdater.ps1 → client/Company-Update.ps1
- `Reset-Cache()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdater.ps1 → client/Company-Update.ps1

## Import Cycles
- None detected.

## Communities (50 total, 23 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.13
Nodes (7): ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo

### Community 2 - "json"
Cohesion: 0.09
Nodes (3): main(), sha(), test_key()

### Community 3 - "Test-CompanyUpdater.ps1"
Cohesion: 0.09
Nodes (44): Assert-CompanyBundle(), Assert-CompanyCachedProof(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle() (+36 more)

### Community 4 - "BundleStore"
Cohesion: 0.11
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 5 - "CompanyBroker.cs"
Cohesion: 0.13
Nodes (3): CapacityRule, CubeGpt, CubeGpt.Broker

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "Start-Company.ps1"
Cohesion: 0.07
Nodes (42): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-CompanyClosed(), Assert-RuntimeFiles() (+34 more)

### Community 9 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.14
Nodes (12): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), NoRedirect, PreparedArchive (+4 more)

### Community 10 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 11 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 12 - "assemble_exe.py"
Cohesion: 0.20
Nodes (21): anonymous_download_target(), api_headers(), api_json(), assemble(), AssemblyError, check_file(), cloud(), download_asset() (+13 more)

### Community 16 - "json"
Cohesion: 0.10
Nodes (13): read(), read_startup(), counters(), main(), sha(), admin(), read(), rpc() (+5 more)

### Community 17 - "BundleStoreTests"
Cohesion: 0.26
Nodes (4): BundleStoreTests, digest(), manifest_bytes(), payload()

### Community 20 - "Company release publisher"
Cohesion: 0.11
Nodes (9): NativeLauncherTests, Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key (+1 more)

### Community 21 - "Cube-GPT"
Cohesion: 0.12
Nodes (13): 1.1.7 image verification, Live provider blocker, Verified native runtime path, Automatic compaction, Automatic updates and repair, Conversations, attachments, and transport, Cube-GPT, First launch (+5 more)

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "CubeGpt.cs"
Cohesion: 0.18
Nodes (3): Program, SettingsFailure, StartupException

### Community 29 - "raw_zip_release.py"
Cohesion: 0.21
Nodes (19): assemble(), cloud(), copy_span(), download(), duplicate_free_object(), get_draft(), github_json(), main() (+11 more)

### Community 30 - "RawZipTests"
Cohesion: 0.21
Nodes (4): write_json(), package_manifest(), RawZipTests, sign_payload()

### Community 31 - "Program"
Cohesion: 0.10
Nodes (9): Assignment, BrokerError, KeyRecord, Library, Pending, Pool, Program, Request (+1 more)

### Community 32 - "keys-preload.js"
Cohesion: 0.06
Nodes (20): fs, pages, path, assert, { EventEmitter }, fs, path, source (+12 more)

### Community 33 - "hashlib"
Cohesion: 0.22
Nodes (10): main(), sha(), build(), inventory(), main(), overlay_files(), main(), prepare() (+2 more)

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 36 - "BrokerTests"
Cohesion: 0.07
Nodes (4): BrokerTests, slow(), primary(), await_waiters()

### Community 37 - "patch_app.py"
Cohesion: 0.27
Nodes (9): Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash(), rewrite() (+1 more)

### Community 44 - "keys-preload.js"
Cohesion: 0.21
Nodes (24): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Provider transport and recovery, api(), attachMenu(), close() (+16 more)

## Knowledge Gaps
- **6 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+1 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 353 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **23 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BrokerTests` connect `BrokerTests` to `json`?**
  _High betweenness centrality (0.068) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.125544267053701 - nodes in this community are weakly interconnected._
- **Why does `ChunkTests` connect `ChunkTests` to `json`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.08686868686868687 - nodes in this community are weakly interconnected._
- **Why does `WorkflowTests` connect `WorkflowTests` to `json`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Should `Test-CompanyUpdater.ps1` be split into smaller, more focused modules?**
  _Cohesion score 0.08883693746347165 - nodes in this community are weakly interconnected._