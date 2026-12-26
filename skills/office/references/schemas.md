# Documents From Schemas

A schema says what a document holds. Its given fields are the only values you write: the facts the request and its attachments state. The runtime fills the rest: today's date, the company letterhead, seal, bank account and registered document number, and on a company form the requester. `merge` computes amounts, tax, totals and amounts in words. You never write a layout, a date of issue, a total or an author the request does not name.

## Fill one

1. Pick the schema: `<skill>/scripts/office guide schema` lists them. `intl/report` is for reports, status updates, memos and postmortems, `intl/letter` for a letter or official notice on letterhead, and a company form, such as a quotation, takes the `kr/` or `intl/` name SKILL.md picks from the company's working language: fill it here when this list has that name, and by its spec there otherwise.
2. Run `<skill>/scripts/office guide <schema>`. It prints the given fields as JSON Schema.
3. For a company form or a letter, call `company_info_get` without a language, which answers in the company's working language, or with the language the request names, and, for a company form, `company_document_register`; `merge` prints the letterhead from the profile the first answers and the number the second returns. Never copy either into the values.
4. Write the values as one JSON object at `~/documents/<title>.values.json`. Copy names, figures and dates exactly as the request writes them; dates are `YYYY-MM-DD`, numbers are plain numbers.
5. A value the document needs that the request and attachments do not state is `null`, never a guess, a placeholder word or a value from an example. Leave out an optional field that does not apply.
6. Run `<skill>/scripts/office merge <schema> ~/documents/<title>.values.json <output>`, where `<output>` is `~/documents/<title>.<pdf|docx>`. A company form is then filed in the data room as `office guide paperwork` says. An error names the field path and what it takes; fix that field and run it again. Deliver the file at the path merge wrote; a copy elsewhere is not delivered.
7. Deliver the file without `render` or `check`; code drew the layout, and the host checks the values you wrote against the request when you deliver it. The result's `details.blanks` lists every blank field, each drawn as a blank line: name exactly those, and say the person can fill them in by hand or send the values for you to complete the same file. `details.emptyOptional` lists optional fields left empty, such as a spec column; mention them as empty, not as blanks. Name no blank and no file the result does not list.
8. When you deliver the file, the host leaves blank any value the request, its attachments and the runtime facts do not support, and lists it with the other blanks in the delivery result; name those blanks the same way.

## Complete or correct it

When the person sends a missing value or a correction, change only those fields in the same values file and run the same `merge` to the same output. The file keeps its document number and date.

## Reports and letters

`intl/report` and `intl/letter` hold sections of blocks you choose from: `paragraph`, `items`, `table`, `fields` and `chart`. Write a section, item, row or paragraph only for content the request gives. A report's `figures` repeat numbers its sections state, so a number is never only there. A table's cells follow its columns' types. A total row appears when a column is `summed` (counts, amounts) or gives its `overall` figure (an average or a rate, which never adds up).
