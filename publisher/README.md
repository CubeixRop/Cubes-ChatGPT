# Company release publisher

Windows PowerShell 5.1 tools for publishing signed updates to `CubeixRop/Cubes-ChatGPT` and the compatibility feed used by older installations. Keep this folder on the publisher's computer; do not put the private signing key or a GitHub token in the application ZIP.

## Signing key

The default private key is `%LOCALAPPDATA%\ChatGPT-Company-Publisher\release-signing-key.dpapi`. It is RSA encrypted with Windows DPAPI for the account and computer that created it. Preserve that key: installed company copies trust its matching public key. Copying the encrypted file alone to another account or PC will not unlock it. Losing the key requires distributing a newly trusted app version manually.

Initialize once, or export the existing public key again:

```powershell
.\Initialize-ReleaseSigning.ps1 -PublicKeyPath 'C:\Build\ChatGPT-Company\release-public-key.xml'
```

The script only creates a private key if it is missing. It never replaces an existing private key. A conflicting public output file requires `-ReplacePublicKey`.

## Build and publish

1. Build the company application in a folder named `ChatGPT-Company`. Keep the same `release-public-key.xml`. Set `update-settings.json` to schema `1`, repository `CubeixRop/chatgpt-company-releases`, the new version, and `checkIntervalHours: 6`. Current builders accept three or four numeric components, such as `1.1.7` or `1.1.7.5`, without prefixes, suffixes, leading zeros, or components above `999999999`. The 1.1.6 updater accepts only three-part versions, so install 1.1.7 before a later four-part automatic update; otherwise use the new full EXE or ZIP.
2. Remove chat data, sessions, profiles, caches, logs, credentials, and test data from the distribution. This publisher validates package integrity and layout; it does not replace a privacy audit of the app payload.
3. After all content and configuration changes, use your audited build process to regenerate `PACKAGE-MANIFEST.json` and set its `version` to the same new version as `update-settings.json`. Its `files` array must list every package file except `PACKAGE-MANIFEST.json` itself, with a forward-slash relative `path`, exact integer `bytes`, and hexadecimal SHA-256 `sha256`. Include `app/ChatGPT.exe`, `primary-runtime/runtime.json`, `Start-Company.ps1`, `Company-Update.ps1`, `update-settings.json`, and `release-public-key.xml`. Do not reuse an older manifest or modify files after generating their hashes. This tools ZIP validates the inventory; it does not include the original vendor-baseline-specific application builder. ZIP the `ChatGPT-Company` folder itself, including the root folder.
4. Prepare and verify the signed update metadata without contacting GitHub:

```powershell
.\Publish-CompanyRelease.ps1 -Repository 'CubeixRop/Cubes-ChatGPT' -Version '1.2.0' -ZipPath 'C:\Build\company.zip' -PrepareOnly
```

Prepared files are saved in `prepared\canonical\1.2.0` (or `prepared\legacy\1.2.0` for the compatibility destination) next to these scripts. `company-update.json` wraps the UTF-8 payload and its RSA SHA-256 PKCS#1 signature as Base64; `release-metadata.json` describes the release. `-OutputDirectory` selects another output folder. Reusing that folder requires `-ReplacePreparedFiles`.

Upload matching drafts to both the canonical and compatibility repositories (the default):

```powershell
.\Publish-CompanyRelease.ps1 -Repository 'CubeixRop/Cubes-ChatGPT' -Version '1.2.0' -ZipPath 'C:\Build\company.zip' -ReplacePreparedFiles
```

Use `-Publish` to publish both feeds only after the ZIP and signed manifest have uploaded with matching GitHub SHA-256 digests at both destinations. Otherwise review both drafts through GitHub and publish the canonical release first, then the compatibility release. The publisher preflights both destinations before changing either. Publication across two GitHub repositories cannot be atomic: if a final publication request fails after the first feed commits, inspect both releases and finish only the remaining draft using the explicit legacy repository option. Do not replace an already published version. To retry a partially uploaded draft, pass `-ReplaceExistingDraftAssets`; it replaces only that draft's expected ZIP and manifest assets. Published versions are immutable to this tool: use a new version. Keep versions increasing so existing installations offer the new update.

The GitHub asset name is always `ChatGPT-Company-<version>-win-x64.zip`, regardless of the local ZIP filename. Large ZIPs upload as a file stream; the tool does not load the archive into memory. Before signing or making any GitHub request, the tool verifies the package manifest's exact file inventory, byte lengths, SHA-256 hashes, required application files, and version when present. The ZIP must pin the legacy signed identity `CubeixRop/chatgpt-company-releases` and the requested version, and its public key must match the private signing key. `PACKAGE-MANIFEST.json` inventories the files inside the ZIP; the separately signed `company-update.json` authenticates the complete ZIP. Rebuild both after any payload change.

## Repository rename and older installations

Share the canonical repository: https://github.com/CubeixRop/Cubes-ChatGPT. Keep `update-settings.json.repository` and the signed payload's `repository` equal to `CubeixRop/chatgpt-company-releases`. This is the installed trust identity; changing it would cause old launchers to reject the update. The 1.1.3+ updater uses the canonical GitHub location while retaining that identity and the existing user-data location.

