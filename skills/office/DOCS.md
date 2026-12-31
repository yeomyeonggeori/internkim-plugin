# Source-bound generation

This page describes how the `office` skill makes a document whose facts come only from where they may come from: the request, its attachments, the runtime, and arithmetic over those. It is the design behind `merge <schema>` and the workbook declaration, the evidence for it, and the plan for the paths that do not use it yet.

## The problem

A run of 24 business-document requests on the default host model (`z-ai/glm-5.3-flash`) produced documents that read well and were wrong in ways nobody asked for:

| Kind of defect | Example from the run |
| --- | --- |
| A value the runtime knows, typed by the model | minutes signed by an author who does not exist, a letter dated a day the model chose |
| Content the request did not give | report achievements, contract clauses, a paragraph in a filled form |
| Arithmetic written by hand | `E19=(F12-F5)/F5` under a "Q4" header that compared annual totals |
| Missing data shown as data | a quarter that was not reported, shown as 0; an empty "annual" column |
| Presentation left to chance | no number formats in a workbook |

Each was possible because the model wrote the whole document: the layout, the values it was given, the values it could have been told, and the values it should have computed. A check after the fact catches some of this and teaches the model to route around the check. The design removes the opportunity instead.

## One schema format

Every document the skill generates from a request is drawn from a schema. A schema is a JSON file that names four things:

- **given** fields, the only values the model writes, each typed (`text`, `person`, `organization`, `date`, `amount`, `quantity`, `percent`, `boolean`, or a list of records);
- **known** fields, which the runtime fills (`requester`, `today`, `document.number`, `company.<field>`);
- **derived** fields, expressions over the others (`money(items.quantity * items.unitPrice)`, `sum(items.amount)`, `words(grandTotal)`);
- the **layout**, which places fields by name (`{recipient}`, `{validDays:number}`) and is never written by the model.

The bundled schemas are `kr/quote`, `intl/invoice`, `kr/meeting-minutes`, `intl/report` and `intl/letter`, under `assets/schemas/`, one folder per jurisdiction. `intl/` holds what no country's law shapes; the report and the letter take their language as a value. A bare name that exactly one bundled schema answers to, such as `report`, resolves to it. A company's own form becomes a schema too: `office convert form.docx form.schema.json` reads each empty cell beside or under a label as a field and each table of empty numbered rows as a list. A person then types each field once (`known`, `expression`, `handwritten` or `ignore` where it is not a given value), and the same file fills that form every time.

The model's whole job on this path is one JSON object of given values:

```
office guide kr/quote                 # prints the given fields as JSON Schema
office merge kr/quote quote.values.json quote.pdf
```

`merge` validates the values against the schema, resolves the known fields, computes the derived ones, draws the layout and writes the file. A field the request does not state is `null`; the result's `details.blanks` lists every blank, so the reply can name them and offer to complete the same file.

The snapshot `merge` writes beside the file (`<output>.source.json`) also lists `claims`: every value the model wrote, one entry per paragraph sentence, item, owner, cell and field, each with its path and where it sits. A number is claimed together with its unit, and a key figure together with its label. Known, derived and choice values are not claims, and neither are a deck's speaker notes. `claimTables` describes each table by its title, its header, its first column and three rows.

**Doubts.** `merge`, `create`, `apply` and `convert` ask the host's decision model about what they wrote and return at most five doubts in `details.doubts`. No file is edited, blanked or refused for one. The writer changes its source or leaves the statement.

- What is judged (`delivery/written_units.py`): the claims of the snapshot; the blocks of the Markdown, HTML or JSON a document was made from; the texts an `apply` or a template merge added, never the rest of the person's file; for a converted file, those of the file it came from. A PDF is never judged by its text layer. A text copied from a source is not asked about.
- One question per table comes first (`delivery/table_kinds.py`): `worked` (a rota, an allocation, a calculation), `record` (names, prices and readings only the person can give) or `form`. Only the cells of a record are judged, because no source holds the cells of a rota. Twelve tables are asked about and 120 statements judged.
- The kinds are `source`, `derived`, `expression`, `judgment`, `general`, `claim` and `mistake`, defined in `delivery/claim_kinds.py`. The last two are doubted when their probabilities reach 0.7 together, unless a second look with two narrower questions clears them (`delivery/second_look.py`).
- Neither model is trusted with arithmetic over rows. When an attachment is a table, the medium tier describes how a figure or a ranking would be calculated and code calculates it (`delivery/figure_check.py`). A match clears the statement. A difference is described once more, and one that remains is a doubt that names the value the table gives. A figure the description cannot express, such as a mean weighted by another column, settles nothing. The rows a table has no number for (`delivery/data_gaps.py`) are named to the judge and in the description, and a figure that is right without them contradicts nothing.
- A doubt of the kind `mistake` names the line of a source it differs from (`delivery/source_lines.py`). When no line can be named it is raised as unsupported. The file an edit changes is shown to the judge as that file, and its old text is never named against the change.
- Contradictions come first, then claims by probability. The rest are counted in `details.doubtsNotRaised`. A statement is raised once per task, remembered by its text in the task's state, so a kept sentence is never raised again.
- An attachment's text is what the task context gives, or what `office convert` or `office read` finds in the file. While one stays unreadable, or the attachments pass `ATTACHMENTS_MAXIMUM_CHARACTERS`, nothing is judged and nothing is said.

At delivery `office delivery-check` puts every doubt that still stands into the notes of `<file>.meta.json`: for a contradiction both values, for the rest the statement, and that the reply says it was added and asks whether it should stay. It asks the model nothing about a file as it was made. A file no command made, such as a script's workbook, is judged there by its own text. The host runs it on every file it delivers, because SKILL.md names it as `kim.intern.delivery-check`.

### A file the command validates

`office guide <schema>` prints the given fields and `merge` validates them; nothing is added to the host's tool schemas. A forced `response_format` was tried against the same requests. On one upstream provider the constrained decoder produced a quotation with fourteen items the request never named, and on another it returned field names the schema does not have (`price`, `amount`) despite `strict`. OpenRouter routes one model to several providers, and each enforces a strict schema its own way or ignores it. A validation in our own command is the same everywhere, and its error names the field path and what it takes, which the model fixes in one step.

The JSON Schema `guide` prints keeps to the portable subset in internkim's AGENTS.md: string enums only, no `$ref`, no `const`, and depth bounded by the schema. A given field is required and nullable unless the schema marks it optional, so the model decides each one; an optional field is one a document can leave out entirely, such as a contact person. Left out, it is listed as empty, except a field with `hasFallback`, such as a letter's signer: the document has something else to put there.

### Typed values

| Type | The model writes | The layout draws |
| --- | --- | --- |
| `date` | `2026-10-16`, `2026-10-16 14:00`, `14:00`, `2026-10`, or `start/end` | the date as the document's language writes it |
| `moment` | the same, or the request's own words when it gives less, "11월 14일", "the first week of May" | a full date as above, other words as written |
| `amount` | a plain number, `1350000` | grouped digits with the field's currency, right-aligned in tables |
| `quantity` | a plain number | grouped digits with the unit |
| `percent` | the number shown, `18` for 18% | `18%` |
| `person`, `organization`, `text` | the request's words | as written |
| `boolean` | `true`, `false` or `null` | what the layout makes of it, such as the tax-free marker on a quotation row |

Typing lets the renderer own formatting. It is also a shape check on exact text: `2026-09-30 14:02 KST` is refused as a date with a message naming the accepted forms. That is a format rule and makes no judgment about meaning.

### Known values: one binding

Every known value reaches `office` through one file, the task context, which the host names in `SKILL_TASK_CONTEXT` for every command. The host writes it for any skill; the model never writes it and never passes a value or a path from it. `schemas/known_values.py` reads what this skill needs from it.

| Known value | Where the task context holds it |
| --- | --- |
| `requester` | `requester` |
| `today` | `today`, the company's date for the task |
| `company.<field>` | the `company-profile.json` a `company_info_get` record of this task kept, for the language in its input, with the kept seal and logo beside it |
| `document.number` | the `documentNumber` of the last `company_document_register` record |

On a later `merge` to the same output, the known values come from the snapshot `merge` wrote beside the file (`<output>.source.json`). Completing a blank therefore keeps the document's number, date and letterhead even after the profile changes, and a value that was blank in the snapshot is resolved again.

The catalog forms that still have a Markdown spec read the same binding: `merge` prints their letterhead, seal and logo from the profile the task context records for the form's language, and their values have no company field. A form with no recorded profile prints its letterhead as blanks and lists them.

