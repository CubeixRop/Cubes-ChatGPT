# Cube-GPT

For development and update work, start with [AGENTS.md](AGENTS.md), the [repository map](docs/REPO_MAP.md), and the [current handoff](docs/HANDOFF.md). The guidance distinguishes the published source from the working release branch and requires read-only mapping subagents.

Cube-GPT is a Windows company distribution with an in-app API key manager, a shared request manager, signed app updates, and automatic context compaction every 95 completed turns per chat. Each colleague supplies their own provider credential. The distribution contains no copied chats or saved credentials.

[Download Cube-GPT 1.1.8 for Windows](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.1.8). The app includes its CLI and checks for signed updates automatically.

## First launch

1. Download the one-app **Cube-GPT Windows x64 EXE** from the release page. Open it to prepare the bundled app and runtime; manual ZIP extraction is unnecessary.
2. Cube-GPT opens without asking for an API key. Select a model, open its menu, and choose **Manage API keys… → Add API key**. A new installation uses **Xingchi** at `https://api.xingchiapi.com/v1`; add a Xingchi credential in that panel. Upgrades preserve custom provider endpoints. The exact affected 1.1.6 company defaults are corrected to Xingchi before key-library migration, as described below. Use a credential issued for the endpoint shown in the key manager.
3. After setup, the **Cube-GPT** desktop shortcut opens ChatGPT.exe directly; the app prepares its existing company profile and key manager itself. Existing managed installations migrate their saved credential to **Primary key** without asking for it again.
4. Choose **New chat**, select a model, and send a message. Use models and tools allowed by your provider credential.

The EXE includes the app and runtime, so preparing it needs several GiB of free disk space. Supporting files are prepared under `%LOCALAPPDATA%\Cube-GPT`; the company profile remains separate. The Windows launcher is not Authenticode signed and may show an unknown-publisher warning.


For an extracted full ZIP, open app/ChatGPT.exe directly. This startup path initializes the company profile and local API key manager without a separate launcher. The one-app EXE remains the initial setup option.

## Set up Astra and your API key

**1. Open the model menu.** Click the current model beside the message box. Click the model name inside that menu and select **6.3 Astra**. You can do this before adding a key.

![Composer button showing 6.3 Astra Persistent](docs/screenshots/1.1.8-astra-trigger.png)

![Select 6.3 Astra or 6.1 Sol in the model list](docs/screenshots/1.1.8-astra-select.png)

**2. Choose your power setting.** For **Persistent**, move the slider all the way right to position six. The app remembers your choice when you reopen it. Move the slider left to turn Persistent off. Sol keeps its five settings.

![6.3 Astra with Persistent selected at the far right of the slider](docs/screenshots/1.1.8-astra-persistent.png)

**3. Choose Manage API keys…** Verify that the panel names the model you chose. If you already saved a key, use **Assign to this model** and **Make Primary**. Otherwise choose **Add API key**.

![Astra key manager with Add API key on the right](docs/screenshots/1.1.8-panel-astra.png)

**4. Save and test.** Enter a name and the key issued for the endpoint shown in the dialog. Use the eye to check your entry privately. Choose **Add key**, confirm your Primary is enabled, close the panel and send a short message. The default connection uses Xingchi. Your provider account must have access to the model.

![Empty name and API key fields, Show button, endpoint, and Add key button](docs/screenshots/1.1.8-add-key-real.png)

## Manage API keys from the model menu

Click the model label in the composer, such as **6.1 Sol Ultra**. Its **API keys** section shows the enabled-key count, Primary name, **Automatic fallback**, and **Manage API keys…**. Open that panel inside Cube-GPT while using the app. On the default Xingchi connection, you can choose **6.3 Astra** or **6.1 Sol** before adding your first key. The app keeps your current model when you upgrade.

To use **6.3 Astra**, select it in the model menu. Reopen the menu and choose **Manage API keys**. If your key is already saved, choose **Assign to this model** and **Make Primary**, then check that it is on. Otherwise use **Add API key**. The app sends gpt-6.3-astra to the configured provider. A listed choice still requires model access on your provider account. Custom catalogs keep their own model lists.

The panel title is **API keys for [model]**. Its columns are **Name**, **Masked API key**, **Enabled**, **Priority**, **Status**, and **Actions**. The local credential library is shared; assignments and priorities are separate for each model and apply across chats using that model.

