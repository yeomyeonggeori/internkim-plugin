# Carlito GO Font Assets

Carlito GO is Carlito 1.103, by Łukasz Dziedzic of tyPoland, with its Vietnamese stacked diacritics rebuilt by the GenOffice project. GenOffice renamed it because "Carlito" is a Reserved Font Name. Its Latin letters have the advance widths of Calibri.

It draws and measures a file that names one of those fonts. No look, guide or family list offers it, and no file the skill writes names or embeds it.

- Source: https://github.com/genspark-ai/genoffice, folder `packages/ui/src/fonts`, at commit 7597322

- `CarlitoGO-Regular.woff2`: 400, from `Carlito-Regular.ttf`
- `CarlitoGO-Bold.woff2`: 700, from `Carlito-Bold.ttf`

The source folder also has Italic and Bold Italic. The renderer slants the upright faces, so they are not shipped.

Each file is GenOffice's TTF stored as WOFF2 with fontTools 4.66 (`fontTools.ttLib.woff2.compress(source, target, transform_tables=set())`). Leaving the glyph tables untransformed makes the skill's first-use unpacking fast; unpacking restores every table of the source file.

Carlito GO is distributed under the SIL Open Font License 1.1. `OFL.txt` is that text under the copyright line from the font's name table.
