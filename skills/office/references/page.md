# Designed page

For a page people look at before they read it: an announcement, poster, flyer, invitation, one-pager, datasheet, menu, programme, voucher or award, one to a few pages, delivered as a PDF. You design it in HTML and CSS; the command draws it, checks it and gives back an image of each page. A letter or an official notice on letterhead (공문) is `merge intl/letter`, a document read from start to end is `create` from Markdown, and a page wanted as Word cannot come from here.

## Workflow

1. List the facts the request gives, in the order a reader needs them: what it is, then when, where and how much, then the details, then what to do next and whom to ask. A fact it does not give stays off the page, and the reply names it.
2. Write `~/documents/<title>.html`. Each `<section>` directly in `<body>` is one page, and its padding is the page's margin:

```html
<!doctype html>
<html lang="en"><head><title>Title</title><style>
@page { size: A4 }
section { padding: 18mm; display: flex; flex-direction: column }
</style></head><body><section>…</section></body></html>
```

3. Run `<skill>/scripts/office create ~/documents/<title>.pdf ~/documents/<title>.html` with each fact as its own `--required-text`. The lists after this guide name the paper sizes, fonts and weights, chart keys and issue codes.
4. Look at every image in `details.pages`. Fix the HTML and run it again until every error is gone and each warning is fixed or judged harmless.
5. Keep the `.html` and its pictures beside the PDF. For a later change, edit that file and run the command again; `office read <title>.pdf` names it as `source`.

## What this renderer draws

- Layout: flexbox, grid with numbered lines and spans, tables with `colspan` and `rowspan`, floats, and `position: absolute` inside a positioned parent. `___`, alone in a cell or within a line, is drawn as room to write by hand: give it no border and no word about it.
- A table's columns take the width their words need; a `width` a cell asks for beyond that gets the room left over. `table-layout: fixed` is for a calendar or a register, whose columns are all alike.
- Paint: linear, radial and conic gradients, `border-radius`, solid, dashed, dotted and double borders, `box-shadow`, `clip-path`, `transform`, `opacity`, `object-fit`, inline SVG, `::before` and `::after`.
- A chart is its numbers, never bars or a line you place yourself: `<pre class="chart" style="width: 170mm">` holds `type: column`, `labels: Jan, Feb` and `values: 3, 5`, each on its own line.
- Not drawn, and reported when used: `columns` (use grid), `grid-template-areas`, `writing-mode`, CSS counters, italics, blur filters, web fonts, scripts and other files' styles.- A page is as tall as its sheet. Content that does not fit is cut off and reported, never moved to the next page: shorten it, or add a `<section>`.
- No font here has emoji, and there are no icons: the word says it.

## Design

Take the design from the subject, the reader and where the page hangs or lies.

- **One thing first.** The title or the one fact people came for is clearly the largest thing. Alone it says what the page is about.
- **Few sizes, far apart.** Three or four, each plainly larger than the next. Weight and space separate groups before lines and boxes do. Text for people who see poorly, as many old people do, or read off a wall is 14pt or more: `"reading": "large"` in the look file checks it.
- **One accent color.** Dark ink, a neutral or two and one accent kept for what matters most. Text over a photo needs a dark or light layer between them.
- **One look for files that belong together.** With a `<title>.look.json` beside it (`office guide look`), a page takes the look's faces, and its colors as `var(--paper)`, `--ink`, `--muted`, `--line`, `--surface`, `--accent`, `--on-accent`; others are reported.
- **Shared edges.** A wide, even margin and a few lines on which text, tables and pictures start. Numbers align right.
- **Fill the sheet by scale.** Short content gets larger, as `TEXT_COULD_BE_LARGER` says by how much, or a smaller sheet; long content loses words before size.
- **Only what is true and says something.** No invented slogans, figures, logos, QR codes or quotes. A colored shape holds words, and a line is the border of the part it separates; an SVG is a diagram whose `<text>` names its parts. Anything else drawn is refused as an ornament.
- Avoid the marks of a template: a thick stripe on one side of a card, a row of identical cards, everything centered, a gradient on every surface.