| Action | Effect |
| --- | --- |
| Add API key | Save a named credential and assign it to this model. The first key of a new library becomes Primary; later keys are Fallbacks. |
| Assign to this model | Reuse a saved credential without pasting it again. |
| Enabled | Allow or stop new allocations for this model. An accepted answer finishes on its allocated credential. |
| Make Primary | Choose the credential tried first for this model. |
| Move up / Move down | Set the order of Fallback 1, Fallback 2, and later Fallbacks. |
| Rename | Change the saved name wherever this credential is assigned. |
| Replace credential | Replace the saved credential for every model that references it. Review the affected models before confirming. |
| Remove from this model | Remove only this assignment; keep the credential and other assignments. |
| Delete saved key | Remove the local saved credential and all assignments after showing affected models. This does not revoke it at the provider. |

Disabling, removing, or deleting the Primary does not promote a Fallback. A model may have no Primary during configuration. Changes affect future allocations without interrupting accepted work. Saved credentials are shown as masked suffixes; the list never returns their stored plaintext values. In Add API key and Replace key, use the eye button marked Show or Hide to control visibility while typing. Each new entry starts hidden; closing it clears the entered value.

**Check models** tests model-list access for a saved credential. Listing models establishes neither permission to run every model nor permission to generate images or use every tool. Status labels include **Ready**, **In use**, **Cooling down**, **Off**, **Needs attention**, and **Unavailable for this model**.

## Primary and Fallback behavior

**Automatic fallback** defaults to **On** after migration and can be changed per model. The manager prefers an enabled, eligible Primary. When a supported structured capacity error explicitly rejects a request before execution, it observes the relevant cooldown and tries enabled Fallbacks in order. A brief status identifies the switch, for example **Primary is busy. Using Fallback 1.** Future requests prefer Primary when it becomes eligible again.

With Automatic fallback **On**, enabled Fallbacks can serve requests when the user explicitly disables or removes the Primary, or has not assigned one. With it **Off**, only the enabled Primary can be selected; an absent or disabled Primary shows **Choose or enable a Primary key.**

Multiple credentials may share an account, project, model, or upstream-provider limit. More keys do not guarantee more capacity. Xingchi capacity codes can describe a user or upstream account limit, so this release applies a conservative endpoint-wide cooldown instead of assuming independent capacity. It honors `Retry-After` and never retries early to fit inside the deadline.

Capacity recovery has one **60-second** deadline for a logical provider request, including all attempts and waiting. The panel shows waiting work and **Cancel**. Cancellation removes queued work and prevents further attempts. Once execution is accepted, that deadline stops applying and the answer can finish normally. At the deadline, automatic attempts stop and persistent **Retry**, **Manage API keys…**, and **Cancel** controls appear. The pending request retains the message and attachments while the app connection remains open. Retry explicitly starts a new 60-second recovery period for that request; it does not replay the whole chat turn. Closing or canceling the request ends that pending recovery.

Authentication, exhausted credit, billing, model permissions, policy refusals, unknown HTTP 429 errors, and ambiguous network failures do not cause automatic rotation. An invalid Primary needs replacement, a different chosen Primary, or explicit disabling with Automatic fallback On. Partial output, accepted tool calls, and possibly completed operations are never automatically replayed on another key. Check the result before explicitly retrying an operation with side effects.

Provider gateway and server failures have distinct messages in 1.1.8: **gateway failed (502)**, **temporarily unavailable (503)**, and **gateway timed out (504)**. Their execution status is unknown, so check completed tool actions before retrying the failed message. These failures keep the saved key enabled and do not trigger automatic fallback, compaction, or a replay of the whole turn. The app hides raw provider diagnostics and the internal localhost URL from these error messages. Repeated failures require checking the provider's service availability.

## Conversations, attachments, and transport

The same model, reasoning setting, instructions, tools, local history, summaries, and compatible attachments stay with the provider request. The manager does not change providers or silently downgrade a model.

Provider-stored responses and uploaded files may belong to a credential, project, or account. Known remote IDs stay bound to their creating credential revision. Older unknown IDs are conservatively bound to the initial credential that uses them. If a Fallback cannot safely use required remote state, Cube-GPT reports the limitation and does not omit context. Replacing or deleting the owner credential may require a new conversation or uploading the relevant file again with a compatible credential. Retain original files when needed.

