# Cube-GPT working handoff

Updated 2026-12-12. Revalidate this file at the start of each run; it is context, not a release certificate.

## Branches and intended versions

- Default `main` was inspected at `c8e3752414d23bcb4b9a1a5ae33f81c6d2a783dd` before these guidance files. It documents the published 1.1.6 distribution and has 67 tracked paths. It has no `broker/` or `ui/` tree.
- Default `main` now includes warm-start guidance at `58923dbf9a9bb52a172b6e8a1c28b3fe695a9032`. The active implementation is local `release/1.1.7-multikey`, based on `9d522dba2cffb82216697da701512508ded402d1` plus the final bridge, pipe-drain, notice and tutorial changes described below. Inspect HEAD and status for the eventual commit containing this handoff.
- **Publish 1.1.7 first. The next planned version is 1.1.7.5.** No 1.1.8 release is intended; that number appeared only in private updater tests.
- The requested compaction interval is **95 completed turns per chat**, superseding earlier 80/90-turn requirements.
- At this checkpoint, 1.1.7 is **not published**. Public 1.1.5 and 1.1.6 release metadata was checked read-only and their assets preserved. Check live GitHub state before repeating this claim.

## Implemented work on the release branch

The release branch contains the actual native model-menu key manager, CurrentUser-DPAPI credential library, separate model assignments, ordered Primary/Fallback routing, shared capacity recovery, remote-object ownership checks, and authenticated loopback broker. It also contains the narrowly matched 1.1.6 OpenAI-to-Xingchi correction, 95-turn compaction and counter migration, maintained native UI patching/integrity, full/repair builders, and multi-picture real-UI documentation.

Three/four-part version handling is implemented with strict ASCII format, numeric comparison, and exact signed tag/asset identity. A bounded independent review checked version parsers, actual compiled BundleStore, synthetic signed metadata, and the documented 1.1.6 → 1.1.7 → 1.1.7.5 path. Its local evidence must be checked against final source before reuse.

Actual Windows update testing found that directly spawning PowerShell did not survive Electron's exit. The bundled CLI now has an early detached `--update-worker` mode that launches the fixed sibling helper with filtered environment and redirected pipes. Its executable tests cover acknowledgement delivery, immediate parent exit, EOF cancellation, and malformed input. Absolute-path checks reject drive-relative/current-drive roots; fixed sibling resolution retains drive-root separators. A repeated manual quit after a canceled automatic quit clears stale restart intent.

An actual isolated app run using CLI SHA-256 `f3aec5d5b3ac4ad5ea8764f642199f70d88168d024b82f949fcdc926bbeec4ca` reopened the verified replacement with the same profile and unchanged counter/synthetic history files. This is historical evidence: subsequent source adds the pipe fix and canceled-quit/root corrections. The latest full rerun timed out while local disk space was below 1 GB; it is incomplete. Expanded/collapsed/reopened notice layout, inherited font and animation passed on the current patched app.

The native shutdown investigation established that the engine exited 0 while its wrapper waited indefinitely for stdout EOF held by a descendant. The stdio path now drains the raw Windows pipe with a persistent UTF-8 decoder, observes owner exit before the final empty check, and preserves final bytes and exit code. The actual bundled runtime passed 190 user turns, compactions at 95/190, restart at 100 and same-chat resume with CLI SHA-256 `846b62fca9143ecbc621b7f8cf73d5073f43479fe8e82220a79ec6429eda00f8`. Both sessions exited 0. A separate executable check preserved 300 Unicode/framed/final records and native exit 17 while a descendant retained the writer. All 22 executable protocol scenarios, 14 controller scenarios, 90 updater assertions and two production-worker checks also passed. These are local/offline checks, not live-provider evidence.

Seven tutorial pictures now include genuine update-notice captures. The ready-circle capture is explicitly historical and does not certify the final binary. Guides remain outside release assets.

## Outstanding work and mandatory blockers

1. Freeze the final source and rerun the complete actual app download/verification/restart using the final matching components. Current layout checks pass; final replacement path/PID and profile preservation still need the latest-byte rerun.
2. Recheck local disk space before packaging and extraction. It fell below 1 GB during the last update attempt and later recovered to about 6 GB. Automatic approval review rejected deletion of superseded private fixture ZIPs as “blocked by policy”; no alternate deletion method was attempted. Keep failed evidence and do not treat the timed-out update as a pass.
3. Rebuild final matching artifacts from the final source. Prepared candidate 7 is superseded and must not be published as current. Candidate 8 preparation and a complete authenticated 1.1.6 repair-source fixture exist locally; use the handoff in the local build evidence if available.
4. Run the complete supported 1.1.6 repair, signed update selection, clean installation, matching app/CLI, history/settings persistence, and final privacy/integrity checks against the final bytes. Existing reflection-only EXE extraction checks do not prove the entire EXE `Program.Main`/desktop-shortcut flow.
5. Complete the final-scope regression investigation. Older sealed campaigns cover earlier source pins, not the final updater changes. Do not overwrite sealed evidence or claim a clean final review from an older campaign.
6. **Live Xingchi capacity rejection → successful Fallback is unverified.** Eight simultaneous synthetic live requests all completed on Primary. The user cannot lower provider concurrency limits. Local capacity fixtures do not establish the live condition.
7. **Live image creation lacks provider permission.** Both designated test credentials returned HTTP 403 for image generation, including a later check through the production broker. A compatible local provider completed native image operations; live permission remains a separate failed gate.
8. Check the seven-picture tutorial and all product documentation against the final package. Keep guides out of release assets. Preserve the distinction between current layout captures and historical successful restart captures.
9. Publish only after required gates pass, then verify canonical/compatibility metadata, public links, and downloaded hashes. Keep 1.1.5 and 1.1.6 unchanged.

## Next-run evidence discipline

Inspect current Git status and running owned processes before work. Obtain current release metadata without printing authentication. Local build/evidence directories are outside the distributable source; do not add them to Git. Look for the existing release-gates and completion-checkpoint JSON files in the task's local build directory, then verify each referenced process, source pin and artifact hash. If unavailable on another machine, record the missing evidence instead of reconstructing a passing result from this prose.

No keys, chats, tokens, capabilities, private signing material, or private profile paths belong in this file. Each meaningful run should replace stale status with a concise current handoff and actual remaining actions.
