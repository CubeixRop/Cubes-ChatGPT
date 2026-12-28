# Cube GPT 1.2.0 portable preview

[Windows](#windows) | [Android](#android) | [Try a tool](#on-demand-tools) | [Connect an MCP server](#connect-an-mcp-server) | [Troubleshooting](#troubleshooting)

This preview uses **two different tokens**, one for JarvisAI and one for OmniAI. Each token goes only to its own provider. The preview keeps its own chat history and does not import the [Windows 1.1.9](README.md#windows-119) key library.

## Get the preview

1. Sign in to GitHub and open the [verified 1.2.0 build with on-demand tools](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52271888935).
2. Under **Artifacts**, download `cube-windows-1.2.0` for Windows x64 or `cube-android-arm64-debug-1.2.0` for Android ARM64. Extract the downloaded ZIP.
3. Follow the steps for your device. If an artifact has expired, use a [newer successful Portable clients run](https://github.com/CubeixRop/Cubes-ChatGPT/actions?query=branch%3Aportable-shared-core) or the [source build instructions](https://github.com/CubeixRop/Cubes-ChatGPT/blob/portable-shared-core/portable/README.md).

<details>
<summary>Check the downloaded files (optional)</summary>

These SHA-256 hashes apply to the **extracted files** from run `52271888935`. In PowerShell, run `Get-FileHash .\desktop.exe` or `Get-FileHash .\app-debug.apk` in the extracted folder.

| File | SHA-256 |
| --- | --- |
| `desktop.exe` | `9141406adfb4331ff9aa3de9365dca097703352495f7d1a4f7dc94d3fe2cc461` |
| `app-debug.apk` | `4d08894a82ec537fefa52bd808e3741a86f878d0e661a36b6fe8aa8b65847b87` |

</details>

## Windows

1. Open the folder containing `desktop.exe`. Click the address bar, type `powershell`, then press **Enter**.
2. Paste the block below. Enter each token at its hidden prompt. The script passes tokens to the new app process without putting them in the command text or saving them as permanent Windows environment variables.

```powershell
$start = [System.Diagnostics.ProcessStartInfo]::new()
$start.FileName = (Resolve-Path .\desktop.exe).Path
$start.UseShellExecute = $false
try {
    foreach ($provider in 'JARVIS', 'OMNI') {
        $token = Read-Host "$provider token" -AsSecureString
        $start.EnvironmentVariables["CUBE_$provider"] = [System.Net.NetworkCredential]::new('', $token).Password
    }
    [void][System.Diagnostics.Process]::Start($start)
} finally {
    Remove-Variable start, token -ErrorAction SilentlyContinue
}
```

3. After **Checking both catalogs...**, look for a model ID and a catalog count. `2/2 catalogs` means both providers returned model lists. Type `No tools: reply with the word ready.` and choose **Send**.

For a new conversation, set `$env:CUBE_CHAT = 'second-chat'` before running the block. To request a particular model, also set `CUBE_MODEL` to its exact catalog ID. The default workspace is empty. Set `CUBE_ROOT` only for a source folder whose filenames and selected excerpts you want to share with the model.

## Android

1. On an **ARM64 phone running Android 8.0 or later**, open the extracted `app-debug.apk` and follow Android's install prompts. This is a debug build.
2. Open **Cube GPT**. Enter the JarvisAI and OmniAI tokens in their respective fields. Leave **Catalog model (optional)** blank to let the app choose an available model, or enter a model ID from a provider catalog.
3. If you have an [MCP config](#connect-an-mcp-server), tap **Import MCP config (optional)** before connecting. You can skip this for ordinary chat.
4. Tap **Connect both providers**. Once the model and catalog count appear, send `No tools: reply with the word ready.`

The selected model stays with the conversation. A request can switch providers only if the other catalog lists that same model. Chat history and tool results are stored locally; enter the provider tokens again on the next launch.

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
| `Set separate provider credentials` | Both fields must be filled with different tokens. On Windows, launch from the PowerShell block each time. |
| `Model absent from catalogs` | Check the exact model ID or leave the optional model blank. |
| `Saved model unavailable` | Restore access to the saved model. On Windows, a new `CUBE_CHAT` lets you choose a different model. |
| `MCP ... discovery failed` | Confirm the real server URL, exact tool names and support for unauthenticated Streamable HTTP. Local stdio commands are unsupported. |
| `Tool menu too large` | Ask for a single tool using `@server/tool`. The combined schema limit is 480 tokens. |
