# Model effort on Android 1.2.3

Install `Cube-GPT-1.2.3-android-arm64.apk` over the signed 1.2.2 app and tap **Update**. Keep the existing app installed to retain your chats. For first-time setup, follow the [one-key connection steps](portable-1.2.2.md#android) after installing the 1.2.3 APK.

1. In **ChatGPT Work** or **Codex**, tap **Effort** at the top right, or tap **+ → Model effort**. If you have already picked a level, its name replaces **Effort**.
2. Tap a dot or drag the slider. The label shows the current choice: **Low**, **Medium**, **High**, **Extra High**, **Max** or **Ultra**. Medium is the second dot when all six are available.
3. Tap **∞** for **Persistent**. Tap it again to return to the previous choice in the open panel. The reset arrow restores **Auto**, which lets the provider choose.
4. Tap outside the panel. Your next text or voice message uses the saved choice for this chat. A new chat starts on Auto.

![Effort in the Android header, Medium on the second stop, Persistent selected, and the dark theme](mobile-1.2.3/effort.png)

The screenshots show the app before connecting. Tap **Choose model** to open setup. Once connected, that row shows the current catalog model. Changing effort keeps the same model. Persistent is an effort setting, not an unlimited token budget.

If a provider advertises supported levels, the control follows those limits. When the catalog only supplies model IDs, an override may be rejected. Reset to **Auto** and send again. Auto omits `reasoning.effort`.

## Build verification

Android ARM64, version code `10203`. SHA-256 for the signed APK: `94e18ed775f6fddfe14b6ca78c7571916ac5ff59e4e9347bf2d20e09952c781c`.

[Android emulator and request tests](https://github.com/CubeixRop/Cubes-ChatGPT/actions/runs/52449600640) covered all six stops, dragging, Persistent, reset, chat isolation, restart and reinstall. Local provider fixtures checked the outgoing effort on requests, tool follow-ups and eligible retries. Live account support depends on your provider.
