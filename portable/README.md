# Cube GPT standalone clients

[Android and Windows setup](../docs/portable-1.2.4.md) | [Previous 1.2.3 guide](../docs/portable-1.2.3.md)

Windows and Android share `src/lib.rs`, `context.rs`, `tools.rs`, `mcp.rs` and `images.rs`. This development target is separate from the signed Windows updater. It does not import managed profiles.

## Windows

Use stable Rust with the Windows C++ build tools. At sign-in, click **Add API key**, choose JarvisAI **or** OmniAI, enter your key and confirm **Add API key**. Click **Load models**, pick an ID from **Model catalog**, then click **Connect**. A second, distinct key is optional. Only configured providers are queried, and only models from their returned catalogs can be used. If `CUBE_JARVIS` or `CUBE_OMNI` is set, you can explicitly connect using environment credentials. Catalog requests start when you choose to load models. Optionally set `CUBE_MODEL` to preselect an ID only if the catalog returns it and `CUBE_CHAT` to a new conversation ID. Run `cargo run --locked --release --features pc --bin desktop`. The selected model persists per conversation. If only one catalog lists it, only that endpoint is eligible. Failover stops once text is delivered.

The default empty workspace is under `%LOCALAPPDATA%/CubePortable`. Only point `CUBE_ROOT` at a trusted, shareable source folder: filenames and matching snippets can go to either provider. `CUBE_TRUST_CHECKS=1` enables executable Cargo checks in that folder. Do not enable for untrusted repositories. Browser interactions require Chromium (`CUBE_CHROME` can specify the executable). History is stored in local SQLite, including tool results. Keys are not saved by this client.

## Android

**Updates since 1.2.4:** Install this signed APK once over an older standalone installation. Each new app launch checks public stable releases once, with no interval or cooldown. Returning from another screen or rotating the device does not start another check. Offline checks can be retried manually or on the next launch. Use **Customize → Check for updates** for an immediate check or switch off **Automatic updates**. Updates download to private cache. Tap **Install** after verification, allow installs from Cube GPT if asked, and confirm in Android. Reopen Cube GPT after installation. **Later** hides the home prompt for one day; Customize still offers the download.

For publishers: use a stable `vMAJOR.MINOR.PATCH` release, `versionCode = major * 10000 + minor * 100 + patch` (two digits each for minor and patch), and `Cube-GPT-MAJOR.MINOR.PATCH-android-arm64.apk` with its GitHub SHA-256 asset digest. After verifying a public release, refresh `docs/android-updates.json` on `portable-shared-core` with its stable Android release and exact GitHub asset fields. It is used only when GitHub rate-limits release discovery. Android does not use the managed Windows Latest pointer. The package, increasing version, original release certificate and digest must all match. No provider key is involved.

**Android 1.2.3:** In ChatGPT Work or Codex tap **Effort** in the header or **+ → Model effort**. Tap a stop or drag between Low, Medium, High, Extra High, Max and Ultra. Tap **∞** for Persistent; the reset arrow returns to **Auto**. Tap outside to dismiss. This is saved per chat on the device. The model link opens connection settings. This control changes the next text or voice request, including any tool follow-up, without changing the pinned model or the 800-output-token cap.

Auto lets the provider decide and omits `reasoning.effort`. Catalog entries with explicit supported levels restrict the available controls and eligible routes. For ID-only entries, manual levels are requests, not a guarantee of model support. If the provider rejects an override, reset to Auto before sending again.