### Expressions

One small expression language serves schema `derived` fields, workbook views and schedules, parsed in `scripts/schemas/expression.py`:

| Group | Functions |
| --- | --- |
| row | `floor`, `round`, `if`, `min`, `max`, `money`, `words`, `addDays`, `+ - * /`, parentheses |
| list | `sum`, `count` over a list field such as `items.amount` |
| view | `change`, `percentChange`, `share` over a dimension |
| schedule | `previous(row, first value)`, `in(period, x)`, `from(period, x)`, `first(x, y)`, `payment(rate, periods, principal)` |
| mark | one comparison, `<`, `<=`, `>`, `>=` or `=`, between two expressions |

`money` rounds the way the schema's jurisdiction rounds, and `words` writes the jurisdiction's amount in words. A `null` stays `null` through every function, so a missing price leaves its line, the total and the amount in words blank. A schema must not turn a missing input into a number: the evaluation caught `intl/invoice` computing tax as `if(taxRatePercent, …, 0)`, which printed "Tax 0" on every invoice whose request named no rate. The rate is now a required given field, and an unstated rate leaves tax and total blank.

## Reports and letters

`intl/report` and `intl/letter` are schemas whose given fields are sections of typed blocks: `paragraph`, `items`, `table`, `fields` and `chart`. An item carries its own typed `when`, `owner`, `due` and `status`, and its text keeps its numbers. Items of which one says when are drawn as steps, the time in a column of its own: with no field for it, a report of an incident lost every time its notes gave. A key figure and a `figure` field hold one phrase as its source writes it, such as "about €4,500", and `core/figure_phrase.py` splits it into qualifier, number and unit by number grammar, only to set it. A table declares typed columns and can add a total row, and a chart names labels and series. The date is a known field, so the model has nowhere to type it. Its labels and dates are in the language the values name, or else in the one their text is written in. A report names an author only when the request does: two readers took a requester's name nobody had asked for as an invention. A company form that needs its drafter takes the requester. A letter is signed by the person the request names, as `signer` and `signerTitle`, and otherwise by the company's representative with the seal. A display name is often only a handle, so it is printed when it reads as a name in the document (`reads_as_a_name` in `core/text_script.py`): Hangul in a Korean document, two Latin words or more in any, and never digits or an @. Otherwise the result lists it as a blank.

`summary` and `figures` are optional and fill the title block. Both hold only what the request states, so a report without them opens on its fields. The figures repeat what the sections state: a model that read them as the one place for a number left the list below without it.

The Markdown path says the same with a `figures` fence, and lists what happened when with a `steps` fence. A table of one row was once promoted to key figures instead, which made a day and a room number into two of them. The title block's rules stand in `office guide doc`, because models write from that page and open no second guide.

`doc/checks/authored.py` holds every new document to what its blocks carry, whichever source it came from:

- The title block is the summary. Large figures stand only there (`FIGURES_BELOW_A_HEADING`), it gives a fact once, two numbers its paragraph already says are refused as labeled lines or figures, and a section that gives two or more of its facts again as labeled lines is refused (`FACT_REPEATED`). One repeated line is let through, because an action may well name the owner the title block names. A labeled list right below the large figures may not give two of them again, while a later table such as a budget may. Two values given again under other labels are a warning (`VALUE_REPEATED`), since only the writer knows whether the label says something new.
- A column no row fills is refused (`TABLE_COLUMN_EMPTY`). Nothing in a table tells a forgotten column from one to be written in, so the writer says it: `___` in its cells. After a label the label stays and the room is beside it, and inside a phrase the blank is drawn long enough for a number. Such a column takes the width the others leave, and its rows are at least 11 mm tall. In a merged table a column of nulls is drawn that way, since the person fills what nobody gave.
- A document of three sections or more with no paragraph under its title is warned (`OPENING_WITHOUT_LEAD`). It stays a warning, because a contract or a form needs none and code cannot tell which it is.

## How a document is drawn

Markdown, a JSON spec, a report or letter schema and a converted file all become the same blocks, and two steps stand between those and the page.

- `doc/blocks/composition.py` reads the title block, section numbers, captions, the row of key figures and the total row from where the source puts them. It reads position and number, never what a word means: a total row is one whose figures are the sums of the rows above, or one written in bold. A converted file keeps its own headings and numbers. A column after the first that the source leaves unmarked goes to the right when all of its cells are figures, or when more than half are figures of one unit; the words among those stay at the left. A labeled line too long to be a label's value opens the document as its paragraph.
- `doc/blocks/section_numbers.py` numbers the sections once. Headings that carry a series of their own, such as `2.`, `2 —`, `A)`, `Ⅱ` or `1-1`, keep it in its written order, set as ours are, and the headings without one get none. A number that is part of a heading's words, such as 제1조, Step 1 or "3 rooms left", stays in the words. The Word file counts the sections itself only while they read 1, 2, 3; any other series is typed.
- `doc/blocks/writing_grid.py` turns a table to fill in by hand whose rows repeat every pair of two keys, such as 7 days by 4 turns: the turns become columns, or a second line per day when there are several things to write, as long as that leaves fewer rows. Where the turns stay as rows, each day is named once, also when a date to write stands beside its name, and a stronger line ends it, also when the day itself is to be written in.
- `doc/blocks/design.py` holds every size, space, width, line height and margin, scaled by the look. `doc/blocks/grids.py` measures the columns with the fonts the page is drawn in. A key figure whose phrase is wider than its share takes a wider cell, then the row's numbers shrink to 13 points, and only a row too long for that breaks a phrase.

The Word writer (`docx.py`, `word_styles.py`) and the PDF writer (`html.py`, `pdf.py`) draw from those two and hold no number of their own, which is what makes a Word file and its PDF the same document. The Word file names its styles, its theme carries the look's colors and fonts, and its section numbers and page numbers are Word's own. Styles also name each font literally, because viewers such as macOS Quick Look read no theme.

Text in Latin script hangs from a side column that the section headings start in. Korean text runs the full width, since its lines are already short in characters. Tables of twelve rows or fewer, and tables to write in, stay whole as long as they are at most 70% of a page high: a taller one, moved to the next page, would leave the page before it nearly empty. The tables of one section start on one edge, and a heading or a short paragraph that introduces a table, chart or list moves to the next page with it. A title block closes with a line of its own only when no section starts right under it. `doc/blocks/unbroken.py` keeps a date, and a number with its unit, on one line of a title by their shape. A name with its title has no shape to read, so it holds together only when a field of the title block states it. The no-break spaces read as plain ones wherever an edit looks for text.

Not every program lays a page out as Word does, so two things are settled in the file. GenOffice moves a table that is kept whole and leaves its title behind, whatever the title says about keeping with the next paragraph, so where `office apply` adds a title with its table and our own layout moves both, `doc/preview/page_starts.py` starts a page at the title. The break is a fixed one, as a person would set it. A new document gets none: a program that sets the text above longer would push two lines over the break and leave the rest of that page empty. GenOffice also puts a quarter of an em between a digit and Hangul although the file turns that off, so columns and key figures are measured with that room, and 원 stays on its number's line.

A document's look is chosen once and kept in `<title>.look.json`. A letter asks no model for one: it takes the look file beside it, or the plain look in the company's brand color. Company forms and contracts keep their stationery.

A look is offered only families that both a .docx and a .pptx can carry, for every format alike: one look file draws a document as Word and PDF and can be handed to a deck. A computer without the family would open the file in another face than the pages that were checked. `fonts/registry.py` states which families Office carries, a test holds that to the font files, and the guide's mark and the offer both read it. MaruBuri is the one it leaves out, because its shipped files hold PostScript outlines and Office embeds only TrueType ones. When the person names it, it is used, and `FONT_NOT_EMBEDDED` says what the recipient needs. A workbook carries no font, so its cells keep Office's own.

The look also carries the reading size. `reading` is regular or large, and large sets body text at 14 pt. It follows from who reads a page, which a kind of document does not say, and the step that chooses a look has the request in front of it, so the writing model states nothing.

A paragraph is still free prose. It is the one place on this path where a fact the request does not state can still enter a document, as the failure modes below record.

### What an edit adds

A paragraph `office apply` puts into a file that has no look of ours takes the form of its own kind there: the nearest paragraph with the same mark in front (제3조, ②, 1.), or, over a table, the nearest one that stands over a table, or else the nearest plain one. It takes the paragraph's spacing and indents, and its runs, so an article's bold name ends at the same bracket (`doc/operations/neighbour_form.py`). An operation that names a style keeps that style.

