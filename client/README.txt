CUBE-GPT
Version 1.1.6 | Windows x64 | December 10, 2026

GET STARTED
For the single-file version, double-click Cube-GPT.exe, enter your OpenAI
API key in the masked window, and continue into the app. It prepares supporting
files automatically. Later launches reuse the encrypted key for this Windows
account. Reopening Cube-GPT shows the already-running company window; it does
not change its runtime, credentials or active conversation.

For an extracted ZIP installation:
1. Download the ZIP from:
   https://github.com/CubeixRop/Cubes-ChatGPT/releases/latest
2. In the ZIP's Properties, select Unblock if Windows offers it, then Apply.
   Extract the ENTIRE ZIP to a short local path such as C:\CubeGPT.
   Follow your IT team's policy if Windows prevents running Cube-GPT scripts.
3. Open ChatGPT-Company and double-click START-CHATGPT.cmd.
   The first launch prepares a private runtime copy before the app opens.
   Allow a few minutes and about 1.2 GB of extra free local disk space.
4. Enter your own OpenAI API key at the hidden prompt on first launch.
   A GitHub token is NOT a chat API key. Do not enter one here.
   Close Cube-GPT, then use CHANGE-API-KEY.cmd to replace the saved key.
   Always start with Cube-GPT.exe or START-CHATGPT.cmd. Opening app\ChatGPT.exe directly skips
   the Cube-GPT configuration, credential setup, updates and turn compaction.

AUTOMATIC UPDATES
The launcher checks public GitHub Releases at startup, at most once
every six hours. CHECK-FOR-UPDATES.cmd checks immediately and starts the app.
The public repository is CubeixRop/Cubes-ChatGPT. The original repository
identifier remains in signed metadata and local update settings to preserve
trust, cached versions and compatibility with earlier Cube-GPT installations.
If GitHub API discovery is unavailable or rate limited, the launcher retrieves
the public signed update manifest directly and verifies the same Cube-GPT key.
New packages must have a valid signature from the pinned Cube-GPT release key
and match the signed SHA-256 checksum. No GitHub token is in this package or
required by the updater. A failed update leaves the existing version usable.
Close Cube-GPT fully before switching to a downloaded version.
An ordinary launch reopens the current company window if it is already running.
Changing the API key or forcing an update still requires closing the app first.
Updates apply at startup; they do not restart an active conversation. A full
update is about 1.2 GB and can take several minutes before the app opens.
Downloads have a 30-minute limit; slow connections can use the small repair ZIP
from the release page to update an existing extracted Cube-GPT folder manually.
Close the app first, copy the repair ZIP's ChatGPT-Company contents over the
matching extracted folder, including PACKAGE-MANIFEST.json, and retain the
existing app and primary-runtime directories. Then run START-CHATGPT.cmd.
Keep the original extracted folder and continue using its launcher/shortcut.
Downloads and prior versions live in the Cube-GPT data folder below.
This ZIP uses its own updater; it does not use the installed app's MSIX updater.

CHAT CONTEXT
After every 80 completed user turns in each chat, the Cube-GPT bridge requests
context compaction and retries at an idle boundary if the request fails.
Each chat has its own counter, preserved across restarts.
The bridge also requests compaction at the next idle boundary after 80 observed
model response usage updates, which helps tool-heavy chats. This is separate
from the 80 completed-user-turn schedule. If one long active request reaches
the provider's 100-model-turn limit, it compacts after that request stops. Send
Continue once compaction finishes; the stopped request is not replayed.
The counter stores IDs and counts, without message text. Compaction summarizes
model context and can condense older details; keep essential project facts in
files/instructions. The engine may also compact earlier to fit its token limit.

YOUR DATA AND KEYS
This release includes no copied chats, attachments, personal sessions, account
logins, cookies or API credentials. Each person supplies their own OpenAI API key.
The key is encrypted with Windows DPAPI for the local Windows account. It is
not portable to another account or PC, and is not a vault against software
running as that same user.

Chats, settings, encrypted API keys and update state are kept outside the
shared package, in the existing per-user Cube-GPT data folder. The folder location
is retained on upgrades to preserve existing chats, settings and compaction counts.
Updating or extracting another copy preserves this local data. Share the
original release ZIP, never your Cube-GPT data folder or a profile backup.

TROUBLESHOOTING
Existing managed connection settings are migrated to the OpenAI API on launch. A
protected backup preserves the previous configuration. GET /models validates the
OpenAI key when the service is available; no paid prompt is sent.
Transient stream interruptions get up to eight native retries. A persistent
OpenAI API error still requires the OpenAI account support; the app cannot
repair an upstream outage.

For the separately installed Windows app, close it completely and use
START-REPAIRED-CHATGPT.cmd in this folder. It preserves that app's own chats and
configuration and loads the same compaction bridge. Start through that shortcut
each time. The standalone small repair ZIP needs Python 3.11+ installed; this
full Cube-GPT package supplies Python in primary-runtime.

If a chat reports API_KEY_REQUIRED or HTTP 401, close this company app, run
CHANGE-API-KEY.cmd and enter a valid OpenAI API key, then start through the
launcher. Opening an API endpoint in a browser normally sends no API key and
can return 401 even when the app is configured correctly. Persistent failures
may mean the key, OpenAI account or requested model needs administrator help.

LIMITS
- Internet access, an OpenAI API key and access to the selected model are required.
  Requests use https://api.openai.com/v1 with the Responses API.
- App build 26.1201.41126; primary runtime 26.1205.12249.
- The current app configuration permits full filesystem/network access with
  on-request approvals. The separate profile is a data separation feature,
  not a Windows sandbox. Review requests before granting access.
- Analytics are disabled in the new default config. Existing local settings
  are preserved. OpenAI API requests and optional connected services use networks.
- This is a portable build with unsigned Cube-GPT launchers, not a signed
  Windows installer. Some MSIX services, URL handlers and shell integrations
  require the separately installed app. Git/SSH may need setup in its Home.
- Keep all extracted files together. Long Windows paths can prevent extraction;
  use a short folder and an extractor that supports long paths.
- The private runtime uses about 1.13 GB (1.05 GiB) in the Cube-GPT data folder,
  in addition to the extracted package and downloaded update versions. The first
  launch or a runtime update copies these files; later starts verify/repair them.
- A tiny live installed-client response succeeded during this repair. Installation
  on a second PC was not tested.
  Third-party notices remain in app\resources.

ACCESS SETTINGS
Close Cube-GPT and open the "Cube-GPT Access Settings" desktop shortcut to choose Standard or Full access.