See the [mobile walkthrough](../docs/portable-1.2.2.md#android). The first screen is the chat. Use the workspace name at the top to switch between **ChatGPT Work** and **Codex**. Use **+ → Connect → Add API key** to supply a JarvisAI or OmniAI API key in the existing connection flow. One is enough. The drawer shows local chats before connecting.

### Build from source

Install JDK 17, Gradle 8.9, Android SDK 35 and NDK r27d, configure `ANDROID_HOME` and `ANDROID_NDK_HOME`, and run `rustup target add aarch64-linux-android` and `cargo install cargo-ndk --version 4.1.2 --locked`. From Windows run `./android.ps1`. This generates Kotlin bindings, builds the arm64 library and assembles `android/app/build/outputs/apk/debug/app-debug.apk`. Enter your API key on the device. The installable debug APK is for testing. The CI artifact `cube-android-arm64-unsigned-1.2.4` is the non-debug release build for offline signing. Do not install or distribute that unsigned file.

### Android release APK

The release file is a standalone `Cube-GPT-1.2.4-android-arm64.apk` for Android 8.0 or later. On the signing machine, download the **unsigned** candidate from a successful build, verify the extracted SHA-256 against that run and use Android SDK Build Tools 35.0.0. Use the same private Android release keystore and alias for every upgrade. Keep the keystore outside the repository. The original Windows signing account can use its DPAPI-protected password file. For a recovered keystore, omit `-PasswordFile` and enter the recovery password at the `apksigner` prompt.

```powershell
$publisher = Join-Path $env:LOCALAPPDATA 'CubePortable-Publisher'
./sign-android.ps1 -Apk .\app-release-unsigned.apk -Keystore "$publisher\release.p12" -KeyAlias cube-gpt-android -PasswordFile "$publisher\release-password.dpapi"
```

The script verifies the Android signing certificate SHA-256 (`6e4eb00029b4420b886ec954f9071c186eba2a96dd7d02dd8dea30e78fbce251`) before saving the APK. Keep a separate encrypted recovery copy of the keystore. The Windows-protected password file alone will not work on a new PC. The debug APK uses a different identity; it cannot update a release install. Use an isolated test device for debug builds.

## Images

Open **Images** in Android or Windows. When the selected provider is OmniAI, the shared core sends the prompt to OmniAI's `/v1/images/generations` with `openai/gpt-image-2.6-flare`, independently of the conversation model. A conversation assigned to JarvisAI uses the Responses image-generation tool of the selected catalog model even if an OmniAI key is present. Provider image access is required. Android saves the result in its local Library; Windows shows the result in the Images tab. Image prompts do not include chat history or project files.

## On-demand tools and MCP

The local router reads only the new user message. Ordinary chat has no active tools, does not scan workspace contents and makes no MCP requests. The model sees one fixed `use_tool` dispatcher with `tool_choice: none` until something matches. The input then includes only the selected descriptions and argument schemas (up to three tools, 480 serialized tokens total). Follow-ups disable the dispatcher. Say `no tools` to skip routing, or use an exact built-in name such as `code_search`, `read_lines` or `browser_fetch` if automatic routing misses an intent.

To add Streamable HTTP MCP servers, save `mcp.json` next to the history database (`%LOCALAPPDATA%\CubePortable\mcp.json` on Windows) and reconnect. On Android, choose **+ → Connect → Import MCP config (optional)** before connecting. The **Explore → Plugins** screen lists installed aliases and built-ins. Example using a placeholder URL; substitute your service's URL and exact tool names:

```json
{
  "mcpServers": {
    "weather": {
      "url": "https://weather.example/mcp",
      "tools": {
        "forecast": ["local weather", "weather forecast"],
        "alerts": []
      }
    }
  }
}
```

`Check local weather in Oslo` selects `forecast`. `@weather/alerts Oslo` selects `alerts`. An empty phrase list means explicit selection only. `@weather` is shorthand for a single-tool server. Explicit mentions override phrase matching across servers. Matching ignores case and punctuation between words. Neither history nor tool results trigger discovery.

Only local routing metadata is read on connect. Cube initializes matching servers on demand, searches up to four `tools/list` pages and caches only selected schemas in the conversation for five minutes. Use HTTPS (loopback HTTP is also supported for local testing). Responses can be JSON or SSE. The client sends no provider authentication headers to MCP servers. This version supports text and structured results from Streamable HTTP servers that do not require client credentials. It does not launch stdio subprocesses. A failed tool call is not replayed.

## Verification and scope

`cargo test --locked --features pc --lib -- --nocapture` uses loopback fixture catalogs and Responses streams. Run `cargo test --locked --features pc --lib javascript -- --ignored` for the headless JavaScript fixture. For live cache verification, explicitly run `cargo test --locked --lib live_cache -- --ignored --nocapture` with a fresh local `CUBE_JARVIS` or `CUBE_OMNI` key. It sends two small synthetic prompts and requires a positive cached token count on the second response. For a one-core context benchmark run `./bench.ps1`. GitHub Actions defines Windows and Android artifact builds. No provider credentials are required in CI.

The gate uses local o200k token estimates over JSON. A maximum of two generations share 4000 input and 800 output tokens, with space reserved for a tool result. Actual provider tokenization and cache eligibility may differ. Check `usage.input_tokens_details.cached_tokens` in stored events. A retry can incur additional provider usage. Older notes are rolling extracts. Workspace search uses sparse term vectors over a bounded sample, not neural embeddings. Diff summaries use Git hunk headers. Static HTML extraction prefers the largest main/article. Android has no provisioned Chromium, Git or Cargo runtime. Imported photos stay in the local Library. Chat image input and live-provider validation are outstanding.

