# ChatGPT Company

A customized portable Windows x64 build with verified GitHub startup updates and automatic context compaction after every 90 completed turns in each chat.

[Download the latest release](https://github.com/CubeixRop/chatgpt-company-releases/releases/latest). Extract the entire ZIP to a short local folder, open `ChatGPT-Company`, and run `START-CHATGPT.cmd`. Supply your own provider API key. If Windows marks the ZIP as downloaded, unblock it in Properties before extraction, subject to company IT policy.

Updates are checked at startup every six hours, or through `CHECK-FOR-UPDATES.cmd`. Close the app before applying a new version. Existing local chats and settings stay in the separate company profile.

Release assets are public. They contain no copied chats, profiles, account sessions, provider keys or GitHub credentials. The updater needs no GitHub token. Releases must match the signature of the pinned company public key and the signed ZIP checksum. The bridge also compacts at idle after 90 observed model usage updates and recovers provider `session_turn_limit_exceeded` failures by compacting the stopped chat. A single long active request can still reach the provider cap; send Continue after compaction finishes. Failed requests and tool actions are never replayed automatically.

Compaction summarizes context and can condense older details; the engine may also compact sooner to fit its token limit.

Publisher tools are in `publisher/`. Keep the private release signing key on the publisher PC. Never put a GitHub token or private key in the app or repository. Publish an increasing version to distribute a new update.

This is a customized portable build, not an official OpenAI company release or a signed Windows installer. Original application notices remain in the ZIP. Read `README.txt` in the package for filesystem access, Windows integration and testing limits.

For the separately installed Windows app, use `START-REPAIRED-CHATGPT.cmd` from the release folder after closing the app. The full company package includes Python; the small repair ZIP needs Python 3.11+. See [connection and compaction repair details](client/README.txt).
