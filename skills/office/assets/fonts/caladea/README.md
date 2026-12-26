# Caladea Font Assets

Caladea 1.002, by Huerta Tipográfica. Its Latin letters have the advance widths of Cambria.

It draws and measures a file that names one of those fonts. No look, guide or family list offers it, and no file the skill writes names or embeds it.

- Upstream: https://github.com/huertatipografica/Caladea
- Source: https://github.com/genspark-ai/genoffice, folder `apps/docs/src/renderer/fonts`, at commit 7597322

- `Caladea-Regular.woff2`: 400
- `Caladea-Bold.woff2`: 700

The source folder also has Italic and Bold Italic. The renderer slants the upright faces, so they are not shipped.

Each file is GenOffice's TTF stored as WOFF2 with fontTools 4.66 (`fontTools.ttLib.woff2.compress(source, target, transform_tables=set())`). Leaving the glyph tables untransformed makes the skill's first-use unpacking fast; unpacking restores every table of the source file except DSIG, which WOFF2 does not carry.

Copyright (c) 2012 Huerta Tipografia. The font's name table says "Licensed under the Apache License, Version 2.0", and `LICENSE.txt` is that license.
