# Small uploads for root-only company updates

`raw_zip_release.py` reuses the exact compressed app/runtime records from the public **1.1.0** release. It uploads only new generated root records, a central directory, and a reconstruction recipe. The GitHub runner downloads the public baseline, assembles the exact target ZIP without recompressing anything, checks its signed SHA-256, then streams the ZIP into an existing draft release. It never publishes a release.

The helper pins the public repository, baseline byte count/SHA-256, and release signing public key. No extra Python packages or stored GitHub secrets are required. The workflow uses its temporary `github.token` with repository Contents write access. It sends credentials only to the pinned GitHub API/upload hosts and removes authorization on every asset-download redirect.

## Prepare locally

Freeze the new bundle first. Update the root updater/version files and regenerate its complete `PACKAGE-MANIFEST.json` after the privacy audit. Keep all 20,369 app/runtime files unchanged. The builder checks that the complete vendor manifest equals 1.1.0 and that all generated root file hashes match their new manifest. The signing public key must remain unchanged. Root inventory must preserve every baseline file; only the reviewed additions `Company-ProfileRepair.ps1`, `Repair-InstalledChatGPT.ps1`, and `START-REPAIRED-CHATGPT.cmd` are permitted. Each addition is covered by the complete package manifest and its hash checks.

```powershell
python .\raw_zip_release.py prepare `
  --baseline 'C:\Users\cubei\Downloads\ChatGPT-Company-1.1.0-win-x64.zip' `
  --root-files 'C:\Build\1.1.1\ChatGPT-Company' `
  --version 1.1.1 `
  --output-dir 'C:\Build\1.1.1-raw-release'
```

Output includes the final local ZIP plus `roots.patch.zip`, `central-directory.bin`, and `recipe.json`. The target preserves each baseline vendor local header and compressed payload byte for byte. The recipe records bounded raw spans; the central directory is generated locally and copied exactly by the runner. Different operating systems or zlib versions therefore produce the same target bytes.

Sign the resulting target ZIP using `Publish-CompanyRelease.ps1 -PrepareOnly`. The target signed manifest remains the source of trust for its version, repository, filename, byte count, and SHA-256.

```powershell
.\Publish-CompanyRelease.ps1 `
  -Repository 'CubeixRop/chatgpt-company-releases' -Version '1.1.1' `
  -ZipPath 'C:\Build\1.1.1-raw-release\ChatGPT-Company-1.1.1-win-x64.zip' `
  -OutputDirectory 'C:\Build\1.1.1-signature' -PrepareOnly
```

Create an ordinary draft tagged `v1.1.1` and upload these four small assets: the signed `company-update.json`, `recipe.json`, `roots.patch.zip`, and `central-directory.bin`. Record the draft's numeric release ID returned by the GitHub API; untagged drafts cannot reliably be found through the tags endpoint.

## Assemble in GitHub

Commit the helper as `tools/raw_zip_release.py` and copy `github-workflow/assemble-patched-release.yml` to `.github/workflows/assemble-patched-release.yml` on `main`. Dispatch **Assemble signed company release ZIP** with `version` (`1.1.1`) and numeric `release_id`.

The job checks the exact draft ID/tag/repository, verifies the RSA SHA-256 PKCS#1 signed target manifest, downloads the pinned baseline through the public asset URL, validates all raw spans and hashes, assembles the target, and verifies its final signed hash before uploading. It also checks GitHub's uploaded asset state, byte count, and SHA-256 digest, then reads them back from the release. The release remains a draft for publisher review.

The workflow refuses an existing target ZIP; it never overwrites release assets. If a run failed after leaving a partial asset, inspect and delete only that incomplete draft asset before retrying. Published 1.1.0 is never changed.

## Offline checks

```powershell
python -m unittest -v test_raw_zip_release.py
```

Tests use small local ZIPs and a deterministic fake RSA key. They cover exact target reconstruction and preservation of vendor compressed bytes; changed root/vendor manifests; altered signatures, patches, baseline bytes, central directories, and recipe bounds; unsafe download URLs; authorization removal on redirects; release-ID draft lookup; and streaming-upload digest validation. No network requests, real credentials, or production private keys are used.

This focused builder intentionally accepts only the baseline's ordinary ZIP format: no encryption, data descriptors, ZIP64, extra fields, comments, symbolic links, or alternate root layout. It is for root-only updates based on the pinned 1.1.0 vendor payload. A vendor/runtime change requires a new full release build and a new reviewed baseline.
