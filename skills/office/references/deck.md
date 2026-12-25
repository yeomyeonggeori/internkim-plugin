# Decks

A deck is made in stages, one file per stage, each checked before the next starts. There are no templates: you compose every page. The look gives the type, color and lines; the skill supplies the fonts, native charts, the company logo, photos and the checks. SKILL.md's rules for source truth apply: a deck never invents dates, people, values or claims, and design adds no text.

Work in `artifacts/<deck-slug>/`. Run `<skill>/scripts/office guide look`, then `<skill>/scripts/office guide design`, which on InternKim gathers the photos before it answers. Write every file with your file tool, never a heredoc.

| Stage | File | Check |
| --- | --- | --- |
| 1 look | `look.json` | `office check look.json` |
| 2 outline | `outline.json` | `office check outline.json` |
| 3 pages | `pages/01.html`, `pages/02.html`, … one per outline page | `office check pages/NN.html` after writing each |
| 4 build | `build/<deck-slug>.pptx` | the build's verdict |

## 1. Look

Write `look.json` as `references/look.md` says. Only when the person asks for a font by name, set it as `display` or `text`: the build looks for it among the attachments, the data room, its cache and Google Fonts, and reports `REQUESTED_FONT_UNAVAILABLE` when it finds none, which your reply says, offering to rebuild when the person attaches the file.

## 2. Outline

`outline.json` holds everything the deck says before any page exists, in the shape `guide design` gives: a core hook, then per page its title, type, brief (the page's copy, word for word), figures, photos, a `drawing` where the content is one, its `arrangement`, the shape the content has (steps, sides, a table, a chart, a drawing, a figure, rows), and on the closing page `asks`, what the audience is asked for. Pass the slide count the user asked for: `office check outline.json --slide-count 10`. On InternKim the same command judges the outline's statements against the request: `UNSUPPORTED_CLAIM` names one the request and its attachments do not support; restate it from them or drop it.

## 3. Pages

One page per step: the check names the next page's outline entry; write `pages/NN.html` from that entry alone, run `office check pages/NN.html`, and fix it until it passes before writing the next. The build writes the title into `<h1 data-title></h1>` and each figure into `<span data-figure="1"></span>`, by its place in the entry's `figures`, draws linked and measured drawings, and adds the footer. A page shows nothing its entry does not hold: when a line is missing, add it to the entry's brief and check the outline again. Text, color, lines and grounds are the look's classes; the page's own `<style>` only arranges.

A trend, ranking or share is a `<figure data-chart>` from the entry's figures, one unit per axis, and becomes a native editable chart in the PPTX; `office guide slides` lists the chart types. Speaker notes go in `<aside class="notes">`.

## 4. Build and deliver

Run from `artifacts/<deck-slug>`, passing the source facts that must appear:

```json
{"command": "<skill>/scripts/office create build/<deck-slug>.pptx . --slide-count 10 --required-text \"128M\" --required-text \"Q3 2026\"", "workingDirectoryPath": "artifacts/<deck-slug>"}
```

The output's extension picks the format: `.pptx` writes the PowerPoint and the PDF beside it. The build checks every stage again, then renders and measures every page. The summary starts with the verdict:

- `ACCEPTABLE`: deliver the file it names. When the build result names `visualReview`, deliver without opening the renders: the build already reviewed every page's render, repaired the pages it flagged and reported what remains, which the reply then names.
- `FIX ROUND 1 OF 2` or `2 OF 2`: fix only the listed defects in their page files, keep the copy, facts and composition, and build again.
- `STOP FIXING`: deliver and name the defects that remain.

When the result names no `visualReview`, open `build/review/contact-sheet-01.png` once before attaching and confirm the pages read as intended.

## Photos and logo

The photos a deck can use are the ones `guide design` lists: the request's attachments and the data room images the requester can read. A page that shows one names it in its outline entry's `photos`; crop it with `object-fit: cover`, large, and the build sets each photo's focal point. A caption or a fact about a photo comes only from its title, its summary or the request.

When the company has a logo, the build places it on the cover and the closing page, in a corner no text covers, with a plate behind it when its background needs one; do not write `<img data-logo>` and keep a corner free.

Only when the person asks for photos to be found, `<skill>/scripts/office image "warehouse shelves" images/warehouse.jpg` saves up to three public-domain candidates for an English query, with each one's ratio and source page; keep the one that shows the subject, delete the rest, and name its source in `.source`.

## PPTX

The PPTX is built from the rendered pages: titles, page numbers and text are editable, boxes, tables and charts are native, the look's colors and fonts are the file's theme, and the shipped fonts the pages use are embedded.

## Editing a delivered .pptx

When the user hands over a .pptx, or asks for a change to one with no deck folder beside it, run `<skill>/scripts/office read <file.pptx>`: each shape's index, kind, box and text style, with tables, charts and notes. Write the change as one batch for `office apply <file.pptx> <ops.json>` with every number taken from that read; `<skill>/scripts/office guide apply pptx` lists the operations. The batch applies whole or not at all; pass `--dry-run` to preview and `--output` to keep the original. Each layout problem the result reports carries a `fix`: the operation to apply as it is, or, when no single operation fits the text, an empty list and a `suggestion` to shorten or split it. Before delivering, run `office check <file.pptx>` and look at its contact sheet; if it reports `PPTX_NOT_RENDERED`, say the slides were not seen. Text a built deck kept as a picture cannot be edited this way; for a larger change to a built deck, edit its page files and rebuild, or recover it with `office convert`.