Publish the same final ZIP and exact `company-update.json` to both repositories. The compatibility feed at `CubeixRop/chatgpt-company-releases` must retain the old asset URLs so 1.1.0–1.1.2 clients can install the bridge. The direct publisher defaults to both destinations when `-Repository` is omitted or is `CubeixRop/Cubes-ChatGPT`. Explicit `-Repository 'CubeixRop/chatgpt-company-releases'` targets only the legacy feed, uses `prepared\legacy\<version>`, and produces byte-identical signed metadata for the same ZIP/version/key. Verify both public feeds before announcing a release.

The chunk and raw-reuse cloud helpers upload to the canonical repository only. After canonical publication, use the compatibility repository's `.github/workflows/mirror-release.yml` with `version`, the existing legacy draft's `release_id`, signed `sha256`, and signed `bytes`. First upload the same `company-update.json` to that legacy draft. The mirror workflow downloads the canonical public ZIP anonymously, validates the signed size and checksum supplied by the publisher, and uploads it to the legacy draft using that repository's built-in Actions token. It never publishes; verify both assets and publish the legacy draft separately. It needs no saved publisher token, cross-repository secret or signing private key. The raw-reuse baseline remains the pinned canonical 1.1.0 asset; the compatibility repository need not contain old baselines. Keep publisher tokens and signing private keys out of both feeds and every client ZIP.

## Large ZIP upload fallback

If a direct upload times out, use `Upload-CompanyReleaseChunks.py` with Python 3.9 or newer. It uses only the Python standard library and needs no installed packages. It accepts the same three- or four-part numeric versions as the direct publisher, including `1.1.7.5`. It verifies the prepared RSA signature against your separately trusted public key, verifies the complete ZIP's signed size and SHA-256, and uploads the exact signed `company-update.json` plus 100 MiB parts using three connections. The part count is calculated for each ZIP; the supported maximum is 2 GiB.

1. Run `Publish-CompanyRelease.ps1 -PrepareOnly` as above against the final audited ZIP. Preserve that ZIP and its prepared `company-update.json` unchanged.
2. Reuse the matching version's draft from the failed upload, or create a draft with the exact tag `v1.2.0` in GitHub. Obtain its numeric release ID from the authenticated releases API. `PrepareOnly` creates local files only; the chunk helper requires an existing matching draft and never creates or publishes a release.
3. Run the helper, substituting that draft's numeric ID:

```powershell
python .\Upload-CompanyReleaseChunks.py --zip 'C:\Build\company.zip' --manifest '.\prepared\canonical\1.2.0\company-update.json' --public-key 'C:\Build\ChatGPT-Company\release-public-key.xml' --release-id 123456789
```

Use the same trusted `release-public-key.xml` as your installed distribution. The helper reads `GH_TOKEN` from the current process or asks for a hidden token; it accepts no token argument and writes no token file. Interrupted uploads resume by running the same command. Existing uploaded parts and signed metadata must match exact size and GitHub SHA-256 digest; mismatches are preserved and rejected. Only incomplete `starter` assets with the expected names can be removed for retry. Do not run the direct publisher or another chunk uploader against this draft at the same time.

4. Install the included `github-workflow/assemble-company-release.yml` at `.github/workflows/assemble-company-release.yml` on the repository's default branch once. Installing workflow files requires the appropriate separate GitHub workflow-file permission. The workflow uses its built-in `GITHUB_TOKEN`; do not add a publisher token or private signing key to Actions secrets.
5. Add `--assemble` to the same helper command to request cloud assembly after every uploaded part verifies. This explicit option requires **Actions: read and write** in addition to **Contents: read and write**. Alternatively, run the installed workflow manually with the helper's version, release ID, signed SHA-256, signed byte length, and calculated part count.
6. Wait for a successful Actions run that verifies the final `ChatGPT-Company-<version>-win-x64.zip`. The workflow never publishes. Review the draft's final ZIP and matching signed `company-update.json`, then publish the draft separately in GitHub. The workflow retains temporary parts; remove them only after the complete uploaded ZIP is verified. A failed assembly can be rerun against those parts.

## GitHub token

For the default direct publisher, provide a fine-grained token limited to the canonical and compatibility repositories with **Contents: read and write** on both. The canonical-only chunk helper can use a token restricted to the canonical repository. Dispatching either assembly or compatibility mirror workflows additionally needs **Actions: read and write** in its target repository. The script reads `GH_TOKEN` from the current process or asks for a hidden token at run time. It has no token command-line argument and writes no token file or log. Do not paste the token into commands, screenshots, issue reports, the ZIP, or GitHub release assets. `PrepareOnly` never requests a token or contacts GitHub.

The token and decrypted signing key necessarily exist in publisher-process memory while used. Windows DPAPI protects the saved private key, not a compromised Windows account. Public release ZIPs and manifests can be downloaded by anyone; include no company secrets. The signing key proves publisher origin; it does not encrypt a release.

## Offline verification

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Test-Publisher.ps1
```

Tests use temporary keys under this tools folder, never the production key. They cover signatures and tampering, version/repository/key/layout mismatches, missing or stale package manifests, exact inventory/size/hash checks, required application files, immutable prepared outputs, DPAPI key preservation, and draft defaults. They make no GitHub calls.

The chunk helper has an additional standard-library-only offline suite:

```powershell
python .\Test-ReleaseChunks.py
```

Its RSA fixture is deliberately public and must never sign a real release. These tests cover signed ZIP verification, chunk and metadata reuse, mismatches, draft restrictions, uncertain upload recovery, and explicit assembly dispatch. The workflow's optional test suite, `github-workflow/test_assemble_workflow.py`, additionally requires PyYAML; the helper and actual workflow do not.
