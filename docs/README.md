# Cube-GPT setup guide

[Standalone 1.2.4 picture guide](portable-1.2.4.md) · [Verify a download](portable-1.2.4.md#verify-your-download) · [Managed Windows 1.1.9](#windows-119)

| File | Illustrated steps |
| --- | --- |
| `Cube-GPT-1.2.4-android-arm64.apk` | [Android 1.2.4](portable-1.2.4.md#android) · [Images](portable-1.2.4.md#generate-images) · [Model effort](portable-1.2.4.md#model-effort) · [Updates](portable-1.2.4.md#android-updates) |
| `Cube-GPT-1.2.4-windows-x64.exe` | [Windows PC 1.2.4](portable-1.2.4.md#windows-pc) · [Images](portable-1.2.4.md#generate-images) · [Separate chats](portable-1.2.4.md#another-pc-chat) |
| `Cube-GPT-1.2.3-android-arm64.apk` | [Android 1.2.3](portable-1.2.3.md#android) · [Model effort](portable-1.2.3.md#model-effort) · [Codex projects](portable-1.2.3.md#codex-projects) |
| `Cube-GPT-1.2.2-windows-x64.exe` | [Windows PC 1.2.2](portable-1.2.3.md#windows-pc) · [Separate chats](portable-1.2.3.md#another-pc-chat) |
| `Cube-GPT-1.2.2-android-arm64.apk` | [Android 1.2.2](portable-1.2.2.md#android) · [Codex projects](portable-1.2.2.md#work-with-code) |
| `Cube-GPT-1.2.0-windows-x64.exe` or `Cube-GPT-1.2.0-android-arm64.apk` | [Previous 1.2.0 setup](portable-1.2.0.md) |
| `Cube-GPT-1.1.9-win-x64.exe` or the full installation ZIP | [Managed Windows 1.1.9](#windows-119) |

Already connected? [Try a tool](portable-1.2.2.md#on-demand-tools) or [add an MCP server](portable-1.2.2.md#connect-an-mcp-server).

## Windows 1.1.9

### 1. Open the app

Download the [Windows x64 release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/tag/v1.1.9). Open the EXE, or extract the **full ZIP** and run `app/ChatGPT.exe`. The repair ZIP is for an existing unmodified 1.1.6 ZIP installation only.

### 2. Add your first key

Choose **Manage API keys...** and then **Add API key**. An empty model list is normal before the first key is saved.

![Empty key manager in the packaged Windows 1.1.9 app](screenshots/1.1.9-empty-manager.png)

### 3. Review where the key will go

Enter a name and your key. The managed setup checks the **same key** against all three model catalogs: [Xingchi](https://api.xingchiapi.com/v1/models), [JarvisAI](https://jarvisai.to/v1/models) and [OmniAI](https://sub.omniai.cc/v1/models). Review the destinations, check the consent box if you agree, then choose **Add key**.

![Windows 1.1.9 key editor with the provider consent box unchecked and both fields empty](screenshots/1.1.9-provider-consent.png)

The key is saved when one provider returns a valid catalog and the other two reject authentication. If detection times out or the result is ambiguous, check the status in the editor before trying again. Existing saved keys are preserved.

### 4. Choose a model and send a message

Reopen the app. Pick a model from the returned list and check that it has an enabled **Primary** key. Add and order **Fallback** keys if needed. Open a new chat and send `Reply with the word ready.`

If the model is missing, use **Check models** for the saved key and reopen the app. A listed model can still require separate access to generate responses. See [routing and fallback](../README.md#primary-fallback-and-parallel-requests) for more detail.

## Earlier Windows controls

These images show 1.1.7 with demonstration data. Use the steps above for current provider consent and catalog selection.

1. [Start and open the model menu](Cube-GPT-Guide-1.png)
2. [Add Primary and Fallback API keys](Cube-GPT-Guide-2.png)
3. [Enable assignments and set their order](Cube-GPT-Guide-3.png)
4. [Read capacity status, wait, or cancel](Cube-GPT-Guide-4.png)
5. [Replace, remove, or delete a saved key](Cube-GPT-Guide-5.png)
6. [Access, images, updates, and compaction](Cube-GPT-Guide-6.png)
7. [Follow the update warning and automatic restart](Cube-GPT-Guide-7.png)

[HTML guide](Cube-GPT-Guide.html) | [Capture notes](tutorial-1.1.7/README.md)

<details>
<summary>Regenerate the historical picture guide</summary>

To regenerate the HTML, run `node docs/build-guide.cjs`. To render PNG pages, make Playwright available to Node, then run `node docs/build-guide.cjs --render`. The renderer uses the installed Microsoft Edge browser. If Playwright is in a separate installation, set `CUBE_GUIDE_PLAYWRIGHT` to its package directory before running the renderer.

</details>
