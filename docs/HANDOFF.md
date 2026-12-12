# Cube-GPT working handoff

Updated 2026-12-12. Revalidate Git, running processes, and GitHub release state before relying on this file.

## Version and repository

Publish 1.1.7 first. Version 1.1.7.5 is the next planned update; no 1.1.7.5 package or release draft exists yet. Compaction is every 95 completed successful user turns per chat. Preserve the published 1.1.5 and 1.1.6 releases and their assets.

Canonical repository: CubeixRop/Cubes-ChatGPT. The installed updater retains the compatibility-feed identity CubeixRop/chatgpt-company-releases. Canonical main contains AGENTS.md warm-start and read-only mapper instructions at commit 58923dbf9a9bb52a172b6e8a1c28b3fe695a9032. The implementation branch is release/1.1.7-multikey at source commit e1e05b8865584d5ae7b31bb1ccf7ca64c1f46fbd.

Two v1.1.7 GitHub releases exist as drafts, not published releases. Canonical draft:
https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/untagged-62f76e3456840f95f366
Compatibility-feed draft:
https://github.com/CubeixRop/chatgpt-company-releases/releases/tag/untagged-737f909bf069cbe8a2ab

Both drafts contain the matching candidate10 full ZIP, one-app EXE, complete 1.1.6 repair ZIP, and signed update metadata. GitHub asset digests match the local prepared artifacts. The release descriptions now include a short step-by-step API-key setup tutorial and link to the real UI picture guide. The guide is not a release asset. No release has been published; do not infer publication from draft assets or untagged URLs.

## Candidate10 evidence

Candidate10 was built and signed from source commit e1e05b8865584d5ae7b31bb1ccf7ca64c1f46fbd. Artifacts are in C:/Users/cubei/Downloads/Cube-GPT-1.1.7-build/prepared-10. ZIP SHA-256: aefc42d33adc2a0353eab5c02c7065bfc08d17b57eb91055333849abfee39cff. EXE SHA-256: 427e3da3310cef0f9ce8591efd17404269f4f4cfb5b1c7cb077c7a7035edeccc. Repair ZIP SHA-256: 689fb9519462681d0184dce0a92210db16f2a4e83e48cfc9755993f3ec21fbfc. Signed company-update.json SHA-256: 5833fbafb8642b0760213295f1b35783059044d81ef6faf2c66cea93bcfc03fc.

Candidate10 package audit, EXE BundleStore extraction/reverification, signed 1.1.6 updater selection, and exact 1.1.6 repair apply passed. The repair verified and applied the complete 20,385-file inventory. Broker tests (69), startup tests (11), and native 95/190-turn compaction tests passed. Native chat-history upgrade was checked with synthetic data.

Candidate10 actual app update/restart proof is at build/actual-auto-restart-check/final10-r3-restart-proof.json. A private, locally signed synthetic 1.1.7.5 fixture passed exact 20,385-entry manifest verification and signer/public-key validation. The packaged app showed the animated circle using its app font, reached ready with a full circle, closed the old window, and launched the cached replacement app. The same synthetic conversation remained rendered; history, session-index, and turn-counter hashes were unchanged. The fixture substituted local update discovery/download and a private signing key; it does not prove live GitHub update propagation. The separate full EXE Program.Main and desktop-shortcut KnownFolder flow remains unverified.

## Source changes and regression evidence

The final source preserves custom model catalogs through a private DPAPI startup file and fixed local route, and keeps the native stream idle timeout instead of imposing a shorter intermediary limit. Catalog failures do not poison provider health or trigger credential rotation. The corrected candidate10 artifacts include these changes.

The readonly hunt record identifies three unresolved hypotheses, and two behavior regressions were reproduced and fixed by the primary agent. The candidate10 bounded readonly package review found no new actionable defect. Distinct reproduction, replay, and adjudication stages remain incomplete; do not claim a clean final campaign or independent experimental confirmation.

## Mandatory publication blockers

1. Live Xingchi Primary capacity rejection followed by successful Fallback has not been observed. The recorded eight-request concurrency test completed on Primary, and the user cannot lower provider limits. Local fixtures verify routing, not live Xingchi behavior.
2. Both designated Xingchi test credentials returned HTTP 403 because image generation is not enabled for their group. Native local image tests passed, but live image permission remains unavailable.
3. Full EXE Program.Main and desktop-shortcut first launch has not been tested in an isolated Windows KnownFolder profile. BundleStore extraction and the actual app restart are narrower checks.
4. Complete the final-source regression-hunt workflow, including its distinct verification stages, or report the precise unresolved status. Do not relabel the read-only package review as experimental replay.
5. Keep both 1.1.7 GitHub releases as drafts until all mandatory checks pass. Then publish both canonical and compatibility-feed releases and verify their public download links and bytes. Keep 1.1.5 and 1.1.6 unchanged.

The API-key tutorial is in both draft descriptions: open the EXE, open a chat, click the model name, choose Manage API keys, add a named credential for the shown provider endpoint (new profiles default to Xingchi), enable/assign it as Primary or Fallback, select a model, and send a message. Each colleague supplies their own provider credential; a GitHub token is not an AI credential. Carry this short tutorial into the planned 1.1.7.5 release description and link to the repository picture guide; do not upload the guide itself as a release asset.

## Continued work on 2026-12-12

Revalidated the current candidate10 drafts by release ID. Both canonical and compatibility-feed drafts remain at tag v1.1.7 and target the expected source identities; each holds the same four candidate10 assets with matching GitHub SHA-256 digests. The API-key steps are present in both descriptions. Published 1.1.5 and 1.1.6 are still present and unchanged. No public v1.1.7 tag exists.

Updated the tracked repository map using the branch's actual inventory: 127 release-branch files and 70 files on current canonical main. Read-only mappers covered all 127 files. Refreshed the graph after edits. The seven-page UI guide is now linked by the docs landing page; it remains outside release assets.

Fixed the chunk-upload fallback for planned four-part versions such as 1.1.7.5. Added offline signed-manifest upload acceptance and five-part rejection cases; the chunk uploader suite passes all 19 tests. This is a source/docs change for a future update and is not included in candidate10's 1.1.7 artifacts, which remain pinned to e1e05b8865584d5ae7b31bb1ccf7ca64c1f46fbd. Include the API-key tutorial in the future 1.1.7.5 release description.

After both 1.1.7 feeds are published and their downloads verify, update the user's local Cube-GPT from that public release. Before updating, capture only a local metadata/hash inventory of the existing company profile; do not copy or expose chat text. Verify after restart that the same profile opens and its chat/history files remain present. Preserve a local rollback copy if available disk space allows.

Build artifacts and synthetic profiles are external to Git and must not be committed. Keep credentials, tokens, private signing keys, DPAPI blobs, personal chats, and raw provider diagnostics out of Git, screenshots, reports, and release artifacts. Read-only subagents may map and review the repository; only the primary agent performs mutations. Use the graph for source navigation and rebuild it after code changes.
