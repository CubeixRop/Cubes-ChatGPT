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
