# Cube GPT 1.2.2 for Android and Windows

[Download](#download) · [Android phone](#android) · [Windows PC](#windows) · [Codex projects](#work-with-code) · [Tools](#on-demand-tools) · [Troubleshooting](#troubleshooting)

## Download

| Device | Standalone download | First screen |
| --- | --- | --- |
| Android 8.0+ phone or tablet, ARM64 | [Cube-GPT-1.2.2-android-arm64.apk](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-android-arm64.apk) | Chat with a **+** button |
| Windows PC, x64 | [Cube-GPT-1.2.2-windows-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-windows-x64.exe) | Two blank API key fields |

**One key is enough.** Enter your own JarvisAI **or** OmniAI API key in the matching field. To use both providers, supply two different keys. The app keeps keys in memory. Each device has its own local history.

**Load models** contacts only the providers you configured. The picker lists the exact model IDs they return, with duplicates removed. For example, if the catalog lists 6.3 Astra but not 6.1 Sol, only 6.3 Astra will appear from that pair. Actual availability depends on your account. Choose **Change provider keys** to go back and reload the list.

[Release notes](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.2) · [SHA-256 checksums](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/SHA256SUMS.txt) · [Previous 1.2.0 guide](portable-1.2.0.md) · [Managed Windows 1.1.9 guide](README.md#windows-119)

## Android

1. Download the [signed Android APK](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-android-arm64.apk) on your ARM64 phone or tablet (Android 8.0 or newer). Open it from **Downloads** and tap **Install** or **Update**. If Android asks, allow installation from the browser or file manager you used. To keep your signed 1.2.0 history, update in place. Uninstalling deletes local app data.
2. Open Cube GPT. The upper-left menu opens your conversations. The workspace button switches between **ChatGPT Work** and **Codex**. The top-right button starts a new chat.
3. Tap **+ → Connect** beside the message box or **CG** in the sidebar. Enter your **JarvisAI API key** or **OmniAI API key**. Leave the other field blank and tap **Load models**. Choose an ID from **Model catalog**, then tap **Connect**.
4. Check the selected model under the header. Try `No tools: reply with the word ready.` Tap the blue arrow to send. A draft you wrote before connecting will still be there. The microphone dictates a draft. The blue waveform uses Android speech recognition, sends the spoken request and reads the reply aloud on supported devices.
5. Tap **CG** in the sidebar to see the model and catalog count or disconnect. With one key, `1/1 catalog` means setup succeeded. After the app process exits you can still read local history, then reconnect to send.

![Android sidebar with CG button and the blank Connect form](mobile-1.2.2/mobile-connect.png)

![Android home, workspace switcher and searchable local conversations](mobile-1.2.2/mobile-chat.png)

To use a different model, disconnect and start a new chat before loading the catalog again. A chat keeps its model on later visits. Each provider receives only its own key. With two keys, an eligible request can retry once on the other provider, only for the same model ID and before any response text appears.

### Work with code

1. Tap the workspace button, then **Codex**. A checkmark shows the current workspace. Text drafts, source copies and previous messages are separate from ChatGPT Work.
2. Choose **Add project files → Choose source file**. Use Android’s file picker to select a source file. Repeat to add more. Or open **Projects → New project** to name a separate Codex chat first. If you already have projects, use the **+** in Projects.
3. Try `Review the selected source for bugs and show a small patch.` For targeted questions, try `Read lines 1 to 20 of Example.py` or `Find references to cube in the source`. Tap **Copy code** above a code block to use it elsewhere.
4. Reopen a project in **Projects**. Use **Project files** or **+ → Project files** to remove a copy. The original on your device is untouched.

![Codex project, sample code with Copy code, and the workspace menu at night](mobile-1.2.2/mobile-codex.png)

Codex is Cube GPT’s coding workspace using your catalog model. It searches, reads and proposes changes. It does not launch the OpenAI Codex CLI, execute code or edit your phone’s files. Choose files you are comfortable sharing with the selected provider: names and relevant excerpts can be sent. Removing a copy does not erase excerpts already in a conversation.

Each project accepts 16 UTF-8 source files, up to 512 KiB each and 2 MB total. Supported extensions: `rs`, `kt`, `java`, `py`, `cs`, `md`, `ts`, `tsx`, `js`, `c`, `cpp`, `h`, `go`, `css`, `html`, `swift`. Adding the same name replaces its local copy.

### Sidebar

- **Search** filters the last 60 conversations in the current workspace by the latest question. Opening one loads up to 100 turns; the full history stays in local SQLite.
- **Images** opens a template gallery. Choose a starting style or describe an image and tap the arrow. Your selected provider model must support the image-generation tool. Providers may charge separately for images.
- **Library** holds generated images, imported photos and bookmarked replies. Tap an item to favorite it. Importing a photo adds it to this device’s library.
- **Customize** switches workspaces, shows or hides the three starter suggestions and opens connection settings.
- **Projects** opens your local Codex workspaces. **Remote** opens the HTTPS home page of an existing remote desktop service in your browser. It does not pair automatically with the Windows application.
- **Explore** offers prompt starters and calendar reminders. **Plugins** lists built-ins and your configured MCP servers. Before connecting, use **Import MCP config** with [this JSON format](#connect-an-mcp-server). Say `no tools` to skip tool discovery for a message.

## Windows

1. Download [Cube-GPT-1.2.2-windows-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-windows-x64.exe) and open it from **Downloads**. To upgrade from standalone 1.2.0, close the old app and launch the new EXE under the same Windows account. The EXE is not Authenticode signed. See [Verify the files](#verify-the-files) to compare its hash.
2. Enter one **JarvisAI API key** or **OmniAI API key**. Leave the other field blank. Click **Load models**, pick an ID from the **Model catalog** dropdown, then click **Connect**.
3. Look for the model ID and `1/1 catalog` if you entered one key. Type `No tools: reply with the word ready.` in **Message Cube**. Click **Send** or press **Enter**. A streamed reply confirms the model answered.
4. Close and reopen the app to change connection settings. The desktop transcript shows this session’s messages; the app uses saved conversation history for context. The workspace dropdown and project picker shown above are Android controls.

![Windows setup diagram: one key, Load models, choose a catalog ID, Connect](mobile-1.2.2/windows-setup.png)

### Choose a different model or source folder on PC

An existing conversation keeps its saved model. To use a different one without losing your old chat, close Cube GPT, open PowerShell in the directory containing the EXE and run:

```powershell
$env:CUBE_CHAT = 'project-notes'
.\Cube-GPT-1.2.2-windows-x64.exe
```

Load the catalog again and choose a model. Use the same `CUBE_CHAT` value to resume that history. To work with code, set `$env:CUBE_ROOT` to a source folder **before** launching the EXE. Try `Find references to Session in the source.` Filenames and relevant excerpts can go to the connected provider. Close that PowerShell window and launch the EXE normally to return to the default chat.

Windows stores history in `%LOCALAPPDATA%\CubePortable\history.db`. If you already set `CUBE_JARVIS` or `CUBE_OMNI` for the process, you can choose **Load models using environment credentials**. `CUBE_MODEL` only preselects a model if its exact ID appears in the returned catalog.

## On-demand tools

Try these messages one at a time. The current message selects which tools the model may use. Selection does not force a call.

| Send this | What to expect |
| --- | --- |
| `No tools: explain what a URL is.` | A direct answer with no tool or MCP requests. |
| `Use browser_fetch to read https://example.org/ and give me the page title.` | The text fetcher is available without launching Chromium. |
| `Use code_search to find where Session is defined in the repository.` | A focused source search in a selected Android Codex project or configured Windows workspace. |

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

2. **Windows:** After the first successful connection, close Cube, open `%LOCALAPPDATA%\CubePortable` in File Explorer, save `mcp.json` there and relaunch. **Android:** While disconnected, tap **+ → Connect → Import MCP config (optional)**, select the file and connect. Open **Explore → Plugins** to see installed aliases.
3. Ask `Check local weather in Oslo`. The phrase `local weather` activates discovery of `forecast`. To select a tool directly, send `@weather/alerts Oslo`. An empty list means the tool needs an explicit mention.
4. Send `Thanks`. The previous weather request does not activate the server again. If you request the same tool within five minutes, Cube can reuse its cached definition.

To disconnect the service, remove `mcp.json` on Windows or use **Remove MCP config** on the Android connection screen, then reconnect.

## Troubleshooting

| Message or symptom | What to check |
| --- | --- |
| Android shows chat but no key fields | Tap **+ → Connect** beside the message box. Your draft stays in place. |
| App conflicts with another Android package | Debug builds use a different signer. Save anything you need before uninstalling a debug build. |
| `No catalog available` | Check your key and network connection. `1/2 catalogs` means only one of two configured providers returned a list. |
| `Use a different API key for each provider.` | Clear the duplicate. One key in its matching field is enough. |
| My model is missing | Choose **Change provider keys**, check the key is in the matching field, then **Load models** again. Only returned IDs are available. |
| `Saved model unavailable` | Use a key with access to that model or start a new conversation. On Android use the top-right new chat button before connecting. On Windows use a new `CUBE_CHAT` value. |
| MCP discovery failed | Check the URL, exact tool name and support for unauthenticated Streamable HTTP. |

## Verify the files

Download [SHA256SUMS.txt](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/SHA256SUMS.txt). In PowerShell, in your download folder, run `Get-FileHash .\Cube-GPT-1.2.2-windows-x64.exe -Algorithm SHA256` or substitute the APK filename. Compare the full SHA-256 hash with the entry for that file.

| File | SHA-256 |
| --- | --- |
| Android APK | `952ffe65555c32c0ce850f4042624164322a91823961646f507dbfa389e223da` |
| Windows EXE | `9f2274faff0b10a8149e99dbd7fc5a7b261c96b1b3ea922a8ef59063ef66e690` |

Android package: `dev.cube.portable`, version code `10202`. Release certificate SHA-256: `6e4eb00029b4420b886ec954f9071c186eba2a96dd7d02dd8dea30e78fbce251`.

[Build and emulator tests](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52339273764) · [Signed Android upgrade check](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52353991762)

Android screenshots show sample local conversations. Provider tests used local fixtures. Live responses, image availability and prompt caching depend on your provider and model.
