# Cube-GPT agent instructions

## Start each run with current evidence

1. Read this file, [docs/HANDOFF.md](docs/HANDOFF.md), and [docs/REPO_MAP.md](docs/REPO_MAP.md). Read the README for the checked-out branch. These files provide context; Git, current source, actual processes, and verified release metadata establish the current state.
2. Inspect `git status --short`, the branch, HEAD, and remotes. Preserve unrelated changes. Identify the requested version and task before editing. A local branch named `main` can be behind `origin/main`; check the actual refs.
3. Inspect the tracked tree. The published 1.1.6/1.1.7 sources and the current 1.1.9 work branch have different release states; verify the checked-out tree before choosing commands. Check whether `broker/` and `ui/` exist before using their commands. Never infer publication from a branch name, tag, package filename, test file, or an earlier chat.
4. Use the graph for navigation when `graphify-out/graph.json` exists. Before the first code search or source read, query the relevant concepts and relationships. Read raw source at locations identified by the graph or an earlier read. Prefer `graphify-out/wiki/index.md` for broad navigation if present; use `GRAPH_REPORT.md` for broad architecture or when focused traversal is insufficient.
5. Keep the first pass read-only. Inspect existing command/process handles before restarting work. A timeout or missing observation alone does not prove the process finished. Do not build, sign, upload, call a provider, create a release, or run an updater merely to get oriented.

## Subagents and repository mapping

- Subagents are **read-only**. Use them to map the complete tracked repository, trace callers, inspect tests, and review evidence. The primary agent performs edits and other mutations.
- State the read-only boundary explicitly in every subagent prompt. No source/artifact writes, builds, tests that create files, graph rebuilds, commits, signing, provider requests, or publication from mapping subagents. Return their findings in messages.
- Include this graph-first rule in every subagent prompt that explores code. `graphify query` can write `graphify-out/cache/last_query_stamp`; under strict read-only execution, load `graph.json` and traverse its nodes/edges in memory instead. Expand the query against the graph's vocabulary and retain source locations in the returned findings. Do not run a mutating CLI query and call it read-only.
- Map every tracked top-level directory and account for all tracked files. Use `git ls-files` or `git ls-tree` for scope. Group generated graph files and tutorial images by purpose and count; do not crawl untracked build directories, personal profiles, or credentials.
- Give each mapper a distinct area or branch to avoid duplicate work. Reconcile their findings into `docs/REPO_MAP.md`; check claims against current source before relying on them.

## Preserve a useful handoff

- Update `docs/HANDOFF.md` after meaningful work with the actual branch/commit, intended release version, completed changes, outstanding checks, precise blockers, and next executable actions. Use repository-relative paths and nonsecret evidence references. Label historical results with their source/artifact identity.
- Keep `docs/REPO_MAP.md` aligned with entry points, trust boundaries, build inputs, tests, and release workflows. Rebuild the graph after code changes with `graphify update .` and inspect the result. A committed graph can have a large whole-file diff; that alone is not a reason to omit the rebuild.
- Never put API keys, publisher tokens, session capabilities, DPAPI blobs, private signing keys, personal chats, or raw provider diagnostics into guidance, Git, screenshots, or release artifacts. Do not copy chat transcripts into the handoff.
- On the next run, revalidate the handoff against current Git and external state. Do not rerun completed checks unless source changes, failures, or unresolved concerns justify it.

## Product and release invariants

- Canonical repository: `CubeixRop/Cubes-ChatGPT`. Installed update metadata retains the compatibility trust identity `CubeixRop/chatgpt-company-releases`; changing a repository display name does not authorize changing trust/signing identity.
- Preserve published 1.1.5 and 1.1.6 releases and their assets. Do not replace their assets with a newer implementation.
- Verify the requested target against the current branch and GitHub releases. Keep released Windows instructions and portable preview instructions distinct in `docs/README.md` and `docs/portable-1.2.0.md`. Check tutorial links and artifact names when updating either client. A branch or package is not proof of publication. The 1.1.6 updater accepts three-part versions such as 1.1.8; a later four-part update needs an intermediate compatible release or a full manual download.
- The 1.1.7/1.1.8 requirement is compaction every **95 completed successful user turns per chat**, including successive 95/190 boundaries and persistence. Retries and credential changes must not add turns or reset counters. Published older versions can have different cadence.
- Use **Primary** and **Fallback**, with enabled per-model assignments and ordered fallbacks. With parallel scheduling off, switch automatically only after a supported capacity rejection clearly before execution. The explicit per-model parallel option, when Automatic fallback is on, may allocate separate portable generations across eligible enabled keys by lowest inflight count; it never moves accepted work or credential-bound state. Preserve the one 60-second recovery deadline, cooldown scope, cancellation, remote-object ownership, and accepted-work/no-replay boundaries. Several keys do not establish independent provider capacity.
- Fresh managed 1.1.7/1.1.8 profiles use Xingchi. Preserve custom endpoints and provider-bound credentials; do not silently rebind remote objects or existing key libraries. Keys are managed in the actual model menu, not a routine startup prompt.
- Ship the matching app, maintained UI integration, request manager, and already bundled CLI together. Do not create a separate CLI product. Full Access remains optional. Keep guides in the repository, outside release assets. Include a short step-by-step API-key setup tutorial in each later public release description and link to the repo-hosted picture guide.
- Maintain pinned baseline hashes, safe exact inventories, ASAR enforcement, signed metadata, owner identity and private restart acknowledgement checks. An EXE is extractable; do not promise code encryption or protection from the same Windows user.
- Automatic updates in 1.1.7 and later should check immediately, show a warning and animated circle using the app font, complete the circle only after verification, and restart automatically. Verify the actual replacement process and retained profile; closure of the old window alone is insufficient.

## Verification and publication

- Use isolated synthetic profiles and local providers for offline/native checks. Label mocks, actual packaged-app checks, live-provider checks, and public download checks separately. Test existence or a historical green log is not proof for new bytes.
- Read the relevant test's parameters and prerequisites before running it. Windows PowerShell 5.1 and the .NET Framework compiler are intentional dependencies. Some tests need prepared vendor/runtime inputs or write fixture binaries. See the map for invocation caveats.
- Use the installed regression-hunt workflow when investigating regressions, including its source pins, evidence seals, distinct verification roles, and unresolved labels. If read-only subagent limits conflict with a skill's required experimental stages, let the primary execute the authorized experiments and report any unmet independence requirement; do not invent compliance.
- Mandatory release checks take precedence over finishing or publishing. Complete independent work and preserve prepared artifacts if a required check fails or cannot be verified. Never weaken a gate, relabel a fixture as live verification, or claim an unperformed check.
- Publication requires the requested release checks, final matching artifacts, signatures/hashes, privacy audit, supported repair/upgrade/update/restart coverage, and the required live-provider checks. Verify public links and downloaded bytes after publication. Record exact remaining blockers when publication cannot proceed.
- Use existing local GitHub authentication only for authorized publishing. Public colleagues must not need a publisher token. Starting a new agent run does not authorize external writes or spending; use the current user's authorization.

## Windows UI work

Prefer supported background Windows control with an explicitly observed HWND, or app/browser APIs, so the user can keep using the PC. Verify results. Use an isolated hidden desktop for fixture app launches; do not switch to foreground input or a personal profile without explicit user direction. Unsupported background controls are a limitation to report, not permission for a foreground fallback.
