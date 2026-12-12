# Cube-GPT working handoff

Updated 2026-12-12. Revalidate this file at the start of each run; it is context, not a release certificate.

## Branches and intended versions

- Default `main` was inspected at `c8e3752414d23bcb4b9a1a5ae33f81c6d2a783dd` before these guidance files. It documents the published 1.1.6 distribution and has 67 tracked paths. It has no `broker/` or `ui/` tree.
- The active implementation is local branch `release/1.1.7-multikey`, inspected at `76205472ecf45277872aefac94530235f6ae61fd` plus uncommitted updater bridge and notice changes. That branch has 117 tracked paths before these guidance files and before adding its new bridge test.
- **Publish 1.1.7 first. The next planned version is 1.1.7.5.** No 1.1.8 release is intended; that number appeared only in private updater tests.
- The requested compaction interval is **95 completed turns per chat**, superseding earlier 80/90-turn requirements.
- At this checkpoint, 1.1.7 is **not published**. Public 1.1.5 and 1.1.6 release metadata was checked read-only and their assets preserved. Check live GitHub state before repeating this claim.

## Implemented work on the release branch

The release branch contains the actual native model-menu key manager, CurrentUser-DPAPI credential library, separate model assignments, ordered Primary/Fallback routing, shared capacity recovery, remote-object ownership checks, and authenticated loopback broker. It also contains the narrowly matched 1.1.6 OpenAI-to-Xingchi correction, 95-turn compaction and counter migration, maintained native UI patching/integrity, full/repair builders, and multi-picture real-UI documentation.

Three/four-part version handling is implemented with strict ASCII format, numeric comparison, and exact signed tag/asset identity. A bounded independent review checked version parsers, actual compiled BundleStore, synthetic signed metadata, and the documented 1.1.6 → 1.1.7 → 1.1.7.5 path. Its local evidence must be checked against final source before reuse.

Actual Windows update testing found that directly spawning PowerShell did not survive Electron's exit. An early `company-cli.exe --update-worker` bridge is being finalized so the existing bundled CLI can hand off the fixed PowerShell helper. A real isolated app run with the earlier bridge binary reopened the verified replacement and preserved a synthetic conversation. Later strict absolute-path hardening and collapsed-sidebar notice layout changes still require their final actual-app rerun. Do not treat the earlier successful binary as proof for a newer build.

## Outstanding work and mandatory blockers

1. Finish and commit the final native restart bridge and notice layout. Verify expanded/collapsed warning placement, inherited font, animated/full circle, normal quit acknowledgement, actual replacement path/PID, and profile preservation.
2. Investigate the native cadence test's input-closure exit code 1. The new and older CLI both reached 100 completed turns and a correct 95-turn compaction, then returned this exit code. An earlier 190-turn native run passed. Preserve failed evidence; establish the cause before reusing a pass claim.
3. Rebuild final matching artifacts from the final source. Prepared candidate 7 is superseded and must not be published as current. Candidate 8 preparation and a complete authenticated 1.1.6 repair-source fixture exist locally; use the handoff in the local build evidence if available.
4. Run the complete supported 1.1.6 repair, signed update selection, clean installation, matching app/CLI, history/settings persistence, and final privacy/integrity checks against the final bytes. Existing reflection-only EXE extraction checks do not prove the entire EXE `Program.Main`/desktop-shortcut flow.
5. Complete the final-scope regression investigation. Older sealed campaigns cover earlier source pins, not the final updater changes. Do not overwrite sealed evidence or claim a clean final review from an older campaign.
6. **Live Xingchi capacity rejection → successful Fallback is unverified.** Eight simultaneous synthetic live requests all completed on Primary. The user cannot lower provider concurrency limits. Local capacity fixtures do not establish the live condition.
7. **Live image creation lacks provider permission.** Both designated test credentials returned HTTP 403 for image generation, including a later check through the production broker. A compatible local provider completed native image operations; live permission remains a separate failed gate.
8. Add final real update-notice captures to the readable tutorial, keep the guides out of release assets, and check all product documentation against finished behavior.
9. Publish only after required gates pass, then verify canonical/compatibility metadata, public links, and downloaded hashes. Keep 1.1.5 and 1.1.6 unchanged.

## Next-run evidence discipline

Inspect current Git status and running owned processes before work. Obtain current release metadata without printing authentication. Local build/evidence directories are outside the distributable source; do not add them to Git. Look for the existing release-gates and completion-checkpoint JSON files in the task's local build directory, then verify each referenced process, source pin and artifact hash. If unavailable on another machine, record the missing evidence instead of reconstructing a passing result from this prose.

No keys, chats, tokens, capabilities, private signing material, or private profile paths belong in this file. Each meaningful run should replace stale status with a concise current handoff and actual remaining actions.
