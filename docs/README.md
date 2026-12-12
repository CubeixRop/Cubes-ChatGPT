# Cube-GPT picture guide

The current 1.1.7 guide is a seven-page tutorial with real Cube-GPT UI captures. Follow the pages in order:

1. [Start and open the model menu](Cube-GPT-Guide-1.png)
2. [Add Primary and Fallback API keys](Cube-GPT-Guide-2.png)
3. [Enable assignments and set their order](Cube-GPT-Guide-3.png)
4. [Read capacity status, wait, or cancel](Cube-GPT-Guide-4.png)
5. [Replace, remove, or delete a saved key](Cube-GPT-Guide-5.png)
6. [Access, images, updates, and compaction](Cube-GPT-Guide-6.png)
7. [Follow the update warning and automatic restart](Cube-GPT-Guide-7.png)

Open the [complete HTML guide](Cube-GPT-Guide.html) for selectable text. The release description includes a short API-key setup tutorial and links here; guide files remain in the repository and are not release assets. Reuse the API-key setup tutorial in the planned 1.1.7.5 release description as well.

The capture notes in [tutorial-1.1.7/README.md](tutorial-1.1.7/README.md) explain which screens use the actual app and which provider states use synthetic local data. The guide does not claim that live image creation or Xingchi capacity fallback succeeded.

To regenerate the HTML, run `node docs/build-guide.cjs`. To render PNG pages, make Playwright available to Node, then run `node docs/build-guide.cjs --render`. The renderer uses the installed Microsoft Edge browser. If Playwright is in a separate installation, set `CUBE_GUIDE_PLAYWRIGHT` to its package directory before running the renderer.
