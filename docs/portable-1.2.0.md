# Cube GPT 1.2.0 for Windows and Android

> Using 1.2.2? Open the new [Android tutorial](portable-1.2.2.md#android) or [Windows PC tutorial](portable-1.2.2.md#windows). The steps below are for 1.2.0.

[Windows](#windows) | [Android](#android) | [Try a tool](#on-demand-tools) | [Connect an MCP server](#connect-an-mcp-server) | [Troubleshooting](#troubleshooting)

## Download

Choose your device below. These are direct downloads from the [public 1.2.0 release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.0). You do not need a GitHub account or a compiler.

| Device | Download |
| --- | --- |
| Windows x64 | [Cube-GPT-1.2.0-windows-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.0/Cube-GPT-1.2.0-windows-x64.exe) |
| Android 8.0+ ARM64 | [Cube-GPT-1.2.0-android-arm64.apk](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.0/Cube-GPT-1.2.0-android-arm64.apk) |

The standalone app has its own local chat history. It runs alongside the [managed Windows 1.1.9 app](README.md#windows-119), which uses a separate update channel.

<details>
<summary>Verify the download (optional)</summary>

Compare the file hash with [SHA256SUMS.txt](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.0/SHA256SUMS.txt). For example, in PowerShell open the download folder and run `Get-FileHash .\Cube-GPT-1.2.0-windows-x64.exe`.

| File | SHA-256 |
| --- | --- |
| Windows EXE | `a154c638cdc176b5493c583161ffece7bfb5dc3d7954bd0a802447258e800de0` |
| Android APK | `61b0fd24484605ce4fbd2f6e93ba814bf395aa808593ed9c0dc1c56115f90ca5` |

Android release certificate SHA-256: `6e4eb00029b4420b886ec954f9071c186eba2a96dd7d02dd8dea30e78fbce251`.

</details>

## Windows

1. Open `Cube-GPT-1.2.0-windows-x64.exe`. Windows may show an unknown publisher because the EXE is not Authenticode signed.
2. Enter your own **JarvisAI API key** and **OmniAI API key** in the blank, masked fields. Leave **Catalog model (optional)** blank for automatic selection or enter an exact catalog ID.
3. Click **Connect both providers**. When the model and catalog count appear, type `No tools: reply with the word ready.` and click **Send**.

No PowerShell setup is needed. If you already set `CUBE_JARVIS` and `CUBE_OMNI` locally, you can explicitly choose the environment option. Set `CUBE_CHAT` before launching to use a different conversation. The default workspace is empty. Only set `CUBE_ROOT` for a source folder whose filenames and selected excerpts you want to share with the model.

## Android

1. Download the APK on your phone. Open it from **Downloads** and tap **Install**. If Android asks, allow the browser or file manager you used to install this APK.
2. Open **Cube GPT**. Enter your own **JarvisAI API key** and **OmniAI API key**. Leave **Catalog model (optional)** blank to choose automatically, or enter an exact model ID.
3. If you have an [MCP config](#connect-an-mcp-server), tap **Import MCP config (optional)** before connecting. Skip this for ordinary chat.
4. Tap **Connect both providers**. Once you see the model and catalog count, send `No tools: reply with the word ready.`

If you have a debug build, its signing key differs from the release key. Save anything you need before uninstalling that build, because uninstalling removes its local data.

## How keys and history work

Each provider receives only its own key. The app stores chat history and tool results locally and asks for keys again on the next launch. `2/2 catalogs` means both providers returned model lists. The selected model stays with the conversation. A request can switch providers only if the other catalog lists the same model.

## On-demand tools

Try these messages one at a time. The current message selects which tools the model may use. Selection does not force a call.

| Send this | What to expect |
| --- | --- |
| `No tools: explain what a URL is.` | A direct answer with no tool or MCP requests. |
| `Use browser_fetch to read https://example.org/ and give me the page title.` | The text fetcher is available without launching Chromium. |
| `Use code_search to find where Session is defined in the repository.` | A focused source search if you configured a workspace on Windows. |

Cube offers at most three tools per turn. A follow-up answer cannot start another round of tools. Prior messages, web pages and tool output cannot activate an MCP server.

## Connect an MCP server

MCP (Model Context Protocol) connects Cube to tools provided by a service. Use a **Streamable HTTP** endpoint that requires no client credentials. You need its URL and the exact tool names it exposes.

1. Create a UTF-8 file named `mcp.json` (up to 64 KiB). Replace the example URL and tool names with your service's values. `weather.example` is a placeholder.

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

2. **Windows:** After the first launch, close Cube, open `%LOCALAPPDATA%\CubePortable` in File Explorer, save `mcp.json` there and relaunch. **Android:** Choose **Import MCP config (optional)** on the connection screen, select the file and connect.
3. Ask `Check local weather in Oslo`. The phrase `local weather` activates discovery of `forecast`. To select a tool directly, send `@weather/alerts Oslo`. An empty list means the tool needs an explicit mention.
4. Send `Thanks`. The previous weather request does not activate the server again. If you request the same tool within five minutes, Cube can reuse its cached definition.

To disconnect the service, remove `mcp.json` on Windows or use **Remove MCP config** on the Android connection screen, then reconnect.

## Troubleshooting

| Message or symptom | What to check |
| --- | --- |
| `Set separate provider credentials` | Use your own two distinct API keys, one for each provider. Both fields start blank on every launch. |
| `Model absent from catalogs` | Check the exact model ID or leave the optional model blank. |
| `Saved model unavailable` | Restore access to the saved model. On Windows, a new `CUBE_CHAT` lets you choose a different model. |
| `MCP ... discovery failed` | Confirm the real server URL, exact tool names and support for unauthenticated Streamable HTTP. Local stdio commands are unsupported. |
| `Tool menu too large` | Ask for a single tool using `@server/tool`. The combined schema limit is 480 tokens. |
