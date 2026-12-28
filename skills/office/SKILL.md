---
name: office
description: Create, read, edit, validate, and attach office files — Word .docx, PDF, Excel .xlsx/.csv/.tsv, slide decks (HTML, PDF, PPTX), one-page posters and flyers, and standardized company forms and contracts on letterhead. Use for reports, memos, letters, notices, invitations, workbooks, formulas, decks, pitch decks, PowerPoint, Keynote, 워드, 문서, 보고서, PDF, 안내문, 포스터, 전단지, 초대장, 엑셀, 스프레드시트, 표, 발표자료, 파워포인트, 피피티, 견적서, 거래명세서, 청구서, 발주서, 품의서, 지출결의서, 회의록, 주간업무보고, 출장보고서, 재직증명서, 경력증명서, 휴가신청서, 위임장, 오퍼레터, 근로계약서, 비밀유지계약서, NDA, 업무협약서, MOU, 용역계약서, quotation, invoice, purchase order, certificate, and contract requests. Use it whenever a task makes or changes one of these files, even a one-line PDF, instead of writing the file with a script, because it sets the layout and fonts and checks the file before it is sent.
compatibility: "Requires python3, uv, and bun or node 18; no browser or office suite. `scripts/office setup` prepares the Python packages, the renderer and the OCR engine once, and InternKim's host install runs it; no other command installs anything. Company forms and reading attached files need InternKim's tool server."
metadata:
  kim.intern.delivery-check: "scripts/office delivery-check"
  kim.intern.tool-references: "read company_info_get company_info_set company_image_upload company_document_register company_document_update company_document_upload company_document_list company_document_search"
---

# Office Files

One command, `<skill>/scripts/office <verb> <file> [options]`, makes and checks every office file. The verbs mean the same for every format, and the file's format picks what each does: `create` makes a new file from a source, `read` lists what a file holds, `apply` edits it with a batch of operations, `merge` fills a template or a bundled form, `check` finds what is wrong before delivery, `render` draws pages to look at, `convert` turns a file into another format. `<skill>/scripts/office --help` lists what each verb takes, and `office <verb> --help` its options.

## Route the work

Run the row's guide before the work and read all of it: its first line says how long it is.

| Work | Command | Guide to read first |
| --- | --- | --- |
| Report, weekly report, status update, memo, postmortem, letter, or official notice on letterhead (공문), as .docx or .pdf | `merge intl/report` or `merge intl/letter` with the given values | `office guide schemas` |
| Page people look at, as PDF: announcement, poster, flyer, invitation, one-pager, datasheet, menu, programme | `create <title>.pdf <title>.html`, a page you design | `office guide page` |
| Other long-form document, as .docx or .pdf | `create <title>.docx <title>.md` | `office guide doc` |
| Change an existing .docx | `read`, then `apply` | `office guide doc` |
| Change an existing .pptx | `read`, then `apply` | `office guide deck` |
| Read, look at, take apart or change an existing PDF | `read`, `render`, `apply` | `office guide pdf` |
| New workbook, from the request or an attached CSV or TSV: data, summaries, comparisons, forecasts, charts | `create <title>.xlsx <title>.workbook.json` | `office guide workbook` |
| Change a workbook the person already has | `read`, then `apply` | `office guide sheet` |
| Deck, presentation, PPTX | `outline.json`, checked, then `create build/<deck>.pptx .` | `office guide deck` |
| Fill a user's .docx, .xlsx or .pptx template | `merge` | `office guide doc` |
| Quote, invoice, meeting minutes or another document the form catalog has, PDF unless another format is named: transaction statement, purchase order, approval request, expense approval, business trip report, leave request, employment certificate, career certificate, power of attorney, offer letter, employment contract, NDA, MOU, service agreement | `merge <jurisdiction>/<form>` | `office guide paperwork` |
| Another format of a file | `convert` | `office guide convert` |
| Verify before attaching | `check`, `render` | the guide its row names |

A document the catalog has belongs to `merge <jurisdiction>/<form>` whatever wording the request uses, unless it asks for a spreadsheet: its letterhead, approval boxes, seal, and fixed clauses live there, and `create` is only for documents the catalog lacks. Work no verb covers, such as merging PDFs, goes in a task-local Python file run with `<skill>/scripts/office python <script.py> [arguments]`. That script never writes a new document, form, or workbook: those come only from `merge` or `create` in the table above, which compute every total, formula, and format from the values you give.

## Rules for every format

