# Documents From Schemas

A schema says what a document holds. Its given fields are the only values you write: the facts the request and its attachments state. The runtime fills the rest. It writes the requester, today's date, the company letterhead, seal, bank account and the registered document number, and `merge` computes amounts, tax, totals and amounts in words. You never write a layout, a date of issue, a total or an author the request does not name.

## Fill one

1. Pick the schema: `<skill>/scripts/office guide schema` lists them. `intl/report` is for reports, status updates, memos and postmortems, `intl/letter` for a letter or official notice on letterhead, and a company form, such as a quotation, takes the `kr/` or `intl/` name SKILL.md picks from the company's working language: fill it here when this list has that name, and by its spec there otherwise.
2. Run `<skill>/scripts/office guide <schema>`. It prints the given fields as JSON Schema.
3. For a company form or a letter, call `company_info_get` without a language, which answers in the company's working language, or with the language the request names, and, for a company form, `company_document_register`; `merge` prints the letterhead from the profile the first answers and the number the second returns. Never copy either into the values.
4. Write the values as one JSON object at `~/documents/<title>.values.json`. Copy names, figures and dates exactly as the request writes them; dates are `YYYY-MM-DD`, numbers are plain numbers.
5. A value the document needs that the request and attachments do not state is `null`, never a guess, a placeholder word or a value from an example. Leave out an optional field that does not apply.
6. Run `<skill>/scripts/office merge <schema> ~/documents/<title>.values.json <output>`, where `<output>` is `~/documents/<title>.<pdf|docx>`. A company form is then filed in the data room as `references/paperwork.md` says. An error names the field path and what it takes; fix that field and run it again. Deliver the file at the path merge wrote; a copy elsewhere is not delivered.
7. Deliver the file without `render` or `check`; code drew the layout, and the host checks the values you wrote against the request when you deliver it. The result's `details.blanks` lists every blank field, each drawn as a blank line: name exactly those, and say the person can fill them in by hand or send the values for you to complete the same file. `details.emptyOptional` lists optional fields left empty, such as a spec column; mention them as empty, not as blanks. Name no blank and no file the result does not list.
8. When you deliver the file, the host leaves blank any value the request, its attachments and the runtime facts do not support, and lists it with the other blanks in the delivery result; name those blanks the same way.

## Complete or correct it

When the person sends a missing value or a correction, change only those fields in the same values file and run the same `merge` to the same output. The file keeps its document number and date.

## Reports and letters

`intl/report` and `intl/letter` hold sections of blocks you choose from: `paragraph`, `items`, `table`, `fields` and `chart`. Write a section, item, row or paragraph only for content the request gives. A report's `figures` repeat numbers its sections state, so a number is never only there. A table's cells follow its columns' types. A total row appears when a column is `summed` (counts, amounts) or gives its `overall` figure (an average or a rate, which never adds up).

## Workbooks

A new workbook is a declaration at `~/documents/<title>.workbook.json`, built with `<skill>/scripts/office create ~/documents/<title>.xlsx ~/documents/<title>.workbook.json`. `office guide create xlsx` lists its fields. You never write a cell reference, a number format, a color or a page setting: the compiler writes them. The document, or else the first view or schedule, opens the workbook, under its title, its sentences and up to six inputs; small views stand under it, a wide or long one takes its own sheet, and the tables follow. Labels are for the reader: words with spaces, no code names, no units.

A quotation, invoice, order, settlement or claim, anything a person sends or prints as a sheet, is a `documents` entry and needs no view: who, when, where and terms are `facts`, never notes; the lines are `items`; the steps from them to the grand total are `totals`; a payment plan is one of its `tables`.

The first view holds the columns the request asks for, and its `says` answers the request in one to three sentences whose figures are formulas: `{count(Margin rate < Target margin)} of {count()} boats are under the target: {which(Margin rate < Target margin)}.`

Declare each table's columns with a type and a unit. An attached CSV or TSV is read through `csvPath`, the attachment's path, never typed into rows; `create` refuses typed rows while an attached table is unread. A file that must be cleaned first goes through a script that writes a new CSV: it drops repeats and mends dates and numbers, and leaves every name and code spelled and capitalized as the source has it. Rows from the request's own text are given exactly as it writes them, with `null` for a value it leaves unknown and 0 for none.

Every calculation is a column with a `formula`, written with the labels themselves: `Quantity * Unit price`; `Hours * Crew.Hourly rate` reads another table by the name both share; `sum(Lines.Cost)` adds the matching rows of another table. A calculation per thing (product, job, person) is a table with one row per thing and one formula column per step. A rate for some members only is a small table of those members, read with `IFERROR(Rises.Rise, 0)`. A value a person may change is an assumption, never a figure typed into a formula. The view then lists the columns the request asks for, typed or computed.

In a view, `rows` go down and `columns` across: spend by department and month is `"rows": ["Department"], "columns": "Month", "measure": "Spend", "totals": true`. Without `columns`, `measures` stand side by side. `add` compares members with `percentChange(Revenue, Year)`, `change(Revenue, Year)` or `share(Revenue, Region)`, and `marks` colors the cells where a comparison such as `Actual > Budget` holds; add `"means": "problem"` only when that is bad news. A forecast, model or repayment plan is a `schedule`: one formula per row, repeated over the periods, that reads `assumptions` by name and the period before with `previous(row, first value)`. A chart names a view or a schedule.

The result's `details.views` shows each view as it displays, and `details.blanks` the missing inputs; check those instead of reading the file back, and quote every figure the reply names from `details.views` as it displays there, never a sum or ratio you work out yourself. A figure missing an input counts the values given, is marked `*`, and the note under its view names what is missing. A comparison whose sides cover different periods stays blank and comes back as `COMPARISON_LEFT_BLANK`; the other figures stand. To change or complete the workbook, change the declaration and run the same `create` to the same file; `apply` refuses to change a compiled cell. Change a user's existing workbook with `references/sheet.md`.
