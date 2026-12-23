Cube-GPT 1.1.9 for Windows

Download and setup guide:
https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.1.9
https://github.com/CubeixRop/Cubes-ChatGPT/blob/v1.1.9/README.md

FIRST LAUNCH

Open app/ChatGPT.exe from this extracted folder, or use the one-app EXE to
prepare the included application and runtime. The app initializes its company
profile and key manager. Existing conversations and provider settings stay in
their company profile. The desktop shortcut opens the app directly.

API KEYS AND MODELS

1. Open Manage API keys, then Add API key. The setup button is also available
   before a model has been selected.
2. Enter a name and key. Review the destinations and explicitly consent to
   detection. The entered key is sent to all three model catalogs:
   https://api.xingchiapi.com/v1/models
   https://jarvisai.to/v1/models
   https://sub.omniai.cc/v1/models
3. Add the key. It is saved only after one provider accepts it and the other
   two definitively reject it. An ambiguous result, timeout, malformed catalog,
   or storage failure leaves saved credentials unchanged.
4. Reopen the app to refresh its native model picker. Managed models come from
   saved-key catalogs. Model-list access does not establish execution or image
   permission. Example configuration model names do not add catalog entries.
5. Select a returned model and set its enabled Primary and ordered Fallback
   keys. New models initially use keys that list them. Existing assignments
   and explicit removals are preserved.

Each key retains its detected provider. Replacing a key requires the same
provider; add another provider as a separate key. Renaming and replacement
affect every model using that key. Removing a model assignment keeps the key.
Deleting a saved key removes its assignments and does not revoke it at the
provider. Keys are encrypted for the current Windows user and shown masked.
Closing Add/Replace clears its entered text. Custom profiles retain their
existing endpoint and single-provider setup.

FALLBACK AND PARALLEL REQUESTS

Automatic fallback requires a recognized capacity rejection clearly before
execution. Cross-provider fallback also requires a portable request. The
model and request bytes are preserved within one recovery deadline. Unknown
request structures, encrypted context, hosted references, remote objects,
images, and compaction stay with their required provider or credential.

Use Fallbacks for parallel requests distributes separate eligible generations
across enabled keys on the selected provider by current usage. It requires
Automatic fallback. Keys on one account can share limits. Managed profiles
allow up to ten child agents; existing explicit limits and roles are preserved.
The model decides when to delegate.

Accepted work, cancellations, uncertain network failures, and ambiguous server
errors are never automatically replayed. Review completed tool actions before
an explicit retry. Provider-specific capacity adapters require verified evidence.

CONVERSATIONS, IMAGES AND ACCESS

Known remote objects and encrypted context stay bound to their creating key
revision, including after restart. An unavailable or replaced owner produces
an explicit error. Context is not silently removed. The manager can record a
user declaration of the original key for unknown legacy encrypted context
using its review code. That declaration is not provider verification.

Image creation requires provider and model permission and can consume separate
credits. Local compatible fixtures exercise the bundled runtime; they do not
establish live entitlement or actual provider capacity behavior. The release
description records the current verification limits.

Standard access and Full access remain optional local tool settings. Use
Cube-GPT Access Settings to review them. Full access grants no provider rights.

COMPACTION AND UPDATES

Each chat requests compaction after 95 completed successful user turns, then
190, 285, and later multiples. Counts persist across restarts. Retries, key
changes, failed turns, and interrupted turns do not add successful turns or
reset the schedule. Keep essential project details in files.

The app checks for signed updates and shows progress before verification and
automatic restart. The compatibility signing identity remains
CubeixRop/chatgpt-company-releases. The repair ZIP supports versions listed
in its signed metadata and keeps a rollback backup. Keep this folder intact.

The Windows EXE is not Authenticode signed. This distribution includes no
personal conversation profile, saved API keys, or publisher credentials.
