# Cube-GPT

A clean Windows company app with automatic engine updates and context compaction.

## Get started

1. Download **[Cube-GPT-1.1.5-win-x64.exe](https://github.com/CubeixRop/Cubes-ChatGPT/releases/download/v1.1.5/Cube-GPT-1.1.5-win-x64.exe)** from the [latest release](https://github.com/CubeixRop/Cubes-ChatGPT/releases/latest).
2. Double-click the EXE. It prepares its supporting files automatically; no manual ZIP extraction is needed.
3. Enter your company API key in the masked credential window and click **Open Cube-GPT**.
4. For later launches, use the **Cube-GPT** desktop shortcut. Your saved key is reused. If the company app is already running, the launcher reopens its existing window.

To replace your key, close Cube-GPT completely, then open the **Change Cube-GPT API key** desktop shortcut. Enter the replacement key and click **Open Cube-GPT**. The launcher also has a **Change API key** button after a failed launch. The shortcut runs the same EXE with `--change-key`.

The EXE is about 1.08 GiB because it includes the application and runtime. First launch needs several minutes and several GiB of free disk space. It creates required supporting files under `%LOCALAPPDATA%\Cube-GPT`.

## Updates and chat context

The launcher checks for signed engine updates on first use, then on launches after six hours. Updates are verified and selected automatically. A running app keeps its current version; close and relaunch to check for and apply an available update. There is no background polling while the app stays open, and active conversations are not forcibly restarted.

The single-file bootstrapper itself is updated by downloading a newer EXE. Engine updates remain automatic.

Each chat requests context compaction after every 90 completed turns. Compaction summarizes older context and may condense details, so keep essential project facts in files or instructions.

## Your key and files

The distribution includes no copied chats, sessions, API keys, GitHub publishing token or private release-signing key. Each colleague supplies their own API key. Existing company chats stay in their separate local profile.

The saved key is encrypted with Windows DPAPI for the current Windows account. The existing credential location `%LOCALAPPDATA%\ChatGPT-Company-Xingchi\xingchi-key.dpapi` is retained for compatibility. A key change is refused while the company app is running.

The launcher verifies the embedded package, pinned manifest, exact inventory and every installed baseline file hash. Changed or incomplete baseline files are restored from the embedded package; downloaded engine updates must pass the signed update protocol.

An EXE simplifies launching and makes casual editing less convenient. Application code can still be extracted by someone who controls the PC. DPAPI protects the key at rest; software running as the same Windows user can still access it.

The launcher is unsigned, so Windows may display an unknown-publisher or SmartScreen warning. Download it from the company release page and follow your organization's software policy.

## Other downloads

- **Small repair ZIP:** for an existing extracted installation. Close the app and follow `READ-ME-FIRST.txt`.
- **Full Windows ZIP:** an alternative for users who need the extracted package. Run `START-CHATGPT.cmd`.
- **company-update.json:** required for signed automatic updates; users do not need to open it.

Guides and publisher tools are not release attachments. Technical filenames and the existing local profile location are retained for compatibility. The bundled vendor interface still displays ChatGPT Work. This is a customized company distribution, not an official OpenAI installer.
