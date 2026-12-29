# Standalone Cube GPT 1.2.4 for Android and Windows PC

| Device | Download | Setup |
| --- | --- | --- |
| Android 8.0 or later · ARM64 | [Android 1.2.4 signed APK](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-android-arm64.apk) | [Connect](#android) · [Images](#generate-images) · [Effort](#model-effort) |
| Windows · x64 | [Windows 1.2.4 EXE](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-windows-x64.exe) | [Connect](#windows-pc) · [Images](#generate-images) |

**One JarvisAI or OmniAI API key is enough.** Cube GPT keeps keys in memory for the session. Reconnect when you reopen the app. Each device keeps its own chat history.

[Verify your download](#verify-your-download) · [Release notes](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4) · [Android updates](#android-updates)

## Android

1. Open the signed APK in **Downloads**. If Android asks, allow your browser or file manager to install it. Tap **Install** or **Update**. **Keep the previous standalone app installed** to retain your chats and projects.
2. Open Cube GPT. Tap **+** beside the message box, then **Connect**. You can also open the top-left menu and tap **CG** at the bottom.
3. Tap **Add API key**, choose **JarvisAI** or **OmniAI**, enter your key and tap **Add API key** again. The matching field fills with masked text.
4. Tap **Load models**, choose an ID from **Model catalog** and tap **Connect**. Type a message and tap the blue arrow. If the catalog is empty, check that you selected the provider that issued the key.

![Android: open Connect from the plus menu, choose Add API key and confirm the provider and key.](mobile-1.2.4/connect.png)

### Model effort

Tap **Effort** or the current level at the top, or use **+ → Model effort**. Choose a level, tap **∞** for Persistent or use the reset arrow for Auto. The next message in this chat uses the setting. Available levels depend on your model. New chats start on Auto.

### Codex projects

Tap the workspace name at the top to switch between **ChatGPT Work** and **Codex**. In Codex, use **Add project files → Choose source file**. Pick a file you can share with your provider: the app keeps a local copy and can send relevant excerpts. Reopen it from **Projects**. The drawer also contains **Images**, **Library**, **Customize**, **Remote** and **Explore**. Find **Plugins** under **+** or **Customize**.

## Windows PC

1. Close the previous standalone app. [Verify the EXE](#verify-your-download), then open it under the same Windows account. The EXE is **not Authenticode-signed**. Windows may show an unknown-publisher warning. Standalone Windows updates are manual.
2. At sign-in, click **Add API key**. Pick **JarvisAI** or **OmniAI**, enter the key and click **Add API key** to fill the matching field.
3. Click **Load models**, pick an ID in **Model catalog** and click **Connect**. Use **Change provider keys** to return to the form.
4. In **Chat**, type in **Message Cube** and click **Send**. Switch to **Images** to create a picture.

![Windows setup diagram: open Add API key, choose a provider, confirm the key, load the catalog and connect.](mobile-1.2.4/windows.png)

Looking for **Manage API keys…** in the model menu? Named saved keys, endpoint details, Primary/Fallback ordering and Automatic fallback are features of [managed Windows 1.1.9](README.md#windows-119). Standalone Windows uses the sign-in dialog and session keys. The workspace switcher and effort slider shown here are Android controls.

### Another PC chat

Existing conversations keep their model. To start a separate chat, close Cube GPT and open PowerShell in the download folder:

```powershell
$env:CUBE_CHAT = 'project-notes'
.\Cube-GPT-1.2.4-windows-x64.exe
```

Reuse the same name to resume that chat. Close the PowerShell window and open the EXE normally to return to the default chat.

## Generate images

Open **Images** from the Android drawer or the Windows **Images** tab. Describe your picture. On Android, tap the blue up arrow (**Generate image**); on Windows, click **Generate image**. Android saves results in **Library**. Windows displays them in **Images**.

- **OmniAI selected:** Cube GPT uses `openai/gpt-image-2.6-flare` at `/v1/images/generations` and keeps your conversation model unchanged.
- **JarvisAI selected:** Cube GPT uses the selected model’s Responses image-generation tool. Adding an OmniAI key alone does not switch a conversation assigned to JarvisAI.

Your provider may charge for images. Live generation with OmniAI and JarvisAI was unverified because no usable provider credentials were available. Tests with local fixtures and packaged apps cannot confirm account access, permissions, billing, capacity or image entitlement.

## Android updates

Install 1.2.4 manually once over an earlier signed version. From 1.2.4, **Automatic updates** checks for a newer release at launch and downloads it for verification. Open **Customize → Check for updates** for an immediate check. You can switch off **Automatic updates** there.

When a verified update is ready, save any drafts, tap **Install**, grant install permission to Cube GPT if prompted, and confirm in Android. Reopen Cube GPT after installation. **Later** hides the home prompt for one day; you can still install from **Customize**.

![Android workspace switcher, Images with a diagram prompt and Customize showing the 1.2.4 update controls.](mobile-1.2.4/android.png)

## Verify your download

Compare the SHA-256 of your file with its entry in [SHA256SUMS.txt](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/SHA256SUMS.txt). In PowerShell, run the command for the file you downloaded:

```powershell
Get-FileHash .\Cube-GPT-1.2.4-android-arm64.apk -Algorithm SHA256
Get-FileHash .\Cube-GPT-1.2.4-windows-x64.exe -Algorithm SHA256
```

| File | SHA-256 |
| --- | --- |
| `Cube-GPT-1.2.4-android-arm64.apk` | `aa1b591e3874276b97741becafd2735c971bea014899069ee9bca15cb5c1a69c` |
| `Cube-GPT-1.2.4-windows-x64.exe` | `b96b5aba2c0ddb787620e5deaa47bf5af1b13ec8126de5fbe0cc7c43862b803b` |

If the values differ, do not open the file. Download it again from [release v1.2.4](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4). Android also checks the signing certificate when updating an installed app.

[Source](https://github.com/CubeixRop/Cubes-ChatGPT/commit/6bc940f3998bfd82a977ac4184d3cb051f8ad5e4) · [Build and emulator tests](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52538799648) · [On-demand tools](portable-1.2.2.md#on-demand-tools) · [MCP setup](portable-1.2.2.md#connect-an-mcp-server)
