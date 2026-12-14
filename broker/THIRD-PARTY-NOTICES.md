# Third-party notices

Cube-GPT's broker embeds the native Codex model catalog and default instructions from OpenAI Codex commit 50c90d2e9294930c2a5ee77eb106498f1e2a096e, matching the bundled 0.177.4 app-server. The broker uses those resources to keep known-model capabilities and the native default instructions when adapting provider model-list results into the app-server's model catalog.

The source files are codex-model-catalog-0.177.4.json and codex-default-prompt-0.177.4.txt. Their SHA-256 hashes are pinned in build_broker.py. The upstream Apache License 2.0 text is included in CODEX-APACHE-LICENSE.txt.
