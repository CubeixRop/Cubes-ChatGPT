# Cube-GPT picture guide

Read the pictures in order:

1. [Start Cube-GPT](Cube-GPT-Guide-1.png)
2. [Chat and create images](Cube-GPT-Guide-2.png)
3. [Keys, access and updates](Cube-GPT-Guide-3.png)

[Complete HTML guide](Cube-GPT-Guide.html)

The credential and Access Settings screenshots were captured from the actual Cube-GPT 1.1.6 release EXE on a hidden Windows desktop on 11 December 2026. The credential field was empty. Access Settings loaded the existing profile; no setting was toggled or saved, and the window was closed after capture. The app screenshot is the existing genuine empty demo profile, with an unsent example and no chat history. Screenshots are stored unaltered in `screenshots/`.

The image prompt is an example. This guide does not claim a live image-generation result. The update and compaction explanations are documentation, not simulated UI.

These guides belong in the repository. Do not attach them to application releases.

To regenerate the HTML, run `node docs/build-guide.cjs`. To render PNG pages, make Playwright available to Node, then run `node docs/build-guide.cjs --render`. The renderer uses the installed Microsoft Edge browser. If Playwright is in a separate installation, set `CUBE_GUIDE_PLAYWRIGHT` to its package directory before running the renderer.
