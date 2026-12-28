# Cube GPT 1.2.2 · Android test build

This walkthrough is for `Cube-GPT-1.2.2-android-arm64.apk` (version code `10202`, Android 8.0 or newer). The [1.2.0 download](portable-1.2.0.md) has the older setup screen. Look for the version number in Android **App info**.

## First chat

1. Open Cube GPT. The upper-left menu opens your conversations. The blue workspace button next to it switches between **ChatGPT Work** and **Codex**. The top-right button starts a new chat in the current workspace.
2. Tap **+ → Connect** beside the message box. Enter your own **JarvisAI** and **OmniAI** keys in the two blank, masked fields. Leave **Catalog model** blank for automatic selection or type a catalog ID. Tap **Connect both providers**.
3. Check the selected model under the header. Try `No tools: reply with the word ready.` Tap the blue arrow to send. If you started typing before connecting, your draft will be waiting for you. The microphone dictates a draft. The blue waveform uses Android speech recognition, sends the spoken request, and reads the reply aloud on supported devices.
4. Open the sidebar and tap the **CG** profile button to see the model and catalog count or disconnect. Keys stay in memory. After the app process exits you can still read local history, then reconnect to send.

A chat keeps its model on later visits. If its model is unavailable, disconnect to view the chat offline or start a new one. Each provider receives only its own key. The app can retry on the other provider if it lists the same model and the request qualifies for retry. No ChatGPT account is required for these provider-backed workspaces.

## Work with code

1. Tap the workspace button, then **Codex**. A checkmark marks the current workspace. Text drafts, source copies and previous messages are separate from ChatGPT Work.
2. Choose **Add project files → Choose source file**. Use Android’s file picker to select a source file. Repeat to add more. Or open **Projects → New project** to name a separate Codex chat first.
3. Try `Review the selected source for bugs and show a small patch.` For targeted questions, try `Read lines 1 to 20 of Example.kt` or `Find references to cube in the source`. Tap **Copy code** above a code block to use it elsewhere.
4. Reopen a project in **Projects**. Use **Project files** or **+ → Project files** to remove a copy. The original on your device is untouched.

Codex is Cube GPT’s coding workspace using your catalog model. It searches, reads and proposes changes. It does not launch the OpenAI Codex CLI, execute code or edit your phone’s files. Choose files you are comfortable sharing with the selected provider: names and relevant excerpts can be sent. Removing a copy does not erase excerpts already in a conversation.

Each project accepts 16 UTF-8 source files, up to 512 KiB each and 2 MB total. Supported extensions: `rs`, `kt`, `java`, `py`, `cs`, `md`, `ts`, `tsx`, `js`, `c`, `cpp`, `h`, `go`, `css`, `html`, `swift`. Adding the same name replaces its local copy.

## Sidebar

- **Search** filters the last 60 conversations in the current workspace by the latest question. Opening one loads up to 100 turns; the full history stays in local SQLite.
- **Images** opens a template gallery. Choose a starting style or describe an image and tap the arrow. Your current ChatGPT model must support the image-generation tool. Providers may charge separately for images.
- **Library** holds generated images, imported photos and bookmarked replies. Tap an item to favorite it. Importing a photo adds it to this device’s library.
- **Customize** switches workspaces, shows or hides the three starter suggestions and opens connection settings.
- **Projects** opens your local Codex workspaces. **Remote** opens the HTTPS home page of an existing remote desktop service in your browser. It does not pair automatically with the Windows application.
- **Explore** offers prompt starters and calendar reminders. **Plugins** lists built-ins and your configured MCP servers. Before connecting, use **Import MCP config** with [this JSON format](../portable/README.md#on-demand-tools-and-mcp). Say `no tools` to skip tool discovery for a message.

## Installation and testing

Install the release-signed APK over the signed 1.2.0 build to keep local history. Android will reject a debug APK signed with another key. Uninstalling deletes app-private history, projects and library files.

The [Android emulator script](../tests/android_mobile.py) uses a disposable API 30 Google APIs emulator with ARM64 translation. The debug-only fixture seeds synthetic local conversations to check search and code display. The [build workflow](../.github/workflows/portable.yml) saves screenshots as `cube-android-emulator-1.2.2`. It does not submit provider credentials. For source builds, see the [build and offline signing guide](../portable/README.md#build-from-source).
