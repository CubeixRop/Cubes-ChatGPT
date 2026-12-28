# Cube GPT 1.2.0 portable preview

Windows and Android share `src/lib.rs`, `context.rs` and `tools.rs`. This development target is separate from the signed Windows updater. It does not import managed profiles.

## Windows

Use stable Rust with the Windows C++ build tools. Set separate `CUBE_JARVIS` and `CUBE_OMNI` environment variables locally. Optionally set `CUBE_MODEL` to an exact catalog ID and `CUBE_CHAT` to a new conversation ID. Run `cargo run --locked --release --features pc --bin desktop`. The selected model persists per conversation. If only one catalog lists it, only that endpoint is eligible. Failover stops once text is delivered.

The default empty workspace is under `%LOCALAPPDATA%/CubePortable`. Only point `CUBE_ROOT` at a trusted, shareable source folder: filenames and matching snippets can go to either provider. `CUBE_TRUST_CHECKS=1` enables executable Cargo checks in that folder. Do not enable for untrusted repositories. Browser interactions require Chromium (`CUBE_CHROME` can specify the executable). History is stored in local SQLite, including tool results. Keys are not saved by this client.

## Android

Install JDK 17, Gradle 8.9, Android SDK 35 and NDK r27d, configure `ANDROID_HOME` and `ANDROID_NDK_HOME`, and run `rustup target add aarch64-linux-android` and `cargo install cargo-ndk --version 4.1.2 --locked`. From Windows run `./android.ps1`. This generates Kotlin bindings, builds the arm64 library and assembles `android/app/build/outputs/apk/debug/app-debug.apk`. Enter separate credentials on device. The debug APK is not a signed distribution release.

## Verification and scope

`cargo test --locked --features pc --lib -- --nocapture` uses loopback fixture catalogs and Responses streams. Run `cargo test --locked --features pc --lib javascript -- --ignored` for the headless JavaScript fixture. For live cache verification, explicitly run `cargo test --locked --lib live_cache -- --ignored --nocapture` with new local provider credentials. It sends two small synthetic prompts and requires a positive cached token count on the second response. For a one-core context benchmark run `./bench.ps1`. GitHub Actions defines Windows and Android artifact builds. No provider credentials are required in CI.

The gate uses local o200k token estimates over JSON. A maximum of two generations share 4000 input and 800 output tokens, with space reserved for a tool result. Actual provider tokenization and cache eligibility may differ. Check `usage.input_tokens_details.cached_tokens` in stored events. A retry can incur additional provider usage. Older notes are rolling extracts. Workspace search uses sparse term vectors over a bounded sample, not neural embeddings. Diff summaries use Git hunk headers. Static HTML extraction prefers the largest main/article. Android has no provisioned Chromium, Git or Cargo runtime. Image input, image generation and live-provider validation are outstanding.