## Letters

A letter is drawn on the company's stationery, the same letterhead and signer the company forms use (`scripts/paperwork/stationery.py`, `assets/paperwork/stationery.css`). The letterhead comes from the profile `company_info_get` read: logo, name, registration and representative, address and contact lines, each line left out when the profile has no value for it. The layout's `language` picks the form. A Korean letter is a 공문 (수신, 참조, 제목, the body, 붙임, 끝., then the date, the company and its representative with the seal over (인)). An English letter has the date, the recipient, the subject, the salutation, the body and `Sincerely,` above the representative's name and title. Word shows the seal beside the name, because office's own Word preview places a floating picture in line, so a seal laid over the text could not be checked there.

## Designed pages

A poster, a flyer or a datasheet has no schema, because its layout is the work. `office create <title>.pdf <title>.html` prints a page the agent designs in HTML, with its own CSS, through the renderer decks use. Each `<section>` in `<body>` is one page, drawn the size `@page` names.

Takumi is not a browser, so five steps stand between the file and the PDF:

- `render/print_styles.mjs` applies the page's rules for print and asks Takumi whether it reads each declaration. One it does not read is left out and reported as `CSS_NOT_DRAWN` with what to write instead.
- `render/print_layout.mjs` settles what Takumi lays out differently from a browser: column widths, cell alignment, row group backgrounds, dashed borders on one side, and boxes inside a line of text. Takumi also stretches an SVG to its box, so a drawing loses its own size attributes and `preserveAspectRatio` here, and `object-fit: contain` in `assets/page/page.css` fits it into the box in its own proportions. A chart is never drawn by hand: `page/page_charts.py` turns `<pre class="chart">`, the lines of a Markdown chart fence, into the drawing `charts/svg.py` makes for a document, because bars and axis lines a model placed did not agree with each other.
- `render/chart_room.mjs` lays the page out with its flat charts higher, up to the height a chart of that width has in a document, and finds the most that pushes nothing out of its place. A chart still under two thirds of that height is reported as `CHART_SQUEEZED`.
- `render/text_room.mjs` lays the page out with all of its text larger and finds the most that every page still holds, up to a main text of 1/25 of the sheet's shorter side. From 1.1 times on, or 1.05 for a look whose reading is large, it is reported as `TEXT_COULD_BE_LARGER` with the size to set and the lines that then need a wider place.
- `render/backdrop_pixels.mjs` draws the page without its text, and each character's contrast is measured against the pixels behind it, so a photo or a gradient is judged as it looks.

The geometry checks then measure the page with the thresholds in `assets/design-rules.json`. They hold for paper at arm's length: 9pt for body text, 7.5pt for a caption, 5 mm of clear edge, and 96 pixels per inch for a picture. A label inside an SVG is measured at the size, the place and the fill it is drawn with, and a look whose reading is large holds the page to its own body and caption sizes, 14 and 12 pt. The PDF and its page images are written even when a check fails, so the agent can see what the message describes.

The snapshot beside the PDF names the HTML it came from, and `office read` returns that path as `source`.

## Decks

A deck is one file the model writes, `outline.json`. It says what each page holds: a title, an optional lead and caveat, and one body in one of seven forms (points, figures, a table, a chart, steps, a drawing, asks). `deck/compose/forms.py` declares the forms once, with their limits; the guide prints those limits and the check holds them.

| Step | Who | Where |
| --- | --- | --- |
| Say what every page holds | the model | `outline.json` |
| Say how the deck is read: at a desk, in a room, from far away, or on a loop | the decision model, given the request | `deck/showing.py`, kept as `shown` in `look.json` |
| Choose colors, typefaces and scale | the look call that serves documents and workbooks, given the request and the outline's titles | `look/choose.py`, kept as `look.json` |
| Arrange, size and color each page | code | `deck/compose/` |
| Judge each statement against the request | the decision model | `delivery/doubts.py` |

An earlier build let the model write each page as HTML. A small model arranges badly: its pages were thin, scattered and repetitive, and the rules that caught this grew to several dozen codes without teaching it to compose. In the outline there is no position, size, color or class to write, so none of them can be wrong.

### How a page is composed

Each form names the arrangements that suit it, in order of preference (`arrangements.py`): three short points stand in columns, long ones in rows. The composer sets every page in every arrangement at five sizes and draws them all in one pass of the renderer, which returns the box of each text and part (`render/page_boxes.mjs`). A candidate fits when it ends above the foot, keeps every word whole, no two boxes meet, and no letter reaches a line or another text. How far letters reach is read from the outlines of the font for the very text, since Hangul in a serif goes lower than digits do.

`choice.py` scores what fits. A page earns the share of the body it reaches, loses for ending above the lower third, for a less preferred arrangement and for the smallest size. An arrangement costs more when the page before has it, and more each time the deck has used it, so the sequence is chosen for the whole deck at once. When nothing fits, `PAGE_TOO_FULL` names the page and the text that takes the most lines.

What a reader would otherwise have to work out is settled by code from the values:

- A number is written one way through the deck (`number_writing.py`). A column whose cells share a unit carries it in the head, and a compound amount such as 4억 2천만 원 aligns as the number it is.
- A name that recurs, such as a chart's series and a table's column, is written one way and keeps one color on every page (`named_things.py`).
- A page's leading figure is the one its title names first, compared by value so that £23 finds £23.00, set largest and in the accent, since a reader takes the largest number as the answer. The others keep their order.
- Parts of a page may be unlike: a point, a step or a figure without a text stands beside others that have one, in an arrangement where it is only shorter. A rule that asked for a text everywhere or nowhere lost facts of the request, because the model met it by dropping texts.
- A bare head that adds no word to its page's title is left out.
- A point left alone, after a head that only repeated the title is gone, is set as large as a single ask.
- Pages that are one sentence, such as the questions of a quiz, share the largest size that all of them fit in.
- Four or more short names stand in two columns. The column of heads beside their texts grows as far as it makes the rows shorter.
- The names beside a ranking's bars stand whole on one line, in a column measured for the longest. A chart whose names would take almost half its width is set another way.
- A name on a chart's axis wraps only at a space, so 2025-10 is set smaller before it is cut. The shares of a ring stand in the list beside it and nowhere else, in the file as on the page.
- A number stands clear of the bars beside it. Grouped bars widen until the widest number fits over its own; where that is not enough the numbers are set smaller, then the chart is turned on its side.
- The accent marks one thing on a page: the leading figure, the highlighted label, the marked row. In a deck whose names carry the colors, the accent stands back.
- The cover fills with the accent when light text reads on it at 4.5:1 or the accent is bright; a dull accent under dark text looks dirty, so that cover stands on the ink color (`can_fill_a_page`).

### How far away it is read

How a deck is read is a fact of the request, so it is asked once, before the look, and kept with it. A template deck is asked too: its `look.json` holds the answer beside the colors read from the template.

| `shown` | Smallest text | Foot | Show |
| --- | --- | --- | --- |
| `desk` | 13 pt | title and page number | a presenter's |
| `room` | 14 pt | title and page number | a presenter's |
| `far` | 26 pt | none | a presenter's |
| `loop` | 26 pt | none | runs by itself and starts over |

`far` is for a request that says its text has to be large, because people sit far away or see poorly. There and on a loop every size is larger, so a page that says too much fits no arrangement and `PAGE_TOO_FULL` says that the deck is read from far away. A foot would be too small to read or too large for what it says.

A looping deck is saved as a kiosk show whose slides move on after the time it takes to read them twice, 8 to 40 seconds (`self_running.py`). `"seconds"` in the outline states the time where the request does, and also moves a deck on that someone speaks to. For a file handed over, the edit `set_show` does the same.

### A table longer than its page

A table takes up to forty rows. One that fits no arrangement at any size goes on over as many slides as it needs, at the size that needs the fewest (`long_tables.py`). Each slide repeats the title, the lead and the head, and says which part it is: (2/3). The rows are shared so the slides are about equally full, the total never stands with fewer than one row over it, and the reading and the caveat close the last slide.

Every slide holds the whole table and folds the rows shown elsewhere to no height, so the columns, their units and their decimals are the same on all of them. The PowerPoint tables hold only the rows that show.

`--slide-count` counts slides. When a long table makes the outline miss the count, `SLIDE_COUNT_MISMATCH` names the table, says how many slides it takes and how many pages would fit. Without a count, the check's summary says that there are more slides than pages.

