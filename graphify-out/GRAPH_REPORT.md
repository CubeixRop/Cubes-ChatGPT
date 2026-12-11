# Graph Report - Cubes-ChatGPT  (2026-12-11)

## Corpus Check
- 43 files · ~47,217 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 8 file(s) not represented in the graph (top: .cmd 4, (none) 1, .toml 1)

## Summary
- 798 nodes · 1705 edges · 26 communities (18 shown, 8 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 93 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `55ddf468`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- CompanyCli
- hashlib
- raw_zip_release.py
- Test-CompanyUpdater.ps1
- BundleStore
- LauncherForm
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
- compaction/README.md

## God Nodes (most connected - your core abstractions)
1. `CompanyCli` - 43 edges
2. `BundleStore` - 29 edges
3. `AssemblyTests` - 27 edges
4. `WorkflowTests` - 25 edges
5. `ChunkTests` - 24 edges
6. `RawZipTests` - 23 edges
7. `Get-CompanyLaunchBundle()` - 20 edges
8. `LauncherForm` - 20 edges
9. `BundleStoreTests` - 20 edges
10. `require()` - 18 edges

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

## Communities (26 total, 8 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.07
Nodes (9): CubeGpt, ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo (+1 more)

### Community 1 - "hashlib"
Cohesion: 0.05
Nodes (10): main(), sha(), NativeSettingsTests, read(), read_startup(), Connection, DownloadTests, DraftTests (+2 more)

### Community 2 - "raw_zip_release.py"
Cohesion: 0.10
Nodes (26): assemble(), check_file(), cloud(), copy_span(), download(), duplicate_free_object(), get_draft(), github_json() (+18 more)

### Community 3 - "Test-CompanyUpdater.ps1"
Cohesion: 0.11
Nodes (39): Assert-CompanyBundle(), Assert-CompanyCachedProof(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle() (+31 more)

### Community 4 - "BundleStore"
Cohesion: 0.10
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 5 - "LauncherForm"
Cohesion: 0.09
Nodes (9): CredentialStore, CompanyProcess, CredentialRequiredException, CustomProfileException, LauncherForm, ProfileCredentials, Program, SettingsFailure (+1 more)

### Community 6 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 7 - "env"
Cohesion: 0.04
Nodes (44): env, runs-on, steps, timeout-minutes, description, required, type, concurrency (+36 more)

### Community 8 - "Start-Company.ps1"
Cohesion: 0.11
Nodes (25): Get-CompanyPreflightKey(), Get-CompanyProfileProvider(), Invoke-CompanyPreflightRequest(), Invoke-CompanyProfileParser(), Test-CompanyProviderKey(), Update-CompanyProfileConfig(), Assert-CompanyClosed(), Assert-RuntimeFiles() (+17 more)

### Community 9 - "Upload-CompanyReleaseChunks.py"
Cohesion: 0.13
Nodes (12): bounded_read(), ChunkPublisher, transfer(), exact_fields(), GitHub, main(), NoRedirect, PreparedArchive (+4 more)

### Community 10 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 11 - "steps"
Cohesion: 0.06
Nodes (32): if, runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, COMPANY_RELEASE_ID (+24 more)

### Community 12 - "assemble_exe.py"
Cohesion: 0.19
Nodes (21): anonymous_download_target(), api_headers(), api_json(), assemble(), AssemblyError, check_file(), cloud(), download_asset() (+13 more)

### Community 16 - "Publisher.Common.ps1"
Cohesion: 0.18
Nodes (18): Assert-CompanyManifestObject(), Assert-CompanyPackageManifest(), Assert-CompanyRepository(), Assert-CompanyUploadedAsset(), Assert-CompanyVersion(), Assert-CompanyZipSettings(), Get-CompanyPublishRepositories(), Get-CompanyReusableDraft() (+10 more)

### Community 17 - "BundleStoreTests"
Cohesion: 0.28
Nodes (4): BundleStoreTests, digest(), manifest_bytes(), payload()

### Community 20 - "Company release publisher"
Cohesion: 0.25
Nodes (7): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key

### Community 21 - "Cube-GPT"
Cohesion: 0.33
Nodes (5): Cube-GPT, Get started, Other downloads, Updates and chat context, Your key and files

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

## Knowledge Gaps
- **5 isolated node(s):** `CanRead`, `CanSeek`, `CanWrite`, `Length`, `Position`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 248 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `AssemblyTests` connect `AssemblyTests` to `hashlib`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._
- **What connects `CanRead`, `CanSeek`, `CanWrite` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.0691358024691358 - nodes in this community are weakly interconnected._
- **Why does `WorkflowTests` connect `WorkflowTests` to `hashlib`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Should `hashlib` be split into smaller, more focused modules?**
  _Cohesion score 0.0504828797190518 - nodes in this community are weakly interconnected._
- **Why does `ChunkTests` connect `ChunkTests` to `hashlib`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._
- **Should `raw_zip_release.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09730301427815971 - nodes in this community are weakly interconnected._