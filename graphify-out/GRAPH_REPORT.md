# Graph Report - Cubes-ChatGPT  (2026-12-11)

## Corpus Check
- 65 files · ~71,755 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: .cmd 4, (none) 3, .toml 1)

## Summary
- 1124 nodes · 2589 edges · 45 communities (26 shown, 19 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 114 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c8e37524`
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
- Publisher.Common.ps1
- BundleStoreTests
- Session
- NativeAuthTests
- Company release publisher
- Cube-GPT
- Small uploads for root-only company updates
- Upload-CompanyReleaseChunks.py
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
- Fixture
- test_assemble_exe.py
- Cube-GPT local request manager
- PROVIDER-EVIDENCE.md
- ui/README.md

## God Nodes (most connected - your core abstractions)
1. `Program` - 62 edges
2. `BrokerTests` - 48 edges
3. `CompanyCli` - 44 edges
4. `BundleStore` - 29 edges
5. `AssemblyTests` - 27 edges
6. `WorkflowTests` - 25 edges
7. `require()` - 25 edges
8. `ChunkTests` - 24 edges
9. `RawZipTests` - 23 edges
10. `BrokerError` - 22 edges

## Surprising Connections (you probably didn't know these)
- `Cache-Root()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdater.ps1 → client/Company-Update.ps1
- `Reset-Cache()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdater.ps1 → client/Company-Update.ps1
- `Cache-Root()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdaterRename.ps1 → client/Company-Update.ps1
- `Reset-Cache()` --calls--> `Join-CompanyPath()`  [INFERRED]
  tests/Test-CompanyUpdaterRename.ps1 → client/Company-Update.ps1
- `Get-CompanyRunningBundle()` --calls--> `Get-CimInstance()`  [INFERRED]
  client/Company-Update.ps1 → tests/Test-ReopenCompany.ps1

## Import Cycles
- None detected.

## Communities (45 total, 19 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.12
Nodes (5): ChatCounter, CompanyCli, CounterFile, RequestInfo, FakeCodex

### Community 2 - "json"
Cohesion: 0.08
Nodes (4): main(), read(), read_startup(), sha()

### Community 3 - "Test-CompanyUpdater.ps1"
Cohesion: 0.09
Nodes (44): Assert-CompanyBundle(), Assert-CompanyCachedProof(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle() (+36 more)

### Community 4 - "BundleStore"
Cohesion: 0.11
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 5 - "CompanyBroker.cs"
Cohesion: 0.05
Nodes (15): CapacityRule, CubeGpt, CubeGpt.Broker, CredentialStore, CompanyProcess, CredentialRequiredException, CustomProfileException, LauncherForm (+7 more)

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "Start-Company.ps1"
Cohesion: 0.10
Nodes (27): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-CompanyClosed(), Assert-RuntimeFiles() (+19 more)

### Community 9 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.22
Nodes (8): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), PreparedArchive, require()

### Community 10 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 11 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 12 - "assemble_exe.py"
Cohesion: 0.21
Nodes (21): anonymous_download_target(), api_headers(), api_json(), assemble(), AssemblyError, check_file(), cloud(), download_asset() (+13 more)

### Community 16 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 17 - "BundleStoreTests"
Cohesion: 0.26
Nodes (4): BundleStoreTests, digest(), manifest_bytes(), payload()

### Community 20 - "Company release publisher"
Cohesion: 0.25
Nodes (7): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key

### Community 21 - "Cube-GPT"
Cohesion: 0.17
Nodes (10): Automatic compaction, Automatic updates and repair, Conversations, attachments, and transport, Cube-GPT, First launch, Images, access, and compaction, Manage API keys from the model menu, Picture tutorial (+2 more)

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 24 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.14
Nodes (4): NoRedirect, read_json(), unique_object(), verify_signature()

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
Nodes (37): fs, pages, path, api(), attachMenu(), close(), confirmDelete(), discover() (+29 more)

### Community 33 - "hashlib"
Cohesion: 0.22
Nodes (10): main(), sha(), build(), inventory(), main(), overlay_files(), main(), prepare() (+2 more)

### Community 34 - "RepairTests"
Cohesion: 0.16
Nodes (6): manifest(), RepairTests, b64(), rsa_component(), row(), sha()

### Community 37 - "patch_app.py"
Cohesion: 0.28
Nodes (9): Asar, digest(), integrity(), main(), patch(), patch_executable(), header_hash(), rewrite() (+1 more)

### Community 44 - "Cube-GPT local request manager"
Cohesion: 0.33
Nodes (5): Administration contract, Credential storage, Cube-GPT local request manager, Isolated protocol tests, Provider transport and recovery

## Knowledge Gaps
- **6 isolated node(s):** `Closed`, `CanRead`, `CanSeek`, `CanWrite`, `Length` (+1 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 329 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BrokerTests` connect `BrokerTests` to `json`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **What connects `Closed`, `CanRead`, `CanSeek` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.11764705882352941 - nodes in this community are weakly interconnected._
- **Why does `ChunkTests` connect `ChunkTests` to `json`?**
  _High betweenness centrality (0.020) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.07918552036199095 - nodes in this community are weakly interconnected._
- **Why does `Program` connect `Program` to `CompanyCli`, `CompanyBroker.cs`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Should `Test-CompanyUpdater.ps1` be split into smaller, more focused modules?**
  _Cohesion score 0.08883693746347165 - nodes in this community are weakly interconnected._