Readable local history can follow permitted capacity fallback. Encrypted reasoning and compaction context stays bound to its creating credential; cross-account portability has not been verified. Unknown legacy encrypted context, conflicting owners, or a replaced or deleted owner produces an explicit error before sending the request. Cube-GPT does not omit that context or move it to another key. Keep the original credential available, or explicitly start a new chat with readable context you choose.

For an older conversation with unverified encrypted context, 1.1.8 shows a short review code. Open **Manage API keys**, find that code, choose the original credential, and confirm only if you recognize it. This creates a user-declared binding; it does not verify ownership with the provider. Retry the original message yourself. The manager lets you remove that declaration while retaining any ownership actually observed in provider responses. Replacing the selected key clears the confirmation and requires another review. No context is discarded during this process.

The bundled runtime uses authenticated HTTP and streaming SSE through the local manager. Provider WebSocket transport is disabled for this release. The manager listens only on `127.0.0.1`, requires a private per-session capability, rejects browser-origin requests, and does not follow provider redirects. Profiles with unmanaged inline provider authorization retain their configuration; the managed key panel is unavailable until they use the supported managed credential configuration.

An explicitly configured model catalog remains the source of native model choices, including its existing query parameters. **Check models** continues to check the provider's standard model-list endpoint. A catalog failure does not establish a generation credential or model-permission failure. The native runtime retains control of the profile's stream idle timeout; the local manager does not impose a shorter ten-minute read limit.

## Images, access, and compaction

Ask **Create an image of a blue cube on a desk.** Image creation is enabled in company configuration, but the provider, model, and credential must support the tool. Image operations may consume separate credits. A model-list check does not verify image permissions. During 1.1.7 verification, both designated Xingchi credentials returned **Image generation is not enabled for this group**. A compatible local provider fixture completed the actual bundled app-server's native image operation, but live image creation remains blocked by provider permission. See the [image verification evidence](docs/1.1.7-image-verification.md).

To change local tool access, close Cube-GPT and open **Cube-GPT Access Settings** from the desktop. Choose **Standard access** or **Full access**, review the description, and save. Full access allows local tools broader access to files and commands under your Windows account. It does not grant provider model or image permissions.

Each chat requests compaction after its 95th, 190th, 285th, and later completed user turns. Retries and credential changes do not count as extra completed turns or reset that schedule. Failed and interrupted turns do not increase it. Counts persist across restarts. Compaction runs at an idle boundary and summarizes older context, so keep essential details in files or instructions. An additional observed model-response budget and explicit provider turn-limit repair can request earlier compaction; see the [compaction implementation](publisher/compaction/README.md) for boundaries and limitations.

## Automatic updates and repair

Cube-GPT 1.1.8 checks for signed app updates on launch and immediately when the app opens, then checks again 60 seconds after the previous background check finishes. A recent check no longer suppresses discovery for six hours. Detection still depends on GitHub making the release available and the connection succeeding.

A header notice uses the app's font and an animated circular loader while checking, downloading, and verifying an update. It says that Cube-GPT will restart automatically. The circle becomes complete only when the matching signed package has passed verification. After a brief ready indication, Cube-GPT closes and relaunches automatically with the same company profile. Save ongoing work when the update warning appears: an automatic restart can interrupt an active answer or local tool operation. Downloads are staged separately from the running app. A failed or rejected update leaves the current app running.

App updates include the matching native app, UI integration, request manager, and existing bundled CLI. There is no separate CLI product or installation step. The single-file bootstrapper itself is updated by downloading a newer EXE; it does not replace itself automatically.

Download the 1.1.8 EXE to get the direct app startup flow without a credential dialog. If you retain a 1.1.6 EXE after an app update, its old Change API key action updates the original migrated saved key for every model using it, while keeping your assignments and On/Off settings. A deleted key is not restored, and a credential already saved under another entry is not duplicated; follow the app's notice and use **Manage API keys** to choose the intended key. An unchanged old credential file cannot undo a replacement made inside the app.

The older 1.1.6 updater keeps its original schedule until it receives 1.1.8. To check immediately from an extracted 1.1.6 installation, close the app and run `CHECK-FOR-UPDATES.cmd`, or download the new EXE. New background update behavior starts after the 1.1.8 app is installed.

