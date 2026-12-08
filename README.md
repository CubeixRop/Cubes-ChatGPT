# Cube's ChatGPT

A clean company build for Windows with signed automatic updates and context compaction after every 90 completed turns per chat.

[Download the latest release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/latest) · [Three-picture tutorial](#picture-tutorial)

1. Download the full file ending in `win-x64.zip` under Assets.
2. Extract everything, open `ChatGPT-Company`, then double-click `START-CHATGPT.cmd`.
3. Enter your own company API key and start a New chat.

## Picture tutorial

![1. Download and extract](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.3/Cubes-ChatGPT-Guide-1.png)

![2. Launch and enter your key](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.3/Cubes-ChatGPT-Guide-2.png)

![3. Chat and automatic updates](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.3/Cubes-ChatGPT-Guide-3.png)

[Download all three pictures](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.3/Cubes-ChatGPT-Picture-Guide.zip)

The launcher automatically checks for updates on first use, then on launches after six hours. It downloads, verifies and selects signed releases. If the app is already running, close it and launch again to activate an update. There is no background polling while it remains open. `CHECK-FOR-UPDATES.cmd` is an optional immediate check.

Release downloads are public and contain no copied chats, profiles, account sessions, provider keys or GitHub credentials. Each colleague supplies their own API key, encrypted for their Windows account. The updater requires no GitHub token. Existing chats stay in the separate local company profile.

Older installations retain their original signed trust identity and receive the identical signed ZIP through the compatibility repository. Future releases are published to both feeds; see [publisher instructions](publisher/README.md). Keep the private signing key and publishing credentials only on the publisher PC.

Compaction summarizes context and can condense older details. The bridge also compacts at idle after 90 observed model usage updates and recovers provider turn-limit errors by compacting the stopped chat. A long active request can still reach a provider cap; continue after compaction finishes. Failed requests and tool actions are never replayed automatically.

This is a customized portable build, not an official OpenAI company release or a signed Windows installer. Original application notices remain in the ZIP. See [package notes and repair instructions](client/README.txt) for Windows integration and testing limits. The full package includes Python; the small repair ZIP requires Python 3.11+.
