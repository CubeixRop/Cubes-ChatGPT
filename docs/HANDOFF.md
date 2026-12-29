## Standalone Android and Windows 1.2.4 — published December 29, 2026

[Release v1.2.4](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4) went public at `2026-12-29T15:23:33Z` as a stable release. The tag points to [`6bc940f3998bfd82a977ac4184d3cb051f8ad5e4`](https://github.com/CubeixRop/Cubes-ChatGPT/commit/6bc940f3998bfd82a977ac4184d3cb051f8ad5e4) on `portable-shared-core`. The intervening commit `87f1f70` changed only this handoff. All five jobs in [Portable clients run 52538799648](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52538799648) passed: benchmark, build, android, android-update and android-emulator. Use that run for the native test results; the local `link.exe` resolved to a GNU utility instead of the MSVC linker.

### Public downloads

At `2026-12-29T15:26:32Z` anonymous HTTPS GETs returned HTTP 200 for the release page and all three assets. Each download matched the staged file byte for byte and matched GitHub’s size and SHA-256. The checksum file lists both binaries. [GitHub Latest](https://github.com/CubeixRop/Cubes-ChatGPT/releases/latest) still resolved to managed Windows `v1.1.9`. All 13 earlier release IDs and publication times and all 41 earlier asset IDs, names, sizes, digests and update times matched the prepublication inventory.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [Cube-GPT-1.2.4-android-arm64.apk](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-android-arm64.apk) | 21616722 | `aa1b591e3874276b97741becafd2735c971bea014899069ee9bca15cb5c1a69c` |
| [Cube-GPT-1.2.4-windows-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-windows-x64.exe) | 26077184 | `b96b5aba2c0ddb787620e5deaa47bf5af1b13ec8126de5fbe0cc7c43862b803b` |
| [SHA256SUMS.txt](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/SHA256SUMS.txt) | 196 | `7e21de700b309e7635c5aae9b257679cd5c64a283c6702bfa4f544f9081d2236` |

### Packaged clients and update discovery

- **Android:** Kept the existing signed `dev.cube.portable` APK (1.2.4, version code 10204). All 154 payload entries matched the unsigned CI APK (`a1ec96bcbff797d875991d7b4350a24a71944b504e7f97cf0f6f304ac2c43241`). Verified v2/v3, one signer, and the same certificate SHA-256 as 1.2.2 and 1.2.3: `6e4eb00029b4420b886ec954f9071c186eba2a96dd7d02dd8dea30e78fbce251`. The release is non-debug, ARM64 only, with 16 KiB aligned native segments. Package checks included an inventory for private material.
- **Upgrade:** On a fresh Android 11 emulator with ARM64 translation, installed signed 1.2.2 → 1.2.3 → 1.2.4 in place. UID, first installation time, Codex project `Example.py` and Medium effort survived the final upgrade. A synthetic value entered via **Add API key** populated only the selected provider’s masked field. Leaving the form cleared the unsubmitted values.
- **Discovery:** After publication, [commit 0e08ab2](https://github.com/CubeixRop/Cubes-ChatGPT/commit/0e08ab20116fd80fb1c8e0dd78e883cf92cc26b6) updated the [Android fallback feed](https://raw.githubusercontent.com/CubeixRop/Cubes-ChatGPT/portable-shared-core/docs/android-updates.json). Both branch and commit URLs returned HTTP 200 anonymously and matched the committed bytes and public APK fields. With the emulator using the host HTTPS proxy, the signed app’s startup and manual checks each showed “You’re up to date.” after publication. The CI installer test uses a fixture; the signed upgrade used the actual APKs. Versions before 1.2.4 require a manual update.
- **Windows:** The x64 EXE matched the CI executable byte for byte. Standalone 1.2.2, 1.2.4 and a cold 1.2.4 relaunch each opened a visible 640 × 480 window on an isolated desktop, exited with code 0 and preserved the synthetic offline history byte for byte. The EXE has no Authenticode signature. Standalone upgrades are manual.

### UI scope and remaining live tests

The [illustrated setup guide](portable-1.2.4.md) follows the standalone interfaces. Android retains the ChatGPT Work/Codex switcher, drawer, composer, effort and update controls; **+ → Connect → Add API key** opens the provider dialog. Windows keeps sign-in, **Add API key**, the model catalog and composer, with **Images** beside **Chat**. Keys are session-only. The managed 1.1.8 model-menu key library (named keys, endpoint display, Primary/Fallback controls and Automatic fallback) remains specific to managed Windows. The Windows illustration is a setup diagram.

The selected OmniAI route uses `openai/gpt-image-2.6-flare` at `/v1/images/generations`. A JarvisAI conversation uses the selected model’s Responses image-generation tool even when an OmniAI key is also present. Live image generation with both providers remains unverified: no usable provider credentials were available. Local fixtures and packaged checks cannot confirm account access, permission, billing, capacity or image entitlement. If live validation is authorized, use a separate test conversation for each provider and record the result without keys or private diagnostics.

## Standalone Android 1.2.3 and Windows setup

[Android 1.2.3](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.3) uses `07937193aba40bedca59c8320a12176463876a3f` on `portable-shared-core`. [All four jobs](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52449600640) passed. The signed APK (`dev.cube.portable`, version code 10203) has SHA-256 `94e18ed775f6fddfe14b6ca78c7571916ac5ff59e4e9347bf2d20e09952c781c`. Its 153 payload entries match the unsigned CI artifact, and v2/v3 signatures match the 1.2.2 certificate. A separate local Android 11 emulator installed signed 1.2.2, imported `Example.py` in Codex and upgraded in place to signed 1.2.3. The install identity and project survived. Effort routing, same-model retries and either-provider setup used local fixtures. Live provider effort, images and caching were not checked.

[The 1.2.3 walkthrough](portable-1.2.3.md) covers Android 1.2.3 and Windows x64 1.2.2. Android 1.2.3 upgrades manually. Launch checks began in 1.2.4.

Published 2026-12-29T06:12:20Z. The anonymous APK and checksum downloads were byte-identical to the signed local delivery. The Android fallback mirrored that stable GitHub asset until 1.2.4. [Public tutorial commit](https://github.com/CubeixRop/Cubes-ChatGPT/commit/c495a5237cd34917f810ed756607b89a456f5250) includes the four illustrations.

## Standalone v1.2.2 - Android and Windows

Release source: `327af5caa8bc75f4a00fd5eb80ccff5459d59fb7` on `portable-shared-core`. [Build and emulator](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52339273764) passed Windows, benchmark, Android build and emulator jobs. [Signed Android verification](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52353991762) exercised the signed 1.2.0 to 1.2.2 upgrade and reinstall. [Setup and checksums](portable-1.2.2.md) cover the Windows x64 EXE and release-signed ARM64 APK (`dev.cube.portable`, versionCode 10202). Offline launch and close preserved a synthetic Windows history database. Keep the managed v1.1.9 Latest pointer for clients fetching `company-update.json`. Verify [release metadata](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.2) and public hashes before redistribution. Provider tests used loopback fixtures. Live image access and prompt caching are unverified. The opt-in `live_cache` probe requires a fresh local provider key.

## Standalone v1.2.0 published - December 28, 2026

The public v1.2.0 release targets 92b3ffe on portable-shared-core. The compiled sources match Actions run 52276393879 (6335b4f). The release has a Windows x64 EXE, a release-signed ARM64 APK and SHA256SUMS.txt. Use the versioned links in `docs/portable-1.2.0.md`. The Latest pointer stays on managed v1.1.9 because installed Windows clients resolve company-update.json from that endpoint. The following preview and pre-publication notes are historical. Keep test credentials out of all downloads and repository files.

## Tutorial update - December 28, 2026

GitHub lists v1.1.9 as the published Windows release. The earlier pre-publication notes below are historical. Actions 52271888935 passed Windows, Android and benchmark jobs on c4f86df. The Windows x64 GUI header and Android ARM64 contents were checked; the APK passed v2 signature verification. Extracted hashes are in `docs/portable-1.2.0.md`. The tutorial update starts at main e2d0ec0 and is shared with portable-shared-core (preview implementation c4f86df). Start at `docs/README.md`; verify preview steps against the portable branch and successful Actions builds. For later updates, confirm release and artifact names, check links and keep the illustrated setup matched to the relevant version.

# Cube-GPT 1.1.9 release continuation

Updated December 23, 2026. The reviewed final package is candidate8; its final repair and replacement checks passed. Publication is the next action. Branch release/1.1.9-parallel-agents starts at c622c1bebbce624f386a4ce17c5630e0f981ce0f. Revalidate current Git and public release state before any publication operation.

## Implementation

- Detection requires explicit consent before sending a key to all three model-list endpoints: Xingchi https://api.xingchiapi.com/v1/models, JarvisAI https://jarvisai.to/v1/models, and OmniAI https://sub.omniai.cc/v1/models. Only a unique valid catalog with explicit authentication rejections from the others can be saved. Ambiguity, timeout, malformed catalogs, replacement mismatch and atomic-storage failure preserve saved state. Progress and results are sanitized.
- Each key retains its endpoint and returned catalog. Native model choices use those catalogs, including setup with an empty library. Example model names confer no entitlement. Custom provider/authentication settings remain intact. Provider headers, credential revisions, remote objects, encrypted context, cooldowns, cancellation and accepted-work/no-replay boundaries remain isolated. Cross-provider recovery requires a positively portable request and a recognized pre-execution rejection. Optional parallel allocation stays within the selected endpoint.
- Protected ownership state supports extended Windows paths. Fresh managed configurations permit ten simultaneous child agents while preserving explicit settings. Automatic compaction remains every 95 completed successful user turns per chat, including 95/190 boundaries and restart persistence.
- Startup writes BOM-free UTF-8 directly; relaunches with a canonical explicit profile argument; forwards to the intended running profile; selects only authenticated strictly newer cached bundles without discovery; and migrates only recognized default-profile company shortcuts. Custom authentication and explicit data paths remain intact.
- Candidate7 restores a missing SystemDrive from Environment.SystemDirectory before native launch. The old updater helper intentionally strips this variable. Candidate6's actual replacement created four literal app/%SystemDrive% Windows cache files, invalidating later strict inventories. Candidate6 is retained as failed evidence and must not ship. Candidate7 passed an actual old118 replacement and exact installed inventory, but review found that the UI and native bridge stripped SystemDrive again for later worker launches. Candidate8 carries it through both whitelists and derives the Windows drive before starting PowerShell when absent. This adds one standard Windows variable; provider credentials and broker/publisher capabilities remain excluded. Signature, inventory and quit-acknowledgement checks remain unchanged.

## Final candidate8 artifacts

Task workspace: work/release119-candidate8. Manifest SHA-256: 9950975cffaafefe7204d16441538126681de13d2c4cbde6c4065cc2141b8097.

| Asset | Bytes | SHA-256 |
| --- | ---: | --- |
| ChatGPT-Company-1.1.9-win-x64.zip | 1156971498 | da71d832e294d393a96a09106168fb08189ad7f372b4056f33ac724c68c365a3 |
| Cube-GPT-1.1.9-win-x64.exe | 1157020682 | 7845dfd09ff4c106dd3731b803e7f45b3b3ff8d2e6cf3eceb0b411c3663c42e3 |
| Cube-GPT-1.1.9-repair.zip | 375575356 | 5ad81d424a4e539d8d8ea573697c32a51bebdf9c855e4233e30c124145d70d03 |
| company-update.json | 1108 | 8ba0c5d39714f578a2da59d8d29066da9752f82b890926d3532d91a56ff72c34 |

The full build, EXE embedding, repair generation, DPAPI-backed signing and privacy audit passed. An independent read-only audit streamed all 20,385 manifest files and checked exact ZIP inventory, sizes/hashes, EXE footer and complete payload, both update/repair signatures and the exact 24-entry repair delta. Current broker IL/resources and maintained renderer transformations match the packages. Privacy reports no unexpected matches or private paths; two explicit pinned-runtime literal exceptions are recorded. Historical candidate7 production repair from exact unmodified extracted 1.1.6 passed. Candidate8 repeated actual production source verification and repair from byte-exact unmodified extracted 1.1.6, then passed all 20,385 final hashes and exact target inventory; rollback remains retained. Evidence: work/verify-repair8.log and work/release119-candidate8/evidence/repair-final-verification.json.

Candidate8 full ZIP and EXE independently passed complete inventories, hashes and embedded-payload/footer verification. Its maintained controller matches current source exactly. A compiled bridge test passes with SystemDrive absent and with a normal environment, and confirms synthetic credentials do not reach PowerShell. All three Windows worker tests, 17 simulated update-controller scenarios, the complete 23-report CLI protocol suite, and all 12 startup tests with the actual bundled runtime pass. Initial repair packaging hit disk-full; its partial output is retained. Repair resumed with 19 payload hardlinks only after complete size/hash equality to the matching overlay or final manifest, keeping production metadata, signing and ZIP generation unchanged. Earlier failed invocations remain failures.

## Verification scope

- Broker: 99 tests passed; provider: 14 passed when invoked separately. An attempted combined provider invocation had an import error and is not a passing aggregate. Packaging/repair suite: 73 passed; full builder: 12 passed.
- Final7 startup: all 12 tests passed with the actual bundled native runtime and no skip, including missing-SystemDrive normalization. Two direct-start tests passed using actual Windows PowerShell 5.1/code-page-437 output and real synthetic Windows shortcuts. Logs: work/startup-final7-isolated.log and work/direct-final7.log. Earlier final7 attempts used a wrong runtime argument or hit plugin marketplace clone timeouts; they are retained failures. The HTTP/SSE fixture disables unrelated plugin discovery; production configuration is unchanged.
- Historical pre-candidate8 checks passed: updater 99 assertions, native bridge 31 checks and script reopen 56 assertions. Candidate8 bridge/controller changes have the separate final tests above. Actual candidate4 Unicode bundle/profile launch used the canonical profile argument; current forwarding reopened that same native instance. Two empty-profile 1.1.9 packaged-app captures are in docs/screenshots.
- Candidate3 native checks covered image bytes and per-request authorization, compaction/context ownership, successive 95/190 successful turns, ten simultaneous child requests, and retained 1.1.6/1.1.8 history continuation. Its unchanged broker/runtime and relevant renderer components are independently bound to the final artifacts. Candidate8 bridge/controller changes have the separate final tests above. These are local synthetic-provider or actual packaged-runtime results, not live-provider success.
- Actual old118-to-candidate3 update verified animated verifying/ready states, a real replacement executable, the same explicit profile path, byte-identical seeded history/counter files and retained SQLite thread count. Candidate6 replacement exposed the Windows cache defect described above. Final7 actual replacement passed with the same profile, byte-identical seeded session/counter files, retained SQLite thread count, observed native window and exact 20,385-file installed inventory. Evidence: work/u119final candidate7 observations and work/verify-final7-replacement119.log. Final8 also passed actual replacement with process 17356 and its native window observed on the hidden test desktop, the same explicit profile, byte-identical seeded session/counter files, retained SQLite thread count, animated verifying/complete-ready states, and all 20,385 installed hashes with no additional files. Evidence: work/verify-final8-replacement119.log and work/u119final/final-replacement-verification.json. The fixture uses local metadata, exact final ZIP transport via NTFS hardlink and an old-renderer CDP argument. Final target bytes, signatures, inventories, owner binding and final-quit acknowledgement remain production checks. The seeded chat was not opened in the GUI; no all-profile-byte identity is claimed. Disk-full attempts and retained prior targets remain evidence; no fixture failure is relabeled a pass.
- The last code graph rebuild passed with 1,514 nodes, 3,765 edges and 78 communities.

## Regression campaign

Campaign cube-gpt-regression-1.1.8-to-1.1.9-2026-12-16 freezes published 1.1.7 e1e05b8865584d5ae7b31bb1ccf7ca64c1f46fbd to published 1.1.8 920aa55793ec4d3fa1e6f804828d853f1a6a7725. Fresh read-only preparation a003 and hunt a004 are sealed and accepted; all 55 changed paths were reviewed. Exact blob exports, patch/messages and target guidance are retained.

Reporting a006 is sealed and accepted, seal 829442d6741f0878ea93636d2da3c23b4088cff7de1b840f55f1b8fe7e578d0b. It reports zero confirmed regressions, five UNRESOLVED candidates, INCOMPLETE coverage and pending human review. No candidate has independent paired reproduction, replay and adjudication. The arbitrary-container lead is source-identical and strongly indicates a pre-existing bug. Root fixes/runtime checks do not establish frozen S0/S1 proof. Reserved a005 was never dispatched. Do not rewrite sealed evidence. A complete 852-file byte-identical campaign copy is in task workspace outputs/cube-gpt-regression-1.1.8-to-1.1.9.

## Publication and exact limits

Candidate8 actual repair and replacement/profile/inventory verification passed. Commit/tag the reviewed source and publish only the four matching final assets to CubeixRop/Cubes-ChatGPT and compatibility feed CubeixRop/chatgpt-company-releases. Preserve all older releases and the compatibility signing/trust identity. Use task workspace work/release119-notes.md for both descriptions: it includes consent/catalog setup, tagged picture-guide links and the final hashes. The generic signed/release-metadata.json description is stale and must not be published.

After publication, stream and hash all eight public assets anonymously using work/verify_public119.py. Execute the exact released 1.1.6/1.1.7/1.1.8/final1.1.9 discovery checks prepared by work/prepare_discovery119.py, and confirm README/tagged picture links. A tag, draft, uploaded file or local package does not prove public publication.

Current live Astra entitlement, image permission, real provider capacity rejection and multi-provider interoperability remain unverified. The user handoff expressly permits exact documented limits without claiming success. No exposed pasted credential was used. Keep secrets out of source, logs and artifacts. Existing local publisher authentication is used only for the authorized publication.

The historical 1.1.8 handoff follows; it does not prove new release bytes.

# Cube-GPT 1.1.8 handoff

Updated December 16, 2026. **1.1.8 is published and public on both feeds.** The immutable canonical source tag `v1.1.8` resolves to `920aa55793ec4d3fa1e6f804828d853f1a6a7725`. The implementation branch is `release/1.1.8-model-picker-direct-app`; the publication follow-up branch is `release/1.1.8-copy-verified-assets`. Follow-up documentation does not change the released artifacts or move the tag. Recheck current Git and GitHub state on the next run.

- Canonical release: [CubeixRop/Cubes-ChatGPT v1.1.8](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.1.8), ID `482108989`, published December 14, 2026 at 19:39:54 UTC.
- Compatibility feed: [CubeixRop/chatgpt-company-releases v1.1.8](https://github.com/CubeixRop/chatgpt-company-releases/releases/tag/v1.1.8), ID `481974439`, published December 14, 2026 at 19:19:32 UTC. Its release-only target is `bc5ba17d4710ccb678bf2a7b94bd815ae5699605`.
- Both releases are non-draft, non-prerelease and latest. Each contains exactly the full ZIP, Windows EXE, repair ZIP and signed update JSON listed below. Older 1.1.5, 1.1.6 and 1.1.7 releases remain public.

## Changes

- The native picker offers 6.3 Astra and 6.1 Sol for the managed Xingchi connection without requiring a key at startup. Astra has a sixth power setting, Persistent. The app stores the selected effort, and lower levels turn it off. Custom catalogs, provider bindings, optional Full Access, and the 95-turn cadence remain supported.
- Direct ChatGPT.exe startup initializes the isolated profile and key manager. The manager uses the host font and theme. The signed package contains the integrated CLI, broker, native runtime 0.177.4, and both patched archives. See [the setup guide](../README.md#set-up-astra-and-your-api-key).
- For unknown encrypted context the user can review the code, identify the original key and explicitly confirm or withdraw that declaration. Queued requests recheck ownership and key revision. An observed binding takes priority. No context is silently discarded. Gateway errors distinguish 502, 503 and 504 and leave uncertain retries to the user.

## Verified package

The full builder pins public 1.1.6 ZIP `8874a89202d2e2503b8cd813e2baae20b66e7691fde8a62d2bd7d7119372d8e7`. The published 1.1.7 ZIP used for migration was `aefc42d33adc2a0353eab5c02c7065bfc08d17b57eb91055333849abfee39cff`. Keep all prior releases. The update identity remains CubeixRop/chatgpt-company-releases.

| File | SHA-256 |
| --- | --- |
| ChatGPT-Company-1.1.8-win-x64.zip | `01a97e4da4c945aae514033515319c67e2766659f3fe0bbfa307d690fb2ce096` |
| Cube-GPT-1.1.8-win-x64.exe | `09dfc66e0b3a89bb35e64d74e4cca7ade9efd543c96562b8a1af261afb25f9fc` |
| Cube-GPT-1.1.8-repair.zip | `eaf3ba316b678b804b911a99da3a7031deae204664353de964a61554820ad44e` |
| company-update.json | `275b688ad2998310c8db71d6e111161b70b32cd00b23b922231866498829583a` |
| PACKAGE-MANIFEST.json | `4cce21aaf131d3e853087b8dc6262788e7b824716964d55752a4adf9bd888ba2` |

The final local verification directory is named `publish`, outside Git, under the retained `Cube-GPT-1.1.8-final` build. Keep private fixtures, logs and build outputs outside the repository.

- `audit-result.json` covers 20,385 installed files, the EXE payload, 19 repair payload entries, the update and repair signatures, and bounded credential and profile checks. Vendor string matches were traced to unchanged baseline files and two exact signed runtime binaries. The installer and patched desktop executable do not have valid Authenticode signatures.
- `bundle-result.json` records extraction, verification and reuse via the EXE's actual BundleStore. Direct launch from that extracted bundle showed 6.3 Astra Persistent and a working neutral key editor. The five README captures use a synthetic empty profile. The installer entry point and shortcut creation were not run against a separate Windows account.
- `repair-apply.log` records a successful 1.1.6 repair with rollback backup. The installed manifest matched. `restart/restart-transition-observations.json` and the actual replacement process verified a 1.1.7 to 1.1.8 restart. A local download fixture supplied the signed release. The animated ring used the app font and completed when ready. The same chat reopened. Session, index and counter hashes matched. Only the app integration paths and temporary pipe changed in the settings.
- `history6` and `history7` contain passing native history continuations for both source versions. `native/native-compaction-result.json` confirms Astra selection and its distinct key, Persistent activation and deactivation, context retention, explicit gateway retry and no automatic replay. Identical broker, CLI and engine hashes passed native compaction checks at 95 and 190 turns and a separate chat. These checks used local provider fixtures.
- Broker suite 80, startup suite 11 including the native runtime, packaging suite 71 and publisher suite 96 passed. The browser harness checked the model menu and dark-mode actions. Regression investigation reproduced the queued ownership race and the button contrast issue. A separate independent replay and adjudication campaign was not completed.

## Provider and publication checks

The anonymous public download check is complete. `public-delivery-0.json` and `public-delivery-1.json`, produced by `verify-downloads.py` in the external verification directory, each record complete reads and matching byte lengths and SHA-256 hashes for all four release assets and the latest-release manifest. The verifier sends no authorization header, restricts redirects to approved HTTPS GitHub asset hosts, and checks that both public release pages and latest links resolve to v1.1.8 with the setup instructions. Current GitHub asset sizes and digests were independently rechecked on December 16 and match the table. Local retained package hashes also match.

`discovery-current-116.log`, `discovery-current-117.log` and `discovery-current-118.log` record current live release discovery through the actual pinned updater scripts: 1.1.6 and 1.1.7 accept the signed 1.1.8 target; 1.1.8 recognizes the same target without offering a spurious newer version. The compatibility trust identity and public key remain unchanged. These are discovery checks; the separate local-fixture restart test above proves actual replacement and history retention.

`public-guide-main.json` and `public-guide-v1.1.8.json` record anonymous matching downloads of the README, AGENTS.md and all five new real-app screenshots. Both public release descriptions contain the short API-key setup tutorial and link to the tagged picture guide. Guide files are absent from the release assets.

The temporary asset-transfer workflow completed successfully in [run 49374377783](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/49374377783), source `eb3d39c8debd945a98cf66a5bf221f3b0844b21a`. It verified and copied only the missing matching assets into the pinned canonical draft; publication was a separate action. The temporary workflow is removed from the final tree. The planned second cloud download verifier was unnecessary because both full local anonymous verification jobs completed successfully.

Live Astra entitlement depends on the account. The earlier Xingchi test did not encounter a real concurrency rejection, and both designated image checks reported missing permission. Live Astra access, image creation permission and actual provider concurrency fallback remain unverified; the release notes state those limits. The separate independent regression replay/adjudication campaign was not completed. Do not turn local fixtures or reproduced candidates into claims of live or independently confirmed success.

## Storage cleanup and next run

The recorded cleanup removed 43 specifically identified generated test files and duplicate archives/runtimes, totaling 22,282,439,581 bytes. It retained the final release artifacts and verification evidence. Automatic approval review rejected recursive deletion of six additional extracted test installations; those directories were not deleted by that action. Do not retry or bypass the rejection as part of a routine next run.

The former release117 checkout points to a removed parent Git repository under Downloads. Use the attached release118delivery checkout backed by the stable bare repository outside Downloads. Confirm its actual root and common directory with `git rev-parse --show-toplevel --git-common-dir` before doing Git work. Do not recreate the release tag or rebuild/upload unchanged packages just to resume.

No publication action remains for 1.1.8 after this verification. New work should start with the user's next request, current branch state and these disclosed verification limits.

## 1.1.9 audit continuation (December 17, 2026)

- Current worktree: release/1.1.9-parallel-agents, HEAD c622c1b; source edits remain uncommitted.
- Offline checks: broker suite 98 passed before the final container-ID fix; focused arbitrary-container ownership test passed after it. Startup suite 11 passed (one bundled-runtime test skipped without COMPANY_RUNTIME_UNDER_TEST), UI bridge 23 passed, update controller 17 passed, parallel-agent config 5 passed, packaging/repair suite 73 passed after correcting the stale fixture to pass target_version=1.1.8, and headless DOM integration passed with Edge.
- Regression fix: broker/CompanyBroker.cs now records any nonempty tools[].container identifier instead of assuming a cntr_ prefix; broker/test_broker.py covers container_fallback_fixture across restart and fallback ownership.
- Remaining gates: independent reproduction/replay/adjudication records are incomplete; live-provider and packaged-runtime checks remain unverified; no 1.1.9 artifacts, signatures, or public release have been produced in this continuation.

## Portable preview on portable-shared-core
Based on e2d0ec0 (v1.1.9). New portable/ client and CI, no release version assigned. See portable/README.md for setup, test commands and limitations. Check Actions and run real device and cache validation before distribution.

## 1.2.0 bug-fix build
The portable-shared-core branch targets 1.2.0 for Windows and Android. Includes stream buffering, chunk tracking and Android setup fixes. Check Actions on the versioned commit for both artifacts. Live cache validation needs fresh local credentials. No publication implied.

## On-demand tools for 1.2.0 (portable-shared-core, c4f86df)

- Desktop and Android share a fixed dispatcher and per-turn menu. The app reads local allowlisted routing hints beside the history database; only matched Streamable HTTP MCP services are initialized. Android can import or remove the optional JSON file. See `portable/README.md` for the schema and limits.
- Local Windows GNU tests linked with Rust's bundled LLD passed for the shared library and `pc` feature (5 passed each). The loopback test recorded zero MCP requests on ordinary chat or to the unmatched service, one initialization, two list pages and one call. A subsequent selection succeeded offline. The static prefix measured 1,073 tokens; the long two-request fixture used 2,180 + 1,799 input tokens.
- Historical baseline only: e315894, Actions 52268623319 passed Windows, benchmark and Android jobs including v2 APK signature verification. For the new code verify Actions 52271888935 and both 1.2.0 artifacts. Live cache evidence still requires fresh local provider credentials and the opt-in `live_cache` test; physical Android testing is outstanding. No public release.

## Portable 1.2.0 release preparation (portable-shared-core, after 554cf8b)

The Windows app now waits for explicit connection with blank, masked key fields; Android disables saved credential field state and clears the fields on successful connection. The Windows sign-in regression test passed locally with synthetic values. Builds do not need API credentials. The workflow prepares an unsigned release APK separately from the debug APK; see `portable/README.md` for offline signing. The intended distribution file is `Cube-GPT-1.2.0-android-arm64.apk`. Verify the release certificate, install and upgrade on an ARM64 device, finish the privacy and live checks with temporary test credentials and verify release assets before changing the public download guide. The prior run 52271888935 contains the older desktop startup and a debug APK only.

## Android signing identity - portable-shared-core after 6335b4f

A persistent Android release identity now exists for `dev.cube.portable`. The private keystore and its Windows user-protected password stay outside the repository on the publisher machine. `portable/sign-android.ps1` pins the public certificate SHA-256, supports the local Windows password file and rejects debug builds. The local challenge/verification and temporary encrypted recovery round-trip passed; the temporary copy was removed. Make a separate owner-controlled encrypted backup with the local `Backup-AndroidKey.ps1` before migrating machines. Never replace the identity for an app update. See `portable/README.md` for the signing invocation. This is separate from Windows update signing and end-user provider credentials.
