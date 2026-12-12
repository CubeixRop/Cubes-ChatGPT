# Cube-GPT working handoff

Updated 2026-12-12. Revalidate this file at the start of each run; it is context, not a release certificate.

## Branches and intended versions

- Default `main` was inspected at `c8e3752414d23bcb4b9a1a5ae33f81c6d2a783dd` before these guidance files. It documents the published 1.1.6 distribution and has 67 tracked paths. It has no `broker/` or `ui/` tree.
- Default `main` includes warm-start guidance at `58923dbf9a9bb52a172b6e8a1c28b3fe695a9032`. The active implementation is local `release/1.1.7-multikey`. Candidate 8 was frozen at `cafc7cb7217350c32e2667be1cb560db6d0d6c28`; subsequent updater fixes below supersede its UI/worker. Inspect HEAD and status for the commit containing this handoff.
- **Publish 1.1.7 first. The next planned version is 1.1.7.5.** No 1.1.8 release is intended; that number appeared only in private updater tests.
- The requested compaction interval is **95 completed turns per chat**, superseding earlier 80/90-turn requirements.
- At this checkpoint, 1.1.7 is **not published**. Public 1.1.5 and 1.1.6 release metadata was checked read-only and their assets preserved. Check live GitHub state before repeating this claim.

## Implemented work on the release branch

The release branch contains the actual native model-menu key manager, CurrentUser-DPAPI credential library, separate model assignments, ordered Primary/Fallback routing, shared capacity recovery, remote-object ownership checks, and authenticated loopback broker. It also contains the narrowly matched 1.1.6 OpenAI-to-Xingchi correction, 95-turn compaction and counter migration, maintained native UI patching/integrity, full/repair builders, and multi-picture real-UI documentation.

Three/four-part version handling is implemented with strict ASCII format, numeric comparison, and exact signed tag/asset identity. A bounded independent review checked version parsers, actual compiled BundleStore, synthetic signed metadata, and the documented 1.1.6 → 1.1.7 → 1.1.7.5 path. Its local evidence must be checked against final source before reuse.

Actual Windows update testing found that directly spawning PowerShell did not survive Electron's exit. The bundled CLI now has an early detached `--update-worker` mode that launches the fixed sibling helper with filtered environment and redirected pipes. Its executable tests cover acknowledgement delivery, immediate parent exit, EOF cancellation, and malformed input. Absolute-path checks reject drive-relative/current-drive roots; fixed sibling resolution retains drive-root separators.

Actual diagnostics found that the vendor intentionally cancels its first `will-quit` while draining services, then calls `app.quit()` again. Counting `before-quit` events wrongly canceled automatic restart. The controller now retains the actual event object and revokes intent only when `before-quit` was prevented, checking after all listeners and synchronously on the next/final quit. It permits the legitimate two-stage shutdown. A private actual-app run with the checked pipe CLI reopened the verified replacement (old PID 35384, replacement 35000) and preserved synthetic history/counters. Its target UI predates the latest refinements; exact final-byte rerun remains required. Only the pre-restart configuration hash was retained, so that run does not prove all settings unchanged. A final rerun must retain before/after synthetic configuration bytes and identify legitimate vendor runtime-path changes.

Review also removed the arbitrary 15-second controller cancellation and 30-second owner-alive helper deadline: a valid slow vendor drain must retain restart permission until final acknowledgement, explicit cancellation/EOF, or exact owner exit. After owner exit the helper permits a bounded acknowledgement drain. Seventeen controller scenarios and production Windows helper checks pass, including an owner kept alive beyond 30 seconds and owner exit before acknowledgement. These are local fixtures, not the final actual-app rerun.

The native shutdown investigation established that the engine exited 0 while its wrapper waited indefinitely for stdout EOF held by a descendant. The stdio path now drains the raw Windows pipe with a persistent UTF-8 decoder, observes owner exit before the final empty check, and preserves final bytes and exit code. The actual bundled runtime passed 190 user turns, compactions at 95/190, restart at 100 and same-chat resume with CLI SHA-256 `846b62fca9143ecbc621b7f8cf73d5073f43479fe8e82220a79ec6429eda00f8`. Both sessions exited 0. A separate executable check preserved 300 Unicode/framed/final records and native exit 17 while a descendant retained the writer. All 22 executable protocol scenarios, 14 controller scenarios, 90 updater assertions and two production-worker checks also passed. These are local/offline checks, not live-provider evidence.

Seven tutorial pictures now include genuine update-notice captures. The ready-circle capture is explicitly historical and does not certify the final binary. Guides remain outside release assets.

## Outstanding work and mandatory blockers

1. Freeze the final source and rerun complete actual app download/verification/restart using matching components. Current layout checks pass; final replacement identity and profile preservation still need the latest-byte rerun.
2. Recheck disk space before packaging/extraction. It recovered to about 29 GB at the latest observation, after previously falling below 1 GB. Automatic approval review rejected deletion of superseded private ZIPs; no alternate deletion method was attempted. Preserve failed evidence.
3. Rebuild final matching artifacts from this source. Prepared candidate 8 is now superseded for UI/worker and must not be published. Its frozen audit passed 65,799 builder assertions; a bounded read-only independent review verified source pins, signatures and selected component bytes, not a complete independent scan.
4. Candidate 8's complete signed repair from the exact released 1.1.6 installation passed, with all 20,385 final inventory files checked. The released 1.1.6 updater selected its complete signed package using local discovery/download substitution; actual production crypto/extraction/inventory checks ran. Native history migration passed using released 1.1.6 and checked 1.1.7 CLI/broker: synthetic history/context preserved, custom settings byte-identical, legacy key migrated, counters 1 → 2. Reuse only where final changed bytes are irrelevant; rerun final repair/update/package checks as needed. Existing reflection-only EXE extraction checks do not prove full `Program.Main`/shortcut flow. No supported KnownFolder isolation flag exists: that check needs an isolated Windows user or VM/Sandbox, not merely a hidden desktop or environment overrides.
5. Complete the final-scope regression investigation. Older sealed campaigns cover earlier source pins, not the final updater changes. Do not overwrite sealed evidence or claim a clean final review from an older campaign.
6. **Live Xingchi capacity rejection → successful Fallback is unverified.** Eight simultaneous synthetic live requests all completed on Primary. The user cannot lower provider concurrency limits. Local capacity fixtures do not establish the live condition.
7. **Live image creation lacks provider permission.** Both designated test credentials returned HTTP 403 for image generation, including a later check through the production broker. A compatible local provider completed native image operations; live permission remains a separate failed gate.
8. Check the seven-picture tutorial and all product documentation against the final package. Keep guides out of release assets. Preserve the distinction between current layout captures and historical successful restart captures.
9. Publish only after required gates pass, then verify canonical/compatibility metadata, public links, and downloaded hashes. Keep 1.1.5 and 1.1.6 unchanged.

## Next-run evidence discipline

Inspect current Git status and running owned processes before work. Obtain current release metadata without printing authentication. Local build/evidence directories are outside the distributable source; do not add them to Git. Look for the existing release-gates and completion-checkpoint JSON files in the task's local build directory, then verify each referenced process, source pin and artifact hash. If unavailable on another machine, record the missing evidence instead of reconstructing a passing result from this prose.

No keys, chats, tokens, capabilities, private signing material, or private profile paths belong in this file. Each meaningful run should replace stale status with a concise current handoff and actual remaining actions.
