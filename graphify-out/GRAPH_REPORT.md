# Graph Report - Cubes-ChatGPT  (2026-12-11)

## Corpus Check
- 45 files · ~49,422 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 9 file(s) not represented in the graph (top: .cmd 4, (none) 2, .toml 1)

## Summary
- 814 nodes · 1719 edges · 36 communities (20 shown, 16 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 93 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0c02dc1c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- CompanyCli
- Connection
- hashlib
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
- NativeSettingsTests
- DraftTests
- Response
- raw_zip_release.py
- RawZipTests
- json
- build-guide.cjs
- SafeGitHubRedirect
- docs/README.md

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

## Communities (36 total, 16 thin omitted)

### Community 0 - "CompanyCli"
Cohesion: 0.11
Nodes (8): ChatCounter, CompactionProof, CompactOperation, CompanyCli, CounterFile, LiveChat, RequestInfo, FakeCodex

### Community 2 - "hashlib"
Cohesion: 0.12
Nodes (6): main(), sha(), digest(), sha(), sign_payload(), test_key()

### Community 3 - "Test-CompanyUpdater.ps1"
Cohesion: 0.11
Nodes (39): Assert-CompanyBundle(), Assert-CompanyCachedProof(), Assert-CompanyObject(), Assert-CompanyRelativePath(), Assert-CompanySchema(), ConvertTo-CompanyVersion(), Expand-CompanyArchive(), Get-CompanyCachedBundle() (+31 more)

### Community 4 - "BundleStore"
Cohesion: 0.10
Nodes (10): BoundedStream, CanRead, CanSeek, CanWrite, Length, Position, BundleStore, Record (+2 more)

### Community 5 - "LauncherForm"
Cohesion: 0.06
Nodes (10): CubeGpt, CredentialStore, CompanyProcess, CredentialRequiredException, CustomProfileException, LauncherForm, ProfileCredentials, Program (+2 more)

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
Cohesion: 0.14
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
Cohesion: 0.29
Nodes (3): BundleStoreTests, manifest_bytes(), payload()

### Community 20 - "Company release publisher"
Cohesion: 0.25
Nodes (7): Build and publish, Company release publisher, GitHub token, Large ZIP upload fallback, Offline verification, Repository rename and older installations, Signing key

### Community 21 - "Cube-GPT"
Cohesion: 0.18
Nodes (10): 1. Start the EXE and enter your key, 2. Chat, attach files and request images, 3. Change keys, choose access and stay up to date, Cube-GPT, Get started, Image creation, Other downloads, Picture guide (+2 more)

### Community 22 - "Small uploads for root-only company updates"
Cohesion: 0.40
Nodes (4): Assemble in GitHub, Offline checks, Prepare locally, Small uploads for root-only company updates

### Community 29 - "raw_zip_release.py"
Cohesion: 0.22
Nodes (19): assemble(), check_file(), cloud(), copy_span(), download(), duplicate_free_object(), get_draft(), github_json() (+11 more)

### Community 30 - "RawZipTests"
Cohesion: 0.21
Nodes (4): read_json(), write_json(), package_manifest(), RawZipTests

### Community 32 - "build-guide.cjs"
Cohesion: 0.22
Nodes (3): fs, pages, path

## Knowledge Gaps
- **5 isolated node(s):** `CanRead`, `CanSeek`, `CanWrite`, `Length`, `Position`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 262 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **16 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `AssemblyTests` connect `AssemblyTests` to `hashlib`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **What connects `CanRead`, `CanSeek`, `CanWrite` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CompanyCli` be split into smaller, more focused modules?**
  _Cohesion score 0.10844155844155844 - nodes in this community are weakly interconnected._
- **Why does `WorkflowTests` connect `WorkflowTests` to `test_assemble_workflow.py`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Should `hashlib` be split into smaller, more focused modules?**
  _Cohesion score 0.11561561561561562 - nodes in this community are weakly interconnected._
- **Why does `ChunkTests` connect `ChunkTests` to `hashlib`?**
  _High betweenness centrality (0.020) - this node is a cross-community bridge._
- **Should `Test-CompanyUpdater.ps1` be split into smaller, more focused modules?**
  _Cohesion score 0.10901960784313726 - nodes in this community are weakly interconnected._