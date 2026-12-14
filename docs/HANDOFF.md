# Cube-GPT 1.1.8 handoff

Updated December 14, 2026. The source branch is `release/1.1.8-model-picker-direct-app`, starting at `16705b33ce04f919cdd33a4263c732c15efe664a`. For the final source pin use the commit at `v1.1.8` in CubeixRop/Cubes-ChatGPT once it exists. Confirm both repositories' live release status through GitHub. A tag or a local build alone does not prove publication.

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

The final local verification directory is named `publish`, outside Git. Keep private fixtures, logs and build outputs outside the repository.

- `audit-result.json` covers 20,385 installed files, the EXE payload, 19 repair payload entries, the update and repair signatures, and bounded credential and profile checks. Vendor string matches were traced to unchanged baseline files and two exact signed runtime binaries. The installer and patched desktop executable do not have valid Authenticode signatures.
- `bundle-result.json` records extraction, verification and reuse via the EXE's actual BundleStore. Direct launch from that extracted bundle showed 6.3 Astra Persistent and a working neutral key editor. The five README captures use a synthetic empty profile. The installer entry point and shortcut creation were not run against a separate Windows account.
- `repair-apply.log` records a successful 1.1.6 repair with rollback backup. The installed manifest matched. `restart/restart-transition-observations.json` and the actual replacement process verified a 1.1.7 to 1.1.8 restart. A local download fixture supplied the signed release. The animated ring used the app font and completed when ready. The same chat reopened. Session, index and counter hashes matched. Only the app integration paths and temporary pipe changed in the settings.
- `history6` and `history7` contain passing native history continuations for both source versions. `native/native-compaction-result.json` confirms Astra selection and its distinct key, Persistent activation and deactivation, context retention, explicit gateway retry and no automatic replay. Identical broker, CLI and engine hashes passed native compaction checks at 95 and 190 turns and a separate chat. These checks used local provider fixtures.
- Broker suite 80, startup suite 11 including the native runtime, packaging suite 71 and publisher suite 96 passed. The browser harness checked the model menu and dark-mode actions. Regression investigation reproduced the queued ownership race and the button contrast issue. A separate independent replay and adjudication campaign was not completed.

## Provider and publication checks

Live Astra entitlement depends on the account. The earlier Xingchi test did not encounter a real concurrency rejection, and both designated image checks reported missing permission. Do not represent synthetic coverage as live success. Public delivery requires matching hashes for all four downloads on both feeds. Verify the public pages, actual bytes and latest-release links after publishing. Keep the picture tutorial in Git and use a short setup guide in the release notes.
