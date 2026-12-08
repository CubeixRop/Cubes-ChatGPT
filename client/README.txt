START CHATGPT COMPANY
Version 1.1.1 | Windows x64 | December 8, 2026

GET STARTED
1. Download the ZIP from:
   https://github.com/CubeixRop/chatgpt-company-releases/releases/latest
2. In the ZIP's Properties, select Unblock if Windows offers it, then Apply.
   Extract the ENTIRE ZIP to a short local path such as C:\CompanyChat.
   Follow your IT team's policy if Windows prevents running company scripts.
3. Open ChatGPT-Company and double-click START-CHATGPT.cmd.
   The first launch prepares a private runtime copy before the app opens.
   Allow a few minutes and about 1.2 GB of extra free local disk space.
4. Enter your own provider API key at the hidden prompt on first launch.
   A GitHub token is NOT a chat API key. Do not enter one here.
   Close this company app, then use CHANGE-API-KEY.cmd to replace the saved key.
   Always start with START-CHATGPT.cmd. Opening app\ChatGPT.exe directly skips
   the company configuration, credential setup, updates and turn compaction.

AUTOMATIC UPDATES
The launcher checks public GitHub Releases at startup, at most once
every six hours. CHECK-FOR-UPDATES.cmd checks immediately and starts the app.
If GitHub API discovery is unavailable or rate limited, the launcher retrieves
the public signed update manifest directly and verifies the same company key.
New packages must have a valid signature from the pinned company release key
and match the signed SHA-256 checksum. No GitHub token is in this package or
required by the updater. A failed update leaves the existing version usable.
Close the company app fully before switching to a downloaded version.
Updates apply at startup; they do not restart an active conversation. A full
update is about 1.2 GB and can take several minutes before the app opens.
Keep the original extracted folder and continue using its launcher/shortcut.
Downloads and prior versions live in the company data folder below.
This ZIP uses its own updater; it does not use the installed app's MSIX updater.

CHAT CONTEXT
After every 90 completed user turns in each chat, the company CLI requests
context compaction and retries at an idle boundary if the request fails.
Each chat has its own counter, preserved across restarts.
The counter stores IDs and counts, without message text. Compaction summarizes
model context and can condense older details; keep essential project facts in
files/instructions. The engine may also compact earlier to fit its token limit.

YOUR DATA AND KEYS
This release includes no copied chats, attachments, personal sessions, account
logins, cookies or API credentials. Each person supplies their own provider key.
The key is encrypted with Windows DPAPI for the local Windows account. It is
not portable to another account or PC, and is not a vault against software
running as that same user.

Chats, settings, encrypted provider keys and update state are kept outside the
shared package, under:
  %LOCALAPPDATA%\ChatGPT-Company-Xingchi
The internal folder name is retained to preserve existing company data.
Updating or extracting another copy preserves this local data. Share the
original release ZIP, never your company data folder or a profile backup.

TROUBLESHOOTING
If a chat reports API_KEY_REQUIRED or HTTP 401, close this company app, run
CHANGE-API-KEY.cmd and enter a valid provider key, then start through the
launcher. Opening an API endpoint in a browser normally sends no API key and
can return 401 even when the app is configured correctly. Persistent failures
may mean the key, provider account or requested model needs administrator help.

LIMITS
- Internet access and provider model access are required. The provider endpoint
  remains https://api.xingchiapi.com/v1 (Responses API).
- App build 26.1201.41126; primary runtime 26.1205.12249.
- The current app configuration permits full filesystem/network access with
  on-request approvals. The separate profile is a data separation feature,
  not a Windows sandbox. Review requests before granting access.
- Analytics are disabled in the new default config. Existing local settings
  are preserved. Provider requests and optional connected services use networks.
- This is a portable build with unsigned company launchers, not a signed
  Windows installer. Some MSIX services, URL handlers and shell integrations
  require the separately installed app. Git/SSH may need setup in its Home.
- Keep all extracted files together. Long Windows paths can prevent extraction;
  use a short folder and an extractor that supports long paths.
- The private runtime uses about 1.13 GB (1.05 GiB) in the company data folder,
  in addition to the extracted package and downloaded update versions. The first
  launch or a runtime update copies these files; later starts verify/repair them.
- Live provider completion and a second-PC installation were not tested.
  Third-party notices remain in app\resources.
