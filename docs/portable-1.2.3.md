# Cube GPT on Android and Windows PC

| Device | Download | Tutorial |
| --- | --- | --- |
| Android 8.0 or later, ARM64 | [Android 1.2.3 · signed APK](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.3/Cube-GPT-1.2.3-android-arm64.apk) | [Connect on Android](#android) · [Adjust effort](#model-effort) · [Use Codex](#codex-projects) |
| Windows PC, x64 | [Windows 1.2.2 · portable EXE](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-windows-x64.exe) | [Connect on PC](#windows-pc) · [Start a separate chat](#another-pc-chat) |

**You need one JarvisAI or OmniAI API key.** Use its matching field and leave the other blank. The model list comes from your provider. Keys stay in memory. Reconnect if the app has exited. Each device keeps its own chat history.

## Android

1. Open [Cube-GPT-1.2.3-android-arm64.apk](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.3/Cube-GPT-1.2.3-android-arm64.apk) from **Downloads**. If prompted, allow your browser or file manager to install the APK. Tap **Install**, or **Update** if you already have the signed app. Keep the old app installed to retain your data.
2. Open Cube GPT. Tap **+ → Connect** beside the message box. You can also open the top-left menu and tap **CG** at the bottom, as shown below.
3. Enter **one** provider key and tap **Load models**. Choose an ID from **Model catalog**, then tap **Connect**. Check that your model appears under the header.
4. Type `No tools: reply with the word ready.` and tap the blue arrow. A reply confirms the connection. If the app only shows your old chats after a restart, repeat steps 2–3.

![Android 1.2.3: open the menu, tap CG, fill one key field and tap Load models.](mobile-1.2.3/connect.png)

### Model effort

Tap **Effort** at the top right, or **+ → Model effort**. If you already set a level, tap its name instead. With all six levels available, the dots run from **Low** through **Medium**, **High**, **Extra High**, **Max** and **Ultra**. Tap a dot or drag the slider.

- **Persistent:** tap **∞**. Tap it again in the open panel to go back to your previous choice.
- **Auto:** tap the reset arrow. This lets the provider choose. Use it if the provider rejects a level.
- Tap outside the panel to close it. The next message uses that setting in this chat. A new chat starts on Auto. The available levels depend on the selected model.

![Android effort control showing Medium, Persistent and the reset arrow in night mode.](mobile-1.2.3/effort-controls.png)

### Codex projects

1. Tap the workspace name at the top and select **Codex**. Your ChatGPT Work draft stays in its own conversation.
2. Tap **Add project files → Choose source file**. Choose a file you can share with the model. Cube keeps a private copy and may send relevant excerpts to your provider.
3. Ask `What does this file do? Cite two lines that explain it.` Use **Copy code** to copy a proposed change. Reopen the project from **Projects**. Removing the copy leaves the original file on your phone.

![Switch to Codex, add project files and select a source file in Android.](mobile-1.2.3/codex.png)

## Windows PC

1. Download [Cube-GPT-1.2.2-windows-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/Cube-GPT-1.2.2-windows-x64.exe). Close any older standalone instance, then open the EXE from **Downloads** under the same Windows account. The PC version opens directly on the key form.
2. Enter a **JarvisAI API key** or **OmniAI API key**. Click **Load models**, select an ID in **Model catalog**, then click **Connect**. **Change provider keys** takes you back to the key form.
3. With one key, look for your chosen ID and `1/1 catalog`. In **Message Cube**, type `No tools: reply with the word ready.` Press **Enter** or click **Send**. The reply appears in the conversation as it arrives.

![Windows setup diagram: one provider key, the model catalog, Connect, and a first message in Message Cube.](mobile-1.2.3/windows.png)

### Another PC chat

An existing chat keeps its model. To try a different model or work in another folder, close the app, open PowerShell in **Downloads**, and run:

```powershell
$env:CUBE_CHAT = 'project-notes'
.\Cube-GPT-1.2.2-windows-x64.exe
```

Use the same chat name next time to resume its history. To review code, set `$env:CUBE_ROOT` to a source folder before starting the EXE, for example `$env:CUBE_ROOT = 'C:\Projects\Example'`. Your provider may receive file names and relevant excerpts. Close that PowerShell window and launch normally to return to the default chat. PC history lives in `%LOCALAPPDATA%\CubePortable\history.db`. The effort slider and workspace switcher in the Android illustrations are phone controls.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| No key fields on Android | Tap **+ → Connect** or open the sidebar and tap **CG**. |
| No models appear | Check the connection and the key’s provider, then load again. Only IDs returned for your account appear. |
| An effort request fails | Tap the current level, reset to **Auto**, then send again. |
| You want a different model | Start a new chat and reconnect. On Windows, use [another chat name](#another-pc-chat). |
| You need the next Android version | Install its signed APK over this one. Android 1.2.3 uses manual upgrades. |

[On-demand tools](portable-1.2.2.md#on-demand-tools) · [Set up an MCP server](portable-1.2.2.md#connect-an-mcp-server) · [Managed Windows 1.1.9](README.md#windows-119)

## Verify your download

Compare your file with the [Android checksums](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.3/SHA256SUMS.txt) or the [Windows checksums](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.2/SHA256SUMS.txt). On PC, run `Get-FileHash .\Cube-GPT-1.2.2-windows-x64.exe -Algorithm SHA256` in the download folder. The Windows EXE is not Authenticode-signed.

| File | SHA-256 |
| --- | --- |
| `Cube-GPT-1.2.3-android-arm64.apk` | `94e18ed775f6fddfe14b6ca78c7571916ac5ff59e4e9347bf2d20e09952c781c` |
| `Cube-GPT-1.2.2-windows-x64.exe` | `9f2274faff0b10a8149e99dbd7fc5a7b261c96b1b3ea922a8ef59063ef66e690` |

[Android 1.2.3 release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.3) · [Build and emulator tests](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52449600640) · [Windows 1.2.2 release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.2)
