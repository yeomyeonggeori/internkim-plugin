# Decks

A deck is one file you write, `outline.json`, checked before it is built. You say what every page holds; the build chooses its look, places it, sizes it and colors it, so there is no page to lay out and no HTML to write. SKILL.md's rules for source truth apply: a deck never invents dates, people, values or claims.

Work in `artifacts/<deck-slug>/`. Run `<skill>/scripts/office guide design`, which on InternKim gathers the photos before it answers. Write every file with your file tool, never a heredoc.

## Outline

`outline.json` is the whole deck, in the shape `guide design` gives: per page a title, an optional lead, one body, an optional caveat. The body is one of seven forms, chosen by the kind of thing the page holds. Pass the slide count the user asked for: `office check outline.json --slide-count 10`. The check refuses what a form cannot hold and names the page and the field; fix that field and check again. On InternKim the same command judges the outline's statements against the request: `UNSUPPORTED_CLAIM` names one the request and its attachments do not support.

The first check also chooses the look from the request and the outline and keeps it as `look.json`. Read `references/look.md` and change a value there only when the person asked for a color or a font, or when the result's `look.shown` is not how they said the deck is read.

When the person hands over a company's .pptx or .potx to make the deck on, add `--template <file>` to that check. The deck then stands on the file's own layouts, logo, colors and fonts, no look is chosen, and the outline is written the same way.

## Build and deliver

Run from `artifacts/<deck-slug>`, passing the source facts that must appear:

```json
{"command": "<skill>/scripts/office create build/<deck-slug>.pptx . --slide-count 10 --required-text '128M' --required-text 'Q3 2026'", "workingDirectoryPath": "artifacts/<deck-slug>"}
```

The output's extension picks the format: `.pptx` writes the PowerPoint and the PDF beside it. The summary starts with the verdict:

- `ACCEPTABLE`: deliver the file it names. When the result names `visualReview`, deliver without opening the renders; the reply names what the review left.
- `FIX ROUND 1 OF 2` or `2 OF 2`: fix only the listed fields of `outline.json` and build again.
- `STOP FIXING`: deliver and name the defects that remain.

When the result names no `visualReview`, open `build/review/contact-sheet-01.png` once before attaching.

## Photos and logo

The photos a deck can use are the ones `guide design` lists. A page shows one by naming it: `"photo": "<listed path>"` beside its body; the build crops and places it. A fact about a photo comes only from its title, its summary or the request. The company logo is placed by the build on the cover and the last page. What the person will add by hand, such as a QR code or a signature, is a page's `"space"`: the build leaves a marked square and the result names it, so the reply names it too. Only when the person asks for photos to be found, `<skill>/scripts/office image "warehouse shelves" images/warehouse.jpg` saves up to three public-domain candidates; keep the one that shows the subject and name its source in `.source`.

## Changing a deck

A deck you built: change `outline.json` and build again. A .pptx the user hands over, with no deck folder: `<skill>/scripts/office read <file.pptx>` lists each shape's index, kind, box and text style; write the change as one batch for `office apply <file.pptx> <ops.json>` with every number taken from that read (`office guide apply pptx` lists the operations; `--dry-run` previews, `--output` keeps the original). Each layout problem the result reports carries a `fix` to apply as it is, or a `suggestion` to shorten or split. Before delivering, run `office check <file.pptx>` and look at its contact sheet.