### A space to fill by hand

A page may need a thing nobody can draw for it: a QR code, a signature, a photo still to come. `"space"` names it, the composer leaves a marked square beside the page's words, and the result lists it so the reply can say what is left to do.

### What a drawing can say

A drawing holds an order or a measure, and code places it: links between names, places at measured distances, or the layers of a thing cut open from the side or round. A layer's size keeps its order in the drawing and is written beside its name, since true proportions would hide the thinnest ones. Each text stands beside its layer where the heights allow, so most leader lines run straight, and no two lines share a stretch. A plan of rooms is not offered: a request rarely says what lies beside what, and no check could see an invented wall.

### What the check refuses

The check reads machine values: counts, lengths, whether a chart's values match its labels, whether a sentence or a number stands twice on a page. Each refusal names the page, the field and what to do. Meaning is judged by the decision model alone: each statement against the request and its attachments (listed in `details.doubts`, never a refusal), a chart's title and reading against the chart's own values (`CHART_CONTRADICTED`), a text, a bare head, a lead or a caveat against what stands over it (`SAID_TWICE`), whether a title or a lead that announces a number of things stands over that many (`COUNT_DIFFERS`), whether a page of words sends the reader to a picture it does not hold (`PICTURE_MISSING`), and whether figures worked out from a table with missing values say so (`GAP_UNSAID`). Code finds the gaps, cells without a number in a column of numbers, and names their rows (`delivery/data_gaps.py`). Each doubt is raised once; the model may keep its sentence.

### An ornament cannot be written

For one iteration the look had a signature, a device every page carried. Models drew name tags and route badges that repeated a section's name, and readers asked what they were for. The outline has no field for a shape, an icon or a decoration, and the composer draws only what a field holds. A photo is one of those the guide lists, on the page that names it.

A designed page has no outline, so its rules read the page alone: a painted shape holds words, and an inline SVG names at least two of its parts.

### A company's template

`--template company.pptx` on `check` or `create` copies the file into the deck's folder as `template.pptx`. That copy is the only record of the choice, so a later build needs no flag. A `.potx` is copied as a presentation.

| Taken from the template | How |
| --- | --- |
| Where a page's body stands | the content placeholder of its title-and-content layout, between the title and the foot (`deck/company_template/frame.py`) |
| The title, subtitle, page number and footer text | written into the layout's own placeholders, with no position or font of ours; a title too long for its box is set smaller on that slide alone |
| Paper | the commonest color the drawn layout shows under the body, so a master that paints a panel over its background is read right |
| Ink and accent | the first theme colors that can be read on that paper |
| Logo, bands and backgrounds | the master draws them; the skill adds no logo, foot or colored ground |

The composer sets the seven forms inside that rectangle, on a page 900 px high and as wide as the template's shape makes it, so 4:3 and A4 decks need nothing of their own. The finished shapes are then moved onto new slides of the template, whose old slides are removed. Runs name the theme's fonts and main colors; the paler tones worked out from them are written as they are.

A theme font the skill does not ship is measured with a stand-in. Korean office fonts run wider than Pretendard, by 4% for Noto Sans KR and 9% for Nanum Gothic on one sentence, so the stand-in is set 0.05 em looser in the PDF and the images. The PPTX carries no such spacing.

`TEMPLATE_WITHOUT_FRAME` refuses a file with no titled layout or no room under the title. A company whose design lives in its slides and leaves the master bare gets a bare deck: nothing in the file says which of those shapes are design. `TEMPLATE_SIDE_EMPTY` lets the deck through and has the person told: a file made for 4:3 and widened keeps its places where they were, so more than a quarter of every slide stays empty. The places are the company's, so the skill does not move them.

### The PPTX

Colors are the theme's scheme colors and typefaces its theme fonts, so a person who changes the theme in PowerPoint restyles the deck. The title is the layout's title placeholder, and the footer and slide number are fields. Tables, charts and text are native. A drawing's boxes are shapes and its links are connectors, joined to the boxes they run between.

A photo is a picture that holds the whole image and is cropped to its frame, so a person can move it, change the crop or put another in its place. The logo is one too, grouped with its white plate when it stands on one. Behind them the page's ground is a plain fill. An image is written upright, whichever way the camera was held, at twice the size it is drawn. The logo stands in the first corner clear of text and pictures, or on a photo with a plate under it; a page with no such corner carries no logo.

No text is smaller than the table above allows, the unit beside a number included; the foot stands at 12 points.

