# Cube GPT for Android and Windows PC

| Device | Download | Setup |
| --- | --- | --- |
| Android 8.0 or later · ARM64 | [Android 1.2.4 signed APK](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-android-arm64.apk) | [Connect](#android) · [Images](#generate-images) · [Effort](#model-effort) |
| Windows · x64 | [Windows 1.2.4 EXE](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.2.4/Cube-GPT-1.2.4-windows-x64.exe) | [Connect](#windows-pc) · [Images](#generate-images) |

Use a JarvisAI **or** OmniAI API key. Keys stay in memory and each device keeps its own history. OmniAI needs image-generation access for the Images screen.

## Android

1. Install the signed APK over your existing Cube GPT app to retain its data.
2. Tap **+ → Connect**. Use **Add API key** to choose JarvisAI or OmniAI and enter the key in the existing connection screen, then tap **Load models**.
3. Select an ID from **Model catalog**, tap **Connect**, and send a message.

## Windows PC

1. Open the EXE on the Windows account you use for Cube GPT.
2. Enter one API key in its matching field, click **Load models**, select a catalog ID and click **Connect**.
3. Use the **Chat** and **Images** tabs to switch between conversation and image creation.

## Generate images

1. In Android, open the **Images** screen. On Windows, click **Images** at the top.
2. Describe the picture and tap **Generate image** on Android, or click **Generate image** on Windows.
3. When an **OmniAI** key is connected, Cube GPT sends image requests to the OmniAI Images endpoint using `openai/gpt-image-2.6-flare`; the selected conversation model remains unchanged. With JarvisAI alone, image requests use the selected catalog model and its Responses image-generation tool.

Image access depends on your provider account. Image generation may have separate costs. Imported Android photos stay in the local Library.

## Model effort

In ChatGPT Work or Codex on Android, choose **Effort** and tap a level. **∞** uses Persistent and the reset arrow returns to Auto. Available levels depend on the selected model. Effort changes requests in that chat; new chats begin on Auto.

## Verify downloads

Compare the APK or Windows download with `SHA256SUMS.txt` on [release v1.2.4](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.2.4). Android requires the original Cube GPT signing certificate to update an installed app. The Windows EXE is not Authenticode-signed.

## Updates and tools

Install 1.2.4 over an older Android build once using the signed APK. Cube GPT 1.2.4 checks for updates once per launch. You can also use **Customize → Check for updates**. Confirm installations in Android when prompted. Windows standalone releases are downloaded manually. See the [portable 1.2.2 tool and MCP guide](portable-1.2.2.md#on-demand-tools) for optional on-demand tools.
