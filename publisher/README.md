# Company release publisher

Windows PowerShell 5.1 tools for publishing signed updates to `CubeixRop/chatgpt-company-releases`. Keep this folder on the publisher's computer; do not put the private signing key or a GitHub token in the application ZIP.

## Signing key

The default private key is `%LOCALAPPDATA%\ChatGPT-Company-Publisher\release-signing-key.dpapi`. It is RSA encrypted with Windows DPAPI for the account and computer that created it. Preserve that key: installed company copies trust its matching public key. Copying the encrypted file alone to another account or PC will not unlock it. Losing the key requires distributing a newly trusted app version manually.

Initialize once, or export the existing public key again:

```powershell
.\Initialize-ReleaseSigning.ps1 -PublicKeyPath 'C:\Build\ChatGPT-Company\release-public-key.xml'
```

The script only creates a private key if it is missing. It never replaces an existing private key. A conflicting public output file requires `-ReplacePublicKey`.

## Build and publish

1. Build the company application in a folder named `ChatGPT-Company`. Keep the same `release-public-key.xml`. Set `update-settings.json` to schema `1`, repository `CubeixRop/chatgpt-company-releases`, the new three-part version, and `checkIntervalHours: 6`.
2. Remove chat data, sessions, profiles, caches, logs, credentials, and test data from the distribution. This publisher validates package integrity and layout; it does not replace a privacy audit of the app payload.
3. After all content and configuration changes, regenerate `PACKAGE-MANIFEST.json` and set its `version` to the same new version as `update-settings.json`. Its `files` array must list every package file except `PACKAGE-MANIFEST.json` itself, with a forward-slash relative `path`, exact integer `bytes`, and hexadecimal SHA-256 `sha256`. Include `app/ChatGPT.exe`, `primary-runtime/runtime.json`, `Start-Company.ps1`, `Company-Update.ps1`, `update-settings.json`, and `release-public-key.xml`. Do not reuse an older manifest or modify files after generating their hashes. The included `build_release.py` can regenerate the manifest and create the ZIP using an audited vendor baseline; its baseline must match the intended `app/` and `primary-runtime/` payload, and its informational app/runtime version labels must describe that payload. ZIP the `ChatGPT-Company` folder itself, including the root folder.
4. Prepare and verify the signed update metadata without contacting GitHub:

```powershell
.\Publish-CompanyRelease.ps1 -Repository 'CubeixRop/chatgpt-company-releases' -Version '1.2.0' -ZipPath 'C:\Build\company.zip' -PrepareOnly
```

Prepared files are saved in `prepared\1.2.0` next to these scripts. `company-update.json` wraps the UTF-8 payload and its RSA SHA-256 PKCS#1 signature as Base64; `release-metadata.json` describes the release. `-OutputDirectory` selects another output folder. Reusing that folder requires `-ReplacePreparedFiles`.

Upload a draft for review (the default):

```powershell
.\Publish-CompanyRelease.ps1 -Repository 'CubeixRop/chatgpt-company-releases' -Version '1.2.0' -ZipPath 'C:\Build\company.zip' -ReplacePreparedFiles
```

Use `-Publish` to publish after both assets upload successfully. Otherwise review and publish the draft through GitHub. To retry a partially uploaded draft, pass `-ReplaceExistingDraftAssets`; it replaces only that draft's expected ZIP and manifest assets. Published versions are immutable to this tool: use a new version. Keep versions increasing so existing installations offer the new update.

The GitHub asset name is always `ChatGPT-Company-<version>-win-x64.zip`, regardless of the local ZIP filename. Large ZIPs upload as a file stream; the tool does not load the archive into memory. Before signing or making any GitHub request, the tool verifies the package manifest's exact file inventory, byte lengths, SHA-256 hashes, required application files, and version when present. The ZIP must pin the requested repository and version, and its public key must match the private signing key. `PACKAGE-MANIFEST.json` inventories the files inside the ZIP; the separately signed `company-update.json` authenticates the complete ZIP. Rebuild both after any payload change.

## GitHub token

Provide a fine-grained token limited to the release repository with **Contents: read and write**. The script reads `GH_TOKEN` from the current process or asks for a hidden token at run time. It has no token command-line argument and writes no token file or log. Do not paste the token into commands, screenshots, issue reports, the ZIP, or GitHub release assets. `PrepareOnly` never requests a token or contacts GitHub.

The token and decrypted signing key necessarily exist in publisher-process memory while used. Windows DPAPI protects the saved private key, not a compromised Windows account. Public release ZIPs and manifests can be downloaded by anyone; include no company secrets. The signing key proves publisher origin; it does not encrypt a release.

## Offline verification

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Test-Publisher.ps1
```

Tests use temporary keys under this tools folder, never the production key. They cover signatures and tampering, version/repository/key/layout mismatches, missing or stale package manifests, exact inventory/size/hash checks, required application files, immutable prepared outputs, DPAPI key preservation, and draft defaults. They make no GitHub calls.
