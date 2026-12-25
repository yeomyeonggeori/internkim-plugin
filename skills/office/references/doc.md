# Word Documents

A report, status update, memo, postmortem or letter is not written here: `merge intl/report` or `merge intl/letter` lays it out from the values you give, as `references/schemas.md` says. This page is for every other new document, written as Markdown, and for changing an existing `.docx`. The output's extension picks the format: `office create ~/documents/<title>.pdf ~/documents/<title>.md` writes the PDF from the same Markdown. SKILL.md's rules for source truth, earlier files, naming, and verification apply here.

## Workflow

1. Clarify only when a missing source, recipient, or approval makes safe work impossible. For a new guide, proposal, plan or template, choose a useful title, audience framing, sections, and structure from intent.
2. For an earlier document, revise its Markdown source `<title>.md` when it exists beside the file and export again. Otherwise run `<skill>/scripts/office read <file>`, then change the file with `office apply <file> <ops.json>`: one batch of operations, every block index taken from that read, applied whole or not at all. Pass `--dry-run` first when the batch is long.
3. For a newly uploaded file, read its exact workspace path before extraction, work directly in `~/documents/`, and keep the Markdown source beside the output for follow-up edits.
4. For content-first documents, write complete Markdown at `~/documents/<title>.md` before running any terminal command. Then run `<skill>/scripts/office create ~/documents/<title>.docx ~/documents/<title>.md`. Links, images, ```chart fences and LaTeX become native Word parts; `<skill>/scripts/office guide md` lists what else the Markdown may hold. Colors, fonts and sizes come from the file's look (`references/look.md`): `create` writes `<title>.look.json` beside the file, and the same command after a change there redraws it. Pass a JSON spec instead of Markdown only when precise margins, orientation, columns, or fonts are the point; `office guide create docx` lists its fields.
5. Check with `<skill>/scripts/office check ~/documents/<title>.docx`, passing source names, dates, totals, and key labels as `--required-text` values and unsupported claims as `--forbidden-text` values.

## What the Markdown holds

Everything before the first `##` is the title block. Write each part the source gives, and only those:

~~~markdown
what kind of document it is

# Title

One short paragraph with what the reader needs first: the outcome, or what is proposed, what it costs and the decision wanted.

**Label:** value
**Label:** value

```figures
label | one number as the source writes it, with its unit and any word such as about
label | about €4,500
```
~~~

- The `**Label:** value` lines hold what frames the document: period, sources, owner, place, date.
- `figures` sets the one to four numbers the document turns on large. It repeats them; the sections still state them.
- This block is the summary: a number the paragraph says is not a labeled line or a figure again, and no section below repeats its lines. When the request names the headings, write those, in its order and words, and no other.
- Tables hold structured data under concise headers, one value to a cell; a second value gets its own column. A cell to be written in by hand holds `___` alone, and the header says what goes there; a column no row fills is left out. `create` sets widths, alignment, sizes and spacing.

Make a checklist of the source's names, dates, totals, percentages, owners and missing values, and confirm each appears in the document. Fix every warning `office check` reports.

## Editing

`office apply` edits the file in place, and `office guide apply docx` lists every operation. Parts no operation touches keep their XML. Where a row or column has a label, such as a form's total row or a column header, name it with `rowLabel` or `columnLabel` as `office read` shows it instead of counting to its index: how many rows come before a total row differs from form to form. When the reader should see what changed, as in a contract under negotiation, pass `--track`: edits are written as tracked changes under `--author`. `office read` shows comment threads and `--revisions` lists tracked changes; settle those with `accept_revisions` or `reject_revisions`. Work no operation covers goes in a task-local script run through `office python`.

## Templates

A user's .docx, .xlsx or .pptx template with `{{ name }}` placeholders is filled with `<skill>/scripts/office merge <template> <values.json> <output>`. It refuses to write while any placeholder has no value and warns about values the template never uses, usually a misspelled name.

## Final check

Run `office check`; each issue's `fix` holds the `office apply` operations that clear it. Confirm required source facts and visible headings. Before attaching, look at the pages `<skill>/scripts/office render <file>` draws; on `PAGES_NOT_RENDERED`, say the layout was not seen. For a contract, preserve every standard clause and checklist item from its governing spec.