**Source truth.** Supplied files and pasted data are the source of truth. Preserve names, products, people, dates, amounts, IDs, and units exactly. Call a person by name, never he or she, unless a source gives the pronoun. A value the document needs that no source states is left blank, never invented: in a schema it is `null`. When the request asks to explain, teach or advise on a subject without supplying the content, write what people who know the subject agree on, specific enough to act on, and never as this company's own rule, tool or record or with a statistic nobody gave. The file speaks only to its reader: never of the request, of being written, or of the notes and what they leave out, unless that reader works from those papers, as with a chronology or a reconciliation. What nobody gave is a blank in the file and a line in your reply. A statement nothing supports is left out, not softened with "may", "could" or "it is proposed". Deliver the document anyway; the reply names each blank field from the result's `details.blanks` and offers to complete the same file when the person sends the values. `details.doubts` names statements your sources may not hold: correct your source file, or keep a statement when you know where it comes from.

**The case.** Prose that reports, proposes or asks answers what its reader wants to know next. Say after a fact what follows from it for them. Work out the figure their decision turns on, counting every cost of each way compared, and show it beside the figures it comes from. Where they must choose, say which choice the facts favour and on what condition. A doubt they will raise stands as they would ask it, with the answer the source gives.

**Totals.** Compute totals from the source numbers in code and check that they equal any total the source states before writing the file.

**Earlier files.** For a file from an earlier task, use its workspace copy, not a delivered attachment, and read its exact path before answering about it or changing it. Keep the same filename for every later edit. Each version that was delivered is kept with the source it was made from in `/tmp/office-versions-$(id -u)/<time>-<filename>/`. When the person wants back something an earlier version had, or that whole version, list that folder, take the part from the version they mean and copy it unchanged, words and look alike; never write it again from memory. When that version is no longer there, say in the reply that you made it anew.

**File naming.** Documents, PDFs, and workbooks live at `~/documents/<title>.<ext>`, with any Markdown or HTML source beside them. Decks live in `artifacts/<deck-slug>/` and deliver from `artifacts/<deck-slug>/build/`. A company form is written there too, then filed in the data room under its registration.

**Results.** Every command prints one JSON result: `status` is ok, warning, or error, and each issue carries a stable `code`, a `location`, a `suggestion` sentence, and `fix`: operations to pass as they are to `apply` on the same file once any `<value>` is filled in. `<skill>/scripts/office guide <kind>` indexes a kind of file's commands and codes, `guide <verb> <kind>` one command's fields, and `guide <verb> <kind> <operation>` one operation's.

**Verify before attaching.** Run `check` on the final file. `file_deliver` then draws every page itself: it refuses a file with content off the page or cut off in a cell, and shows you once the pages a reviewer doubts, so do not open renders first. Where there is no `file_deliver`, look at the pages `render` draws. Pass each source name, date, total, and key label as its own `--required-text`; a value is matched whole, commas included. A file made by `merge <schema>` or from a workbook declaration needs neither: code drew its layout from your values, so read its result's `blanks` and `views` and deliver it, without `check` or `render`. A page made from HTML was checked as it was drawn: look at the images its result names. Read every warning, revise real problems, then attach only the accepted final output.

**Look.** The command chooses each file's look from the request and the file's own headings. When the person asks for a color, a mood or a font, or wants files to match, run `office guide look`. Never set a color, a font or a size outside the look.

**Fonts.** The skill ships its fonts and draws every page with them; `<skill>/scripts/office guide` lists each family and its kind. A .docx or .pptx carries the shipped fonts it uses; a workbook cannot, so its cells keep Office's own.

**Dependencies.** `<skill>/scripts/office setup` prepares everything the commands read, and no other command installs anything. A command that reports `DEPENDENCIES_UNAVAILABLE` or `RENDERER_UNAVAILABLE` names the setup to run; when that setup cannot write into the skill directory, tell the user the skill was not prepared. Never run pip or uv yourself.

**Tool server.** Only company forms (`company_info_*`, `company_image_upload`, `company_document_*`) and reading an attached file (`read`) call InternKim's tool server.

**Company forms.** Every form comes as `kr/` and `intl/`, and the company's working language picks one: call `company_info_get` without a language, and its `language` is that working language. `ko` takes `kr/`, any other `intl/`, and the document is written in that language. Where the company is registered, the profile's `jurisdiction`, its registration numbers and its currency never pick the form, so a company registered in Korea that works in English quotes in won on `intl/quote`. Only a request that names the document's language overrides this; the language the request is written in names none.

**Contracts.** A contract is a draft for review; say so when delivering it, without adding disclaimer text to the document.
