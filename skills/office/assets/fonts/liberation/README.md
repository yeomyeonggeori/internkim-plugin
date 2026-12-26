# Liberation Font Assets

Liberation Sans, Liberation Serif and Liberation Mono 2.1.5, by Red Hat, from data digitized by Google. Their letters have the advance widths of Arial and Helvetica, of Times New Roman, and of Courier New.

They draw and measure a file that names one of those fonts. No look, guide or family list offers them, and no file the skill writes names or embeds them.

- Upstream: https://github.com/liberationfonts/liberation-fonts
- Source: https://github.com/genspark-ai/genoffice, folder `apps/docs/src/renderer/fonts`, at commit 7597322

- `LiberationSans-Regular.woff2`: 400
- `LiberationSans-Bold.woff2`: 700
- `LiberationSerif-Regular.woff2`: 400
- `LiberationSerif-Bold.woff2`: 700
- `LiberationMono-Regular.woff2`: 400
- `LiberationMono-Bold.woff2`: 700

The source folder also has Italic and Bold Italic. The renderer slants the upright faces, so they are not shipped.

Each file is GenOffice's TTF stored as WOFF2 with fontTools 4.66 (`fontTools.ttLib.woff2.compress(source, target, transform_tables=set())`). Leaving the glyph tables untransformed makes the skill's first-use unpacking fast; unpacking restores every table of the source file.

The Liberation fonts are distributed under the SIL Open Font License 1.1. `OFL.txt` is that text under the copyright lines GenOffice's license file gives them.