This build targets **1.1.8** and supersedes earlier 1.1.7 and 1.1.7.5 plans. The signed updater compares versions numerically, and the 1.1.6 three-part updater can receive 1.1.8. Use the published EXE or full ZIP if automatic delivery is unavailable.

**Repair the 1.1.6 OpenAI-provider bug:** that version shipped an OpenAI endpoint and a helper that could turn Xingchi settings back into OpenAI. The 1.1.7 and 1.1.8 startup recognizes the exact released 1.1.6 managed configuration and corrects its endpoint, model catalog, and displayed provider name to Xingchi before creating the key library. It keeps the logical provider identifier used by chats, history, model settings, Full Access, and encrypted legacy credential bytes. Customized provider tables, credentials, catalogs, and model selections do not match this automatic correction. A saved credential still needs to be valid for Xingchi.

For an explicit repair, run the 1.1.8 EXE with `--repair-xingchi`, or choose `APPLY-XINGCHI-REPAIR.cmd` in the repair ZIP. From the full ZIP, run `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Start-Company.ps1 -RepairXingchiProvider`. Use the corrected 1.1.8 app; the old 1.1.6 files can restore the incorrect settings. If a profile already has a 1.1.7 or 1.1.8 library bound to OpenAI, repair stops before changing its endpoint. Use a separate Xingchi company profile and add its credentials there; existing credential and remote-object bindings are not silently changed.

| Download | Use |
| --- | --- |
| Windows EXE | The one-app entry point. It prepares supporting files and opens Cube-GPT; add credentials in the model menu. |
| Full Windows ZIP | Extract the entire package and open app/ChatGPT.exe directly. |
| 1.1.8 repair ZIP | Only for an unmodified, extracted **1.1.6 full ZIP** installation. Close it, extract the repair elsewhere, and run `APPLY-REPAIR.cmd` to select its `ChatGPT-Company` folder. |
| `company-update.json` | Signed automatic-update metadata; users do not need to open it. |

The repair verifies the complete source inventory, its signature, and final target inventory. It includes complete changed files, including UI and CLI. Modified installations, versions other than 1.1.6, and EXE-managed cache folders are unsupported repair targets; use the full 1.1.8 package. A repair inside the old EXE cache would be undone by that bootstrapper's baseline verification.

## Picture tutorial

The [picture guide](docs/Cube-GPT-Guide.html) uses isolated demonstration data and real app captures. Open pictures to zoom in. Guides stay in the repository and are not release assets.

![Open the model menu and API key manager](docs/Cube-GPT-Guide-1.png)

![Add a Primary and ordered Fallback credentials](docs/Cube-GPT-Guide-2.png)

![Change assignments and understand capacity status](docs/Cube-GPT-Guide-3.png)

![Observe capacity status, waiting, and cancellation](docs/Cube-GPT-Guide-4.png)

![Replace a credential, remove an assignment, or delete a saved key](docs/Cube-GPT-Guide-5.png)

![Choose access and understand images, updates, and compaction](docs/Cube-GPT-Guide-6.png)

![Follow the animated update circle and automatic restart](docs/Cube-GPT-Guide-7.png)

## Privacy and package integrity

Credentials are encrypted at rest with Windows DPAPI for the current Windows account. The ordinary UI receives names, assignments, masked suffixes, and nonsecret health information. Deleting a credential removes the local saved copy, not the provider credential. Software running as the same Windows user can still access DPAPI-protected data.

The launcher verifies the embedded ZIP, pinned manifest, exact inventory, and installed baseline hashes. Signed update metadata authenticates downloaded payloads. The intentional model-menu integration changes the vendor app archive and executable integrity resource while retaining archive integrity enforcement. That modification invalidates the original vendor Authenticode signature; Cube-GPT's signed package metadata covers modified files.

An EXE simplifies launching and discourages casual editing, but someone controlling the PC can extract code. No GitHub publishing token or release-signing private key belongs in the app, updater, repository, diagnostics, screenshots, or packages. Public release downloads do not require a colleague to possess a GitHub token.

Technical filenames and the existing company profile path are retained for compatibility. The bundled interface still displays ChatGPT Work. Cube-GPT is a customized company distribution, not an official OpenAI installer.
