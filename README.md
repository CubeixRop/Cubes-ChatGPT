# Cube-GPT

## Standalone Cube GPT 1.2.4 for Android and Windows PC

| Device | Download | Illustrated tutorial |
| --- | --- | --- |
| Android 8.0+ · ARM64 | [Android 1.2.4 APK](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-android-arm64.apk) | [Connect on Android](docs/portable-1.2.4.md#android) · [Generate images](docs/portable-1.2.4.md#generate-images) · [Model effort](docs/portable-1.2.4.md#model-effort) |
| Windows PC · x64 | [Windows 1.2.4 EXE](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-windows-x64.exe) | [Connect on PC](docs/portable-1.2.4.md#windows-pc) · [Generate images](docs/portable-1.2.4.md#generate-images) |

On Android, tap **+ → Connect**. On Windows, start at sign-in. Choose **Add API key**, select **JarvisAI** or **OmniAI**, enter one key and confirm **Add API key**. Select **Load models**, pick an ID from **Model catalog** and choose **Connect**. Keys stay in memory for the session.

Install the signed APK over the previous standalone version to keep your data. The standalone EXE is **not Authenticode-signed**. [Check your download](docs/portable-1.2.4.md#verify-your-download) before opening it.

[Release notes](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4) · [SHA256SUMS.txt](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/SHA256SUMS.txt) · [Android updates](docs/portable-1.2.4.md#android-updates) · [Tools and MCP](docs/portable-1.2.2.md#on-demand-tools)

## Managed Windows app 1.1.9

Cube-GPT is a Windows company distribution with an in-app API key manager, signed updates, provider routing, and automatic context compaction every 95 completed turns per chat. Each colleague supplies their own credential. The package contains no saved credentials or copied conversations.

**Version 1.1.9** adds catalog-based provider setup and startup/update repairs. [Release downloads and verification notes](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.1.9).

**Setup tutorials:** [Managed Windows 1.1.9 with screenshots](docs/README.md#windows-119) | [Standalone Android and Windows 1.2.4](docs/portable-1.2.4.md) | [All versions](docs/README.md)

For development, read [AGENTS.md](AGENTS.md), the [repository map](docs/REPO_MAP.md), and the [handoff](docs/HANDOFF.md).

## Managed Windows first launch

1. Download the Windows x64 EXE from the release page and open it. It prepares the bundled app and runtime under `%LOCALAPPDATA%/Cube-GPT`. Allow several GiB of free disk space.
2. The app opens without a credential prompt. Use **Manage API keys...** to set up a key. On an empty managed profile, that setup button is available before any models are listed.
3. After setup, the **Cube-GPT** desktop shortcut opens the app directly. The company profile remains separate from the application files. Existing profiles and custom provider configurations are preserved.

For the full ZIP, extract the complete package and open `app/ChatGPT.exe`. The EXE and modified app executable are not Authenticode signed; Windows may display an unknown-publisher warning. Signed release metadata authenticates the package for the updater.

## 1.1.9 provider setup

Managed profiles support these Responses API endpoints:

| Provider | API base | Model catalog |
| --- | --- | --- |
| Xingchi | `https://api.xingchiapi.com/v1` | `/models` |
| JarvisAI | `https://jarvisai.to/v1` | `/models` |
| OmniAI | `https://sub.omniai.cc/v1` | `/models` |

1. Open **Manage API keys...  >  Add API key**.
2. Enter a name and key. Review all three model-list destinations. Check the explicit consent box before detection; the key is sent to each listed provider.
3. Choose **Add key**. Progress and sanitized results appear in the editor. Saving requires exactly one valid catalog and authentication rejection from the other providers. Ambiguous results, timeouts, malformed catalogs and storage failures leave saved credentials unchanged.
4. Reopen the app to refresh the native picker. Choose a model id returned by your saved keys' catalogs. Names in example configuration do not grant model access. An empty library has no prefilled managed model choices.
5. For the chosen model, select an enabled **Primary** and ordered **Fallback** keys. New model assignments initially use keys that list that model; existing assignments and explicit removals are preserved.

**Check models** refreshes a saved credential's catalog. Model-list access does not establish generation entitlement, image permission or capacity. Replacing a credential requires the same uniquely detected provider. Add another provider as a separate saved key.

Custom endpoints and custom inline authentication retain their existing configuration. They do not enter the three-provider detection flow. The managed panel is unavailable for unsupported custom authentication.

Current 1.1.9 packaged-app captures show an empty synthetic profile. No credential was entered and no provider request was submitted.

![1.1.9 empty managed key library](docs/screenshots/1.1.9-empty-manager.png)

![1.1.9 explicit provider-catalog consent with empty fields](docs/screenshots/1.1.9-provider-consent.png)

## Primary, Fallback and parallel requests

Assignments, ordering, **Automatic fallback**, and **Use Fallbacks for parallel requests** are separate for each model. Disabling or removing Primary does not promote another key. With automatic fallback off, only an enabled Primary can serve new work. With it on, enabled eligible Fallbacks can serve when Primary is absent or disabled.

Automatic capacity recovery requires a recognized rejection that clearly occurred before execution. It preserves the model and request bytes, uses ordered Fallbacks, and has one 60-second deadline for the logical request. The panel exposes waiting, **Cancel**, and an explicit **Retry** when recovery expires. Cancellation prevents further attempts; Retry starts a new recovery period for that request.

Cross-provider fallback additionally requires a positively identified portable request. Readable messages and supported local function definitions can qualify. Encrypted context, remote responses/files/containers, hosted references, compaction, image operations and unknown request structures do not cross providers. Missing or conflicting ownership fails explicitly without omitting context.

Accepted work, partial output, ambiguous network/server failures, authentication failures, billing failures and unknown rate limits are never automatically replayed. Gateway 502/503/504 responses have sanitized messages; check tool results before retrying. Capacity formats need verified provider evidence before an adapter is enabled. The current recognized adapter is the documented Xingchi format; no speculative JarvisAI or OmniAI capacity codes are enabled.

The optional parallel setting starts off and requires automatic fallback. It chooses the eligible enabled key with the fewest active requests **within the selected endpoint**, keeping assignment order for ties. Crossing endpoints still requires an eligible capacity rejection and portable request. Several credentials can share one upstream limit.

Managed profiles permit ten simultaneous child agents unless an existing explicit configuration says otherwise. The model decides when to delegate. Existing role definitions, model settings, effort settings and disabled features are preserved.

## History, ownership and transport

Remote objects and encrypted context remain bound to the credential revision that created them. Replacing or deleting that credential can require a new conversation or a new upload. Keep original files when needed. Unknown legacy encrypted context has a review code in Manage API keys; declaring an owner is a user assertion, not provider verification. Observed ownership takes priority. No context is silently removed to make fallback possible.

The native runtime uses authenticated loopback HTTP/SSE through the local manager. Provider WebSockets are disabled. The manager binds only `127.0.0.1`, requires a private session capability, rejects browser-origin requests and does not follow provider redirects. Provider authorization and endpoint-specific headers stay isolated. Native stream inactivity remains controlled by the bundled runtime.

## Images, access and compaction

Image generation is enabled in company configuration. The provider, model and credential must support it and may charge separately. A catalog entry is not proof of image permission. Actual native image creation has passed against a local synthetic provider; current live image permission, Astra entitlement and real multi-provider capacity interoperability have not been established for 1.1.9. Historical live limits are recorded in [the image verification note](docs/1.1.7-image-verification.md).

Close the app and open **Cube-GPT Access Settings** to change Standard or Full Access. Full Access broadens local file/command access under your Windows account; it does not change provider entitlements.

Each chat requests compaction after its 95th, 190th, 285th and later completed successful user turns. Failed/interrupted turns, retries and key changes do not add turns or reset the schedule. Counters persist across restart. Compaction runs at an idle boundary and summarizes older context; retain essential details in files or instructions. [Implementation boundaries](publisher/compaction/README.md) cover explicit turn-limit repair and earlier budget-triggered compaction.

## Updates and repair

The app checks for signed updates immediately, then 60 seconds after the previous background check finishes. The header notice uses the app font and an animated circular loader. The circle completes only after verification, followed by an automatic restart with the same company profile. An update can interrupt an answer or local tool; save work when the warning appears. Failed updates leave the current app running.

Downloads are staged separately and verified against signed metadata and exact inventories. Direct opening selects an already authenticated newer cached version without requiring online discovery. Startup uses an explicit profile argument so the shipped startup script can reopen the same running instance. Existing recognized company shortcuts can migrate to the verified replacement. Custom and unrelated shortcuts are preserved.

Updates include the matching native app, UI integration, broker and existing bundled CLI. There is no separate CLI installation. Download a newer EXE to update the bootstrapper itself. The 1.1.6 updater accepts the three-part 1.1.9 version; use `CHECK-FOR-UPDATES.cmd` for an immediate check, or download the full package.

| Asset | Use |
| --- | --- |
| `Cube-GPT-1.1.9-win-x64.exe` | One-app setup and direct desktop shortcut |
| `ChatGPT-Company-1.1.9-win-x64.zip` | Complete extracted installation |
| `Cube-GPT-1.1.9-repair.zip` | Upgrade only an unmodified, extracted 1.1.6 full-ZIP installation |
| `company-update.json` | Signed automatic-update metadata |

For repair, close the old app, extract the repair elsewhere, run `APPLY-REPAIR.cmd`, and select the old `ChatGPT-Company` folder. Complete source and target inventories are checked and a rollback backup is retained. Other versions, modified installations and EXE caches are unsupported repair targets; use the full package.

The exact released 1.1.6 managed OpenAI-provider mistake is corrected to Xingchi before key-library migration. Customized endpoints, credentials, catalogs and models do not match that automatic repair. For explicit repair, use the new EXE with `--repair-xingchi`, the repair package's `APPLY-XINGCHI-REPAIR.cmd`, or `Start-Company.ps1 -RepairXingchiProvider`. An existing OpenAI-bound key library is not silently rebound; use a separate Xingchi profile.

## Picture tutorial

Start with the [illustrated Windows setup](docs/README.md#windows-119) for **Manage API keys**, provider consent and model selection. The [seven earlier walkthroughs](docs/README.md#earlier-windows-controls) cover assignments, fallback and update controls.

Using the standalone EXE or APK? Follow the [1.2.0 tutorial](docs/portable-1.2.0.md). It uses separate JarvisAI and OmniAI tokens and has its own local history.

## Privacy and integrity

Saved credentials use Windows DPAPI for the current Windows account. The ordinary UI receives names, masked suffixes, assignments and sanitized status. Deleting a saved key removes its local copy and does not revoke the credential at its provider. Software running as the same Windows user can access DPAPI-protected data.

The launcher checks the embedded ZIP, pinned manifest and exact installed inventory. The maintained UI integration updates ASAR integrity enforcement and the executable's integrity resource; the original vendor Authenticode signature no longer covers the modified app. Signed package metadata covers those files. An EXE remains extractable and does not encrypt source code. Public downloads require no publisher token.

Technical filenames and the company-profile path remain for compatibility. The bundled interface still displays ChatGPT Work. Cube-GPT is a customized company distribution, not an official OpenAI installer.