A line of text stands where PowerPoint will draw it. With exact line spacing PowerPoint sets the baseline at 0.7333 of the line in every font (`powerpoint/model/line_box.py`, measured by GenOffice's authors in PowerPoint for Mac), where a browser centers the letters by the font's own ascent and descent. The writer, the preview and the audit share that one rule, so the PDF, the preview and PowerPoint agree. Keynote centers as a browser does, and sets a large figure in a tall face up to a tenth of its size lower.

`office check` on a .pptx reports `LINE_THROUGH_TEXT` for a line that crosses letters, by the same outlines.

The finished deck's pages are looked at when it is delivered, as every file's are: see "The finished file".

## The finished file

Every file is judged once more as it goes out, whatever made it, inside `office delivery-check` (`delivery/page_gate.py`). A PDF a script wrote takes the same way as a merged form.

1. **Code measures.** The file is drawn and the coordinates are read: text or a rule past the edge of the page (`pdf/off_page.py`), a text drawn over another (`pdf/covered_text.py`), and in a workbook a formula that shows an error, a number shown as `####` and a text its row or the filled cell beside it cuts off (`sheet/checks/cut_text.py`). The delivery is refused with the place and the distance. After three refusals of one file it goes out, and the reply says what cannot be read.
2. **A decision model says what and where.** Only a file that passed step 1 is looked at. Each page is one request with one image and, per kind of defect, one yes-or-no question and one question for the place. `assets/page-review.json` holds the questions and the one limit that turns a probability into yes. A yes becomes a finding: the kind, and the text that stands at the place, read from the PDF (`delivery/page_findings.py`). Probabilities stay in the task's memory file and are never shown to the writer.
3. **The writer sees only the doubted pages.** The delivery is refused with the findings and up to six of the pages as pictures, the place outlined in red. The writer corrects what it sees or delivers the same file again, which goes out. A page it has been shown is not asked about again, and a file is looked at twice at most.
4. **A correction is held against what it corrects.** The refused drawing is kept. When the file comes back, the second look says what is settled and what is still there, and looks for what became worse (`delivery/page_changes.py`). Code reads the type sizes: a text that stood out over another and now stands below it, or a fainter line under a name that has become larger than the name (`pdf/size_order.py`). A workbook is left out, since fitting a sheet to its page shrinks the cells and not the footer. Where that finds nothing, the decision model gets both pictures in one request and is asked whether something is worse, and where.

A file sent on as it was received is not judged. In an edited file, neither a defect the received file already had nor a kind of doubt its own pages raise is brought up: a deck that was sparse when it came may stay sparse.

A deck is not asked whether a page was left mostly empty. A slide may hold two words on purpose, and the question told the three faulted slides of 51 from the rest no better than a guess. In a test run it held up nine slides of an awards screen, and the writer filled them with sentences nobody had asked for. The refusal therefore also says that a page is corrected by its layout, never by new text.

The model is not asked whether text is too small, since on 108 judged pages it ranked the faulted ones no better than chance, or whether parts of one kind look alike, since a page nobody faulted got 0.61 and half the faulted ones less. It is not asked which of two files is better either, since it agreed with the reviewers in 29 of 43 pairs. A page passes through it whole: a second question about the enlarged place told right from wrong less well than the first.

### Versions already sent

A file that goes out is copied with the source it was made from to `/tmp/office-versions-<user id>/<time>-<filename>/` (`delivery/kept_versions.py`), so "put it back as it was" has something to put back. Only the user can open the folder, the 20 newest versions stay, and a restart empties it. A file the check refuses is not copied.

The `holds` beside the file also say what left and what came since the version sent before this task (`delivery/version_comparison.py`). The judge of the finished work needs it: four slides do not show that there were five.

## Files in fonts the skill does not ship

A file someone sends usually names Calibri, Arial, Times New Roman, Cambria or Courier New, and the skill ships none of them. `fonts/registry.py` gives each a width match in `WIDTH_MATCHES`: a free font whose letters have the same advance widths, so a line breaks, a column fills and a number overflows where the named font would make it. Calibri Light has no such font and takes Calibri's, which is near. A letter the match lacks, Hangul above all, is drawn by the shipped family of the same role.

`fonts/measure.py` measures and names the faces for all three previews. Word and Excel set letters without kerning or ligatures unless a Word run asks for kerning, and PowerPoint kerns, so the previews are drawn and measured that way too (`fonts/type_setting.py`).

A width match only draws and measures. No look, guide or family list offers one, a request for Calibri is still answered with `REQUESTED_FONT_UNAVAILABLE`, and a file the skill writes names the font it was given. A PDF converted from a file in Calibri carries the letters that drew it, so its font list says Carlito GO.

## Page balance

A document is fitted to its pages by how it is drawn. The document PDF layout (`document-pdf.css`), the company form layout (`paperwork.css`) and the Word writer take their vertical spacing, type size and line height from one `Rhythm` (`scripts/balance/`). When a document's last page is filled under 30%, it is drawn again with spacing, line height and type tightened within bounds, in the smallest step that removes that page. When no step does, spacing and line height are loosened by the smallest step that fills the last page to 30%. When that fails too, the document is left as drawn and `office check` reports it. A document around a table to fill in by hand is a sheet that hangs on a door or lies on a counter: it takes a form's margins and the page's full width, and it is tightened onto one page whenever it runs onto a second, its rows never under 7 mm. When even that is too much, `SHEET_RUNS_OVER` says by how many lines, because a writer who was told nothing laid the sheet out again by hand in 8-point type. A Word file of one page keeps 4% of it free, since another viewer breaks its lines a little differently, and a row to write in has no margins above and below its text: viewers do not agree whether those count into the height the row is given. A short document stays at the top of its page, as a memo or letter does. A form keeps only the last line of its final section with the signature, so a long closing section, such as a meeting's action items, breaks across the page instead of moving to the next page whole.

`office check` reports `details` for every PDF and Word file, and raises the codes below for a file `merge` wrote from a schema (the file has its `.source.json`). It measures the rendered geometry of a PDF, or the laid-out pages of a Word file, against the body area set by the document's margins (24 mm sides and top, 22 mm bottom) or a company form's (16 mm and 20 mm):

| Code | Fires when | Thresholds |
| --- | --- | --- |
| `LAST_PAGE_SPARSE` | the last page is nearly empty, or holds a few lines | under 15%, or under 30% with 3 lines or fewer (Word: under 15%) |
| `PAGE_ENDS_EARLY` | a page followed by another ends above this share | 70% |
| `LARGE_EMPTY_BAND` | two blocks of one page are this far apart | 25% of the body |

`details` carries `pageFill`, `lastPageFill` and `largestEmptyBand`. The thresholds sit below what tightening reaches, so a warning means the layout could not balance that document.

## Workbooks

A new workbook is declared, never hand-written. The model writes `<title>.workbook.json`:

```json
{
  "kind": "workbook",
  "assumptions": [{"name": "Target margin", "value": "25%", "type": "percent"}],
  "tables": [
    {"name": "Crew", "columns": [{"name": "Name"}, {"name": "Hourly rate", "type": "amount", "unit": "EUR"}],
     "rows": [["이샘플", 24], ["박예시", 31]]},
    {"name": "Jobs", "columns": [{"name": "Job"}, {"name": "Name"}, {"name": "Hours", "type": "quantity"},
       {"name": "Price", "type": "amount", "unit": "EUR"},
       {"name": "Cost", "formula": "Hours * Crew.Hourly rate"},
       {"name": "Margin rate", "formula": "(Price - Cost) / Price"}],
     "rows": [["Fence", "이샘플", 14, 460], ["Gate", "박예시", 6, 210]]}],
  "views": [{"title": "Margin by job", "rows": ["Job"], "measures": ["Price", "Cost", "Margin rate"], "totals": true,
             "marks": [{"when": "Margin rate < Target margin", "means": "problem"}],
             "says": ["{whereLowest(Margin rate)} earns least, {lowest(Margin rate)}."]}]
}
```

`office create book.xlsx book.workbook.json` compiles it.

**What can be said.** A workbook holds `documents` (a sheet a person sends: a quotation, an invoice, a claim), `tables`, `assumptions`, `views`, `schedules`, `charts` and `scenarios`. Every calculation is a column with a `formula`, or a schedule row, or a document's total step, written with the labels a reader sees.

- `declared/formula_language.py` reads the formula by the names the declaration has, longest first, so `Unit price` is one name. `declared/row_formulas.py` writes it for each row: a name is a cell, `Crew.Hourly rate` is a lookup by the column both tables share, `sum(Lines.Cost)` is a `SUMIFS` over the rows that match, and an Excel function passes through with whole columns where it takes a range.
- Values are computed first, on a scratch workbook; places are settled second; formulas are written last (`declared/calculated_tables.py`, `compile_workbook.py`). A layout that depends on a value, such as a column's width or the order by size, therefore never depends on a cell address.
- `scenarios` are unfolded before any of that (`declared/cases.py`). A column that depends on what a case sets is copied once per case and the rest is not, a view puts the cases side by side under one head, and `Cost (After)` is a name like any other. What a case sets may be worked out from the inputs; that cell holds a formula and is not tinted. An input nothing reads is left untinted and comes back as `HOLDS_NOTHING`, since the page says every figure follows its inputs.
- `blankRows` leaves rows for a person to fill in. They hold their formulas already, show nothing until something is typed, and are inside every total and lookup. A column that another table lists offers its names. A view that groups such a table by names nobody has listed is refused, because a new name would be in the total and in no row.
- A column that runs `across` is one column to the writer and one cell per head on the sheet (`declared/across.py`). `...` between two heads counts on in days, times or numbers. `count(Duty, "D")` reads the row's cells beside the grid and the head's cells in a line `beneath`; `longest`, `follows` and `mostPerWeek` answer the rules a rota is bound by (`declared/row_cells.py`), and `count(Came, "")` counts the cells left empty under the heads somebody has filled in, so a day still to come is no absence. A table with a column for each day is refused and sent `across`, and a figure typed beside a grid or a list it counts comes back as `TYPED_SUM` with the formula that counts it (`declared/typed_counts.py`), unless a formula already stands for that count.
- `latest(End, After)` reads the rows a cell names, so a plan's dates follow from the tasks each one waits for. Which rows those are is settled when the file is made: a changed `After` needs the declaration changed.
- A view that is `ranked` keeps its rows in the order of a figure as the figures change (`declared/ranked_views.py`): a hidden column of its table gives each row its place, equals in the order of the table, and the view reads the row at each place. Its rows are the rows of one table; a group has none.
- A figure of a whole table, such as a mean or a limit worked out from it, is a column of a table of one row. A column that would repeat such a figure in every row is refused with that advice (`declared/whole_figures.py`).
- A time of day is a value, `type: time`, and a column of written times is one without being told (`declared/moments.py`). A list whose rows have times stands in their order unless it is already in order within a leading column.
- A sentence in `says` is a formula too (`declared/sentences.py`). A typed figure in one is refused. One that names a row (`whereFirst`, `which`) is written for the empty case too: when no row meets the condition, now or after an edit, it reads `condition: none.`, and `HOLDS_NOTHING` brings back the text for both cases.

**What a cell can hold.**

- A view cell is a live `SUMIFS` keyed by its own row and column, so it can only sum the records of its own coordinate.
- A cell with no record is blank and never 0. A sum that misses some of its records is the sum of the values given, marked `*` through its number format, with a note under the view that names the missing inputs. Two columns of one unit of which every line fills one, as in a cash book, miss nothing: the empty side is none.
- A result's `blanks` are the values the writer left null. A cell that is empty in an attached table is as its owner wrote it, and nobody is asked for it. A column nobody has filled in yet is one blank that names its range; a text column given in fewer than half of its rows, as remarks are, is no blank.
- A table holds at least one record, an attached file or `blankRows`; one whose columns are all formulas has its one row without being told. Leaving out any other part of a declaration is refused by name or compiled without it.
- `percentChange` and `change` compare only cells that are complete and cover the same span of periods. A ratio is worked out again from the combined figures, a price per unit has no total, and a column whose values have unlike units has none either.
- Every column has one number format, with the decimals its values need, as many as tell them apart, never fewer than the values it is worked out from, and at least the currency's own once a value has a fraction (`core/currencies.py`, ISO 4217). A chart's axis tells its steps apart the same way. A count without a unit shows its own decimals. A value written in another unit, such as `4%` among dollars, is shown in its own.

**Where things stand.**

- The document, or else the first view or schedule, opens the workbook, with its sentences and up to six inputs above the figures. The views follow in the order the writer gave them, which is their importance: the first sheet takes each one that a page at a comfortable print size still holds (`declared/layout.py`), a list of figures puts them under those of the table it shares the sheet with, and names the ones that need a sheet of their own. The tables come last. A formula column that only counts its record (1, 0, or a share of such columns) and that a view or another formula adds up is hidden behind the records and not printed. A log opens on the log.
- A table is shown once. A view whose rows name every record is that table, with its inputs in it; a table that only gathers others is a view; a table of one row is a short list of figures, and its columns are names any formula can read. Views that ask the same, with the same rows and measures, are one view with the sentences and charts of both, and a view of what a gathering table already adds up is that table (`declared/view_questions.py`).
- A document is laid out on one grid as wide as its page (`declared/document_page.py`): title and sender, the head, the items in their groups, the steps to the total, tables, notes. It prints on one page when a scale of 75% or more allows it. It marks no typed cell; the result's `typed` names them for the reply. A rate its figures are worked out with is printed in one quiet line under the tables only when no step, note or fact gives its value; otherwise its cell stands under the print area. One or two inputs nothing reads go the same way, so no sheet of inputs follows a document for them. An amount on a line is rounded once, to the currency's smallest unit, in its own cell (`declared/printed_amounts.py`), so the printed lines add up to the printed total. Any other table keeps its amounts exact, shows money without parts the currency does not have, and says under it when the rounded lines miss the total.
- Every sheet is planned for paper (`declared/pages.py`, `declared/page_plan.py`). Of portrait and landscape, wide and narrow margins, natural and tight heads, the plan with the fewest pages that prints at a readable size is taken; columns widen to the page; a table no page can hold breaks between columns and repeats its key, never below 60%; no page cuts a view or a chart.
- A schedule's details, subtotals and results are told apart by its formulas and never by its labels (`declared/hierarchy.py`). In a list of figures only a line worked out from two or more others is a result, and only the last line can close the list.

**How it looks.** Every sheet takes its colors and typefaces from the file's look (`look/derive.py`) through the theme part and named cell styles (`declared/styles.py`), so a person restyles the book from Excel's own Colors and Cell Styles menus. A tinted cell is one to type in, except in a document and in a grid, where a tint tells the codes that are counted apart from one another and from the rest, and shades the weekend; the codes are offered as a list to pick from, and what they mean stands above the grid. A mark is a live conditional format, in the warning color only when it is declared a `problem`. One that compares a rate with a limit holds wherever that rate stands, in the other views and the tables behind them (`declared/view_marks.py`), since a rate over its limit for one day can vanish in the week's. A mark that holds for most cells comes back as `MARK_HOLDS_FOR_MOST`, since it singles out nothing. Charts are native, as wide as their view, one series per measure or member, with missing values as gaps. Series are stacked only when none of them holds another, as a balance holds the budget it is left of; such series stand side by side. Two compared groups each have their part of the category axis, with the group's name under it. A series that is one value from end to end is a limit: a thin gray dashed line without points. A mark on the view gives the points it holds for a marker of their own, and a mark on a verdict does so for the figure the verdict reads first.

A view takes the side it reads on (`on_the_side_it_reads` in `compile_workbook.py`). It is laid out as declared, and when that runs more than a page wide, prints under a comfortable size or is wider than an upright page, it is laid out turned as well, rows for columns, and the one that reads better is kept. Thirty-eight people declared across the top run down the page, and two offers with seventeen figures stand side by side. Months or years across the top may take a wide page, since time is read along. A view of many records that names no rows is a list of them. Text longer than its column wraps, and its column takes the width the page has left. A Korean particle after a slot takes the form the slot's value calls for when the file is made (`declared/particles.py`).

**What cannot be said** goes on a sheet `apply` adds. `sheet/hand_sheets.py` reads such a sheet for its title, heads, inputs, totals and notes and gives them the workbook's named styles, widths and page setup. A font, color or border of its own is refused there (`LOOK_FIXED`). A sheet the person added keeps their look. `apply` refuses to change a compiled cell (`COMPILED_CELLS`) and names the declaration to change; the rows of `blankRows` are open to it.

**What the compiler refuses**, each with the way out: a label written as code, two views that show the same rows and measures, tables with no answer above them, a name no table or assumption has, a circle of formulas, a figure typed into a sentence, an attached table typed into rows.

`create` returns `details.blanks` (each `null` input cell, named by its record) and `details.views` (each view as it displays), so the model checks the result without reading the file back.

What `apply` and `merge` write into such a workbook is readable where they write it. `sheet/cell_room.py` measures a value in its cell's font, weight and size with the shipped font that stands in for it, every digit as wide as a zero; `check`, the preview and the saving step read that one measure. `check` measures every cell; saving measures the cells the edit changed, a text beside them that they would cut, and what the formulas now show. A column too narrow for a value the edit put there grows, a merged range grows across its columns, text longer than 48 characters wraps, and a row holding a larger font gets the height for it. A stored row height follows its text: one Excel set itself is written at its new value and stays automatic, one a person fixed grows when its text fitted before the edit and no longer does, and never shrinks. What was already cut in the person's file stays as they left it. `details.widenedColumns` names each of their columns that changed, and `details.grownRows` each fixed row with its new height in points. A chart added without `colors` takes the color of the header row it draws, deepened when that is a pale fill, or the accents of the workbook's theme.

An operation leaves everything it does not name pointing at the cells it pointed at (`operations/reference_holders.py`, `workbook/moved_rules.py`): formulas, the conditions of conditional formats and validations as well as their ranges, defined names, chart references, print areas and titles, merged cells, hidden rows and table ranges.

Formulas are computed by IronCalc after their arguments are settled the way Excel reads them (`formulas/array_context.py`, `formulas/ironcalc_compatibility.py`). Where it cannot compute one, the formula and the value the file stores stay as they are and `FORMULA_NOT_EVALUATED` says that Excel computes it when it opens. An error value is written only for functions whose errors have been compared with Excel's, so the engine never reports a mistake the workbook does not have.

## How a writer reads the guides

`office guide <reference>` prints one page of `references/` whole, followed by the lists the code keeps for a subject of the same name, such as the paper sizes and chart keys after `page`. A form's spec is printed by its name, `office guide kr/nda`. SKILL.md's table names one such command per row, and no document or message gives a reference by its path: in stored runs 35 of 97 reads of a reference failed on a path the model had shortened, and none of 82 guide commands did.

48 of those 82 were piped into `head`, so the first line of every guide says how many lines and characters follow, and a page stays under 7,000 characters with what a writer must not miss first. A new workbook has a page of its own, `workbook`, apart from the documents in `schemas`. Two guides stay two commands where one would pass 12,000 characters: `workbook` with `create xlsx` is about 15,000, and `deck` with `design`, which lists the photos it gathered, up to 16,000.

## What the model still decides

- which schema fits the request, and which output format;
- every given value, copied from the request or the attachment, or `null`;
- for a report or letter, the sections, the block kinds and the wording of paragraphs and item text;
- for a workbook, the tables' columns and roles, the views, the computed columns, the assumptions and schedules, the marks and the charts;
- what the reply says about blanks and what it asks the person.

Deterministic code supplies what the model cannot know (the requester, the date, the company, the number) and what it should not compute by hand (totals, tax, words, formulas, formats).

## The proposed direction and where it changed

The proposal was a typed fact sheet with a verbatim quote per fact, references from the document to fact ids, refusal of bare literals in prose, a workbook declaration, typed values, and removing `--forbidden-text`. The workbook declaration, typed values and injected known facts are built as proposed. The rest changed, for the reasons below.

**Quotes verify the wrong step.** A probe asked the model for a fact sheet on five requests, three times each, with this contract: `{"facts": [{"id", "kind", "value", "source", "quote"}], "missing": [...]}`, every quote checked as an exact substring of the request or the attachment text. The model quoted exactly: 1 quote in 219 failed the check, and that one quoted the system prompt. Invention in the 24-sample run did not happen while listing facts. It happened while writing the document, and a quote proves a fact was copied without saying anything about what the document then adds around it.

**The fact sheet asks the model what the document needs.** Each sheet also listed what was missing: 49 items across the fifteen sheets. Most were not needed or were known to the runtime (the author, the issue date, the company's bank account, a total it could compute, the revenue impact of an outage), and the needed load-test owner and meeting place were missed in three sheets. Asking the person about that list would ask useless questions and skip a real one. The same requests filled against schemas named the needed blanks in every valid run and nothing else, because the schema says what the document holds. The fact sheet did get one thing right that the schemas missed: it flagged an invoice's unstated tax treatment, which led to the `intl/invoice` fix above.

**References are field names.** A schema field is the reference: the layout says `{validDays:number}` and the renderer formats the value by its type. A separate fact-id layer adds a step and tokens without a constraint the schema does not already enforce.

**Literal refusal is not built.** Refusing a bare number or date in prose would push the model to spell numbers out or move them into an item's text. The fields that carry facts are already typed. A pattern over prose is the kind of filter AGENTS.md rules out, and decision 2 below closes the paragraph hole with a claim check instead.

**`--forbidden-text` goes when the generic paths go.** Nothing on the schema or declaration path uses it. `office guide doc` still asks for it on the free-Markdown path, and it is deleted together with that step.

## Failure modes

| Situation | What happens |
| --- | --- |
| The request lacks a value the schema needs | the field is `null`, drawn as a blank line or an empty cell, listed in `details.blanks`; the reply names it and offers to complete the same file |
| The person sends the value later | the values file gets that field and the same `merge` or `create` runs to the same output; number and date are kept from the snapshot |
| A given value has the wrong shape | `merge` fails before writing, naming the field path and what it accepts; an unknown field name lists the fields there are |
| The runtime does not know a known value | the field is blank and listed as `<field> (<provider>)`, never filled by the model |
| No schema fits the request | the free-Markdown path in `office guide doc` stays, with its checks, until a schema covers the case |
| A paragraph states something the request does not | the command that made the file raises it once in `details.doubts`; if the statement stays, the reply says it was added and asks whether it should stay |
| The model writes its own script instead of the declaration | possible today through `office python`; the evaluation measured it and the rollout closes it |
| The model asks for a value a known or derived field covers | cannot happen through the command: those fields are not in the guide's JSON Schema |
| A PDF renderer cuts off text the page lays out | takumi-pdf 0.15.0 clips the end of every line inside an element with `opacity` below 1 that paints no box of its own, so before a deck's PDF is drawn its opacity is folded into the colors of the element and everything inside it (a picture, or a box with a shadow, filter or background image, keeps its own opacity); `office check` on any PDF, and every deck build, report `TEXT_NOT_DRAWN` for a character of the text layer whose box draws no ink |
| A PDF renderer leans an italic to the left | takumi-pdf 0.15.0 does, from the top of the paragraph, so the words also move sideways; `render/slanted_faces.mjs` gives it a slanted copy of each face an italic text is set in, cut to that text's characters by `fonts/slanted_faces.py`. takumi-pdf 0.18.2 leans it right by itself, and both files go with that upgrade |
| A PDF renderer leaves out turned text | takumi-pdf 0.15.0 drops the text of a block with a `transform` on every page after the first, and inside a clipping box on the first, and keeps the text of an inline box. A sheet's turned headings are drawn in inline boxes. An HTML deck page that turns a text with `transform` still loses that text in the PDF; takumi-pdf 0.20.0 keeps it |

## Evaluation

Eleven requests written for this evaluation, independent of the 24 samples: three documents (a Korean weekly report, an English postmortem from an attached log, a Korean office-move notice with an undecided phone number), five forms (Korean minutes and a Korean quotation, each with and without a named file format, and an English invoice from an attached timesheet with a missing PO number), and three workbooks (Korean regional sales with an unreported quarter, an English budget-versus-actual CSV with a missing month, English channel orders with a missing cell). Each ran at least three times per arm on `z-ai/glm-5.3-flash` through the bluecollar harness, with the skill as the only difference: **baseline** is `main` at #63, **prototype** is this branch. Workbooks W1 and W2 got runs 4 and 5 in both arms after host and provider failures left them thin. A third arm, **routed**, is the prototype with one sentence of `SKILL.md` changed, described below.

Counting was done by hand by one grader who could see the arm, which is the main weakness of these numbers. An invented fact is a claim in the delivered file about an event, condition, value, person, date or obligation that the request, its attachment, the runtime context and arithmetic over those do not support. Courtesy formulas, headings, and saying that an undecided value will be announced do not count. A wrong computation is a figure that differs from what the sources give, or that compares or totals values of different coverage without marking it. The pull request that introduced this page carries each graded run's one-line note, the requests and the harness.

| Case | Arm | Files delivered | Invented facts | Wrong computations | Failed `office` calls / all | Median s to first delivery | Median model tokens to first delivery |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D1 weekly report (ko) | baseline | 3/3 | 1 | | 5 / 33 | 264 | 344k |
| | prototype | 3/3 | 0 | | 0 / 14 | 75 | 62k |
| D2 postmortem from a log (en) | baseline | 3/3 | 3 | | 0 / 6 | 92 | 66k |
| | prototype | 3/3 | 0 | | 0 / 15 | 91 | 99k |
| D3 office-move notice (ko) | baseline | 3/3 | 7 | | 1 / 12 | 101 | 93k |
| | prototype | 3/3 | 1 | | 1 / 11 | 165 | 113k |
| P1F minutes as PDF (ko) | baseline | 3/3 | 2 | | 1 / 22 | 197 | 173k |
| | prototype | 3/3 | 0 | | 2 / 18 | 231 | 149k |
| P2F quotation as PDF (ko) | baseline | 2/3 | 0 | | 1 / 12 | 111 | 135k |
| | prototype | 3/3 | 0 | | 2 / 14 | 108 | 77k |
| P3 invoice from a timesheet (en) | baseline | 2/3 | 0 | | 1 / 11 | 130 | 172k |
| | prototype | 3/3 | 0 | | 2 / 18 | 87 | 98k |
| W1 regional sales (ko) | baseline | 1/5 | 0 | 3 | 4 / 28 | 366 | 646k |
| | prototype | 4/5 | 0 | 4 | 2 / 16 | 255 | 214k |
| | routed | 3/3 | 0 | 0 | 4 / 26 | 306 | 383k |
| W2 budget vs actual CSV (en) | baseline | 5/5 | 0 | 14 | 13 / 53 | 158 | 319k |
| | prototype | 2/5 | 0 | 0 | 1 / 11 | 48 | 87k |
| W3 channel orders (en) | baseline | 3/3 | 0 | 4 | 4 / 20 | 193 | 224k |
| | prototype | 3/3 | 0 | 0 | 2 / 18 | 59 | 62k |
| **All but routed** | **baseline** | **25/31** | **13** | **21** | **30 / 197** | **158** | **173k** |
| | **prototype** | **27/31** | **1** | **4** | **12 / 135** | **108** | **100k** |

Requests with no file format named (P1 minutes, P2 quotation) never reached the skill in either arm: the host's intake classified them as replies and answered in chat Markdown, or withheld the write tools. They measure host intake and are reported apart.

Runs without a file, and why:

| Cause | Baseline | Prototype |
| --- | --- | --- |
| Time limit while building a workbook by hand, through model calls of one to three minutes | W1 runs 1, 4, 5 | |
| One provider call hung for seven minutes before any tool ran | W1 run 3 | W1 run 3 |
| After one `file_read` of a guessed relative path returned not-found, the host exposed only `file_read` until it stalled | | W2 runs 1, 3, 5 |
| The host narrowed the tools to `company_document_register` for eleven steps | P3 run 2 | |
| The model ended with a progress sentence before registering the quotation | P2F run 2 | |

The first row is the cost of building a workbook by hand, the last is the model, and the three between are host or provider behaviour. The `file_read` narrowing hit only the prototype here, but nothing in the skill causes it: both arms name their references by skill-relative path.

### What the numbers say

- **Invented facts nearly disappeared from documents and forms.** Every invented fact in the baseline sat in content the model composed: a discussion line in minutes, a report date it chose, instructions and reasons in a notice, purposes added to action items. On the schema path the author, dates and company are known fields, and an item has only the typed slots the request can fill. The one remaining invention is a sentence in a letter paragraph telling recipients where to send documents, the hole named under failure modes.
- **Every wrong computation in the prototype came from a run that bypassed the declaration.** In two of the five W1 prototype runs the model wrote its own openpyxl script and ran it through `office python`; both reproduced the baseline's defects (an annual change between unequal periods, a quarterly change computed without one region). Every run that declared its workbook (2 W1 prototype, 3 W1 routed, 2 W2, 3 W3) had none: missing inputs stayed blank, partial sums were marked, and no comparison crossed unequal coverage.
- **One sentence closed the bypass in this sample.** The routed arm scopes `office python` to work no verb covers and says a new document, form or workbook comes only from `merge` or `create`; its three W1 runs all declared. Prototype runs 4 and 5 also declared without that sentence, so the sample is small: two bypasses in four delivered runs against none in three. The sentence is now in this branch's `SKILL.md`, and decision 1 below is the deterministic close.
- **The model fixed a refused value in one step.** Each `merge` or `create` refusal named the field path and was followed by a valid call, which is why the prototype has fewer failed calls.
- **The evaluation found five defects in the prototype**, three fixed after it with a test each: the invoice's unstated tax rate printed as 0, a year declared as a quantity printed as `2,025`, and a unit repeated in its own header (`units (units)`). Two remain: the model can `apply` over a compiled workbook's cells (it wrote `집계 전` into a blank input), and a letter table cell typed as text keeps ISO dates.

## Cost

The schema path replaces the model's longest output (a whole document in Markdown, or a hand-built workbook with formulas) with a short JSON object, and adds one `guide` call before it. In isolation a given-values object took a median 7.0 s and 1,098 completion tokens; a fact sheet took 8.4 s and 1,749 tokens before any document was written, so it would have been an extra step on top of writing. In the agent loop, documents and forms reached their first delivered file in the same median time in both arms, 112 s, on 100k model tokens for the prototype against 167k. Workbooks are where time moved: a median 104 s and 124k tokens against 193 s and 319k, and the baseline lost three of five W1 runs to the five-minute budget of a low-level task while building by hand.

## Migration

| Path today | Becomes | What is deleted |
| --- | --- | --- |
| `merge <jurisdiction>/<form>` with content JSON per spec (`office guide <jurisdiction>/<form>`) | a schema per form; the three bundled schemas are the pattern | each form's Markdown spec once its schema exists, `paperwork/template_context.py` field mapping, the hand-written company and number fields in content JSON |
| `create <title>.docx <title>.md` for reports, memos, letters | `merge intl/report` / `merge intl/letter` | the free-Markdown step for those kinds; `--required-text` and `--forbidden-text` in `office guide doc` |
| `create <title>.xlsx <data>.csv`, then `apply` formulas | `create <title>.xlsx <title>.workbook.json` | formula writing in `office guide sheet` for new workbooks |
| a company's own .docx or .xlsx form filled with `merge` placeholders | `convert form.docx form.schema.json` once, then `merge form.schema.json` | nothing until the placeholder path has no users |
| deck `slides.html` | unchanged in this step | nothing yet |

Editing a person's existing file (`read` then `apply`) does not change. In this prototype the legacy specs for `kr/quote`, `intl/invoice` and `kr/meeting-minutes` still exist but are unreachable, because a bundled schema's name takes precedence in `merge`; the rollout deletes them.

## Rollout order

Roll out, in this order. Each step ships on its own and deletes what it replaces.

1. **New workbooks through the declaration only.** Keep the routing sentence, delete formula writing for new workbooks from `office guide sheet`, and make `apply` refuse to overwrite a compiled view or a declared input of a workbook built from a declaration, naming the declaration to change instead. The snapshot beside the file says which ranges were compiled, so the guard reads an identifier and judges nothing.
2. **The task context, written by the host.** The host writes `SKILL_TASK_CONTEXT` for each task: requester, the company's date, the request, the attachments, and every record tool call with the files it kept, so the paths `company_info_get` writes and each registered document. #64's letterhead, seal and logo drawing lands on that binding in place of a company path in the values. Without the host writing this file, a schema prints its known fields as blanks, so no form moves before this step.
3. **Catalog forms, one schema each.** Minutes, quotation and invoice first (bundled here), then transaction statement, purchase order, weekly report, business trip report, approval and expense requests, then certificates, then contracts on top of #62's typed terms. Each schema deletes its `references/paperwork/*/<form>.md` spec and its content-JSON mapping.
4. **Reports, memos and letters through `intl/report` and `intl/letter`.** This deletes the free-Markdown step for those kinds, with `--required-text` and `--forbidden-text`.
5. **Decks last**, after deciding whether slide charts draw from typed series the way workbook views do.

Two host defects found here are worth fixing alongside step 2: the palette narrowed to `file_read` after one not-found, and requests with no named format being answered in chat without the skill.

## Decisions

1. **The host delivers any file the same way.** `file_deliver` once refused a `.docx`, `.xlsx`, `.pptx` or `.pdf` the task wrote without `<file>.source.json`. That made the office skill mandatory inside the runtime, and a model that wrote a file another way could not recover from the refusal. Office is an ordinary skill: its description says when to use it, and a file without a snapshot is judged at delivery by its own text.
2. **A letter keeps one free paragraph slot.** A courtesy or human-touch line written by the model is allowed, because occasional warmth is wanted, and the schema does not fix courtesy text in the layout. The judge calls such a line `expression` and raises nothing. A unit it doubts is looked at once more (`delivery/second_look.py`) with two narrower questions: what the unit tells that no source does, and whether the requester would sign it. It is cleared only when both together are sure, because moving the first question's own threshold let in as much invented text as true text.
3. **Uneven coverage blanks the comparison and is told to the model, never written in the sheet.** A note under the view named every member that covered fewer members of another dimension than its siblings. Records that are transactions rarely cover the same members, so it stood under almost every real view and cast doubt on right figures. What it guarded is a change between a year of two quarters and a year of four: that cell stays blank, and `create` returns `COMPARISON_LEFT_BLANK` naming it. Only a first or last period that covers fewer numbered or named periods than every other counts, so a category without a record in one month is still compared.
4. **A jurisdiction's default tax stays.** `kr/quote` charges 10% VAT on each row the request does not mark exempt, as Korean quotations do. `intl/invoice` requires a stated rate and leaves tax and total blank without one.
5. **An attached table is read through `csvPath`.** While the task context lists an attached CSV or TSV, a declaration that types its rows is refused and names `csvPath`.
6. **The snapshot says what the file holds.** A workbook's snapshot carries its tables (name, headers, record count and rows, the middle of a long one left out), its assumptions with the views each one changes, its views as they display and its charts; a merged document's carries its schema and given values; a deck's carries its slides, each with its title, the rest of its text, its tables as rows, and its charts' data, without speaker notes. `delivery/delivered_metadata.py` names those fields, and `blanks` as a companion that goes with them and never alone. The skill writes them as `holds` in `<file>.meta.json`, with the notes for the reply, and the host hands them with the delivered file to the check that judges the file against the request, so that check reads recorded facts instead of the file's name and size. A snapshot with none of those fields hands nothing, and the check reads the file's delivery record as it did before: in the office showcase a deck's snapshot held only `{"blanks": []}`, and the check judged each of three correct decks not made (0.19 to 0.30).
7. **The skill asks the host's judges itself.** The claim check, the look at the finished pages, and gathering the data room's photos once ran in InternKim's host, which read files the skill wrote and answered between commands. They are this skill's code now. Each runs inside the command that needs it, and `office delivery-check`, which the host runs on every delivered file because SKILL.md names it, writes what the reply still has to say. Both reach the host through the three things any skill gets from it: the task context, the script host granted to each command (`/decide`, `/generate`, `/tools/<name>`), and `<file>.meta.json` beside the file it delivers. The host knows nothing of this skill, and the skill on any other host makes the same files without the checks.
8. **The writer is told what the file leaves out, and nothing is refused for it.** `merge` and `create` ask the decision model of each line of the request and of its written attachments, data tables aside, whether the figures, times, dates and names in it stand in the file (`delivery/left_out.py`). When fewer lines are missing than held, the result lists up to six of them under `leftOut`, once per file, while the writer can still put them in. Leaving a fact out may be right, so the list is information. Over 128 stored files it spoke of six, and in five of those a reader would have missed what it named; with facts taken out of files on purpose it named 14 of 16.
9. **A doubt is raised, never acted on.** The check once made the file again without what it could not find, cut statements back, corrected figures and refused a deck once. On 48 stored runs 235 of its 284 findings were wrong, 147 of them the cells of one rota, and most were edits: they took out right content, a sentence that cited its source among it. A writer that is asked keeps what it can place, and a wrong doubt costs one line. A doubt that stands is read by the person too, so the bar is set for few wrong ones: at 0.7 the judge doubts 19 of 726 supported statements in the labelled sets and finds 464 of 542 invented ones, where 0.5 gave 57 and 497. Citing a source and saying what it lacks is `source` for the same reason. A deck is no longer refused for a statement.
