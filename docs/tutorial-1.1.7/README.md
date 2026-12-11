# Cube-GPT 1.1.7 real UI tutorial

The six tutorial pictures are rendered from the actual patched native app using
an isolated demonstration profile. No personal chats or valid provider
credentials appear. The app's own password masking and saved-key suffix masking
are visible in the captures.

1. [Start and open the model menu](../Cube-GPT-Guide-1.png)
2. [Add Primary and Fallbacks](../Cube-GPT-Guide-2.png)
3. [Enable assignments and set order](../Cube-GPT-Guide-3.png)
4. [Capacity status, waiting and cancellation](../Cube-GPT-Guide-4.png)
5. [Replace, remove and delete](../Cube-GPT-Guide-5.png)
6. [Access, images, updates and compaction](../Cube-GPT-Guide-6.png)

The [combined HTML guide](../Cube-GPT-Guide.html) retains selectable text.
`docs/build-guide.cjs` recreates the HTML and renders the PNGs with Playwright
and headless Edge. Set `CUBE_GUIDE_PLAYWRIGHT` when the package is outside normal
Node resolution, then run `node docs/build-guide.cjs --render`.

The `raw/` folder preserves the original 1920 × 1020 window captures. HTML crops
change framing only. No application labels, states, controls or results were
painted into a screenshot. The first-launch instructions are text, without an
invented credential-window screenshot.

`08-fallback-status.png` and `09-wait-cancel.png` show the actual native app and
production broker connected to a synthetic local provider. They demonstrate the
UI states without claiming a live Xingchi concurrency limit. The tutorial labels
that distinction. A queued request was canceled through the actual button and
returned `499 cancelled` with no remaining queued request.

The deletion screenshot identifies a synthetic second-model assignment prepared
solely to verify the warning's scope. The Full access screenshot opens the
actual permission menu without changing the demonstration profile's access.

The application was restarted from the signed updater's verified 1.1.7 target.
`11-updated-restart.png` shows its in-app panel with the same two saved masked
credentials and assignments. Process evidence identified the app, bundled CLI
and request manager under that same target. The empty demo profile provides no
claim about preservation of preexisting chat history.

These documentation files stay in the repository; they are not release assets.

`12-add-key-eye.png` captures the final 1.1.7 Add API key editor in a fresh
isolated profile using Xingchi. Its eye button was clicked to show a deliberately
fake typed value, then clicked again to mask it. The screenshot used in picture 2
shows the masked state. Saved-key rows continue to show only their masked suffix.
