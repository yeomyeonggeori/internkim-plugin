---
name: company-data
description: "Record and look up company master data — metrics time series (연매출, 영업이익, MAU), history and assets (연혁, 투자 유치, 제품 출시, 특허, 인증, 수상, 레퍼런스), and the company document ledger. Use for 매출 기록, 지표 기록, 연혁 추가, 투자 이력, 회사 정보 수정, 우리가 보낸 계약서/견적서 조회, revenue record, funding history, company timeline requests. Do not use for creating documents — the office skill owns document generation."
---

# Company Data

Use the typed operations for the persistent profile, numeric time series, history and asset records, and document ledger. Their descriptors define exact fields and results. Record user-stated facts promptly and answer from stored tables rather than guessing.

## Metrics

For a new metric, first call `company_metric_list` for the relevant period. Identical data needs no write; a correction updates the existing period; only a genuinely new fact calls `company_metric_record`. Use one metric key across periods and name the `period` the way the company reports it: `2026`, `2026-H1`, `2026-Q2` or `2026-05`; a year can sit beside its halves, quarters or months. Set `basis` to `expected` for a forecast or plan and `reported` for an actual result; recording the result for a period replaces its forecast. Money goes in `amount` as `{amount, currency}` in the stated currency; never estimate exchange rates. Anything else goes in `value` with a `unit`.

Headcount is counted from members, never recorded as a metric. When it is wrong, an administrator sets a non-employee account's `kind` to other or a leaver's last day as `departureDate` with `person_update`.

## Records

For history, funding, products, certifications, IP, awards, references, or grants, first call `company_record_list` for the category and period. Identical facts need no write; changed details use `company_record_update` with the observed ID; new facts use `company_record_add`. Delete only on explicit request. Put the money a record is about, such as a round or a grant, in `amount`; use structured attributes for other repeatable details.

A round still being raised is a funding record whose `status` is in_progress, with its target in `amount`, dated when it is expected to close; when it closes, set its `status` to completed and its `amount` to what was raised. An investment deal in the CRM names its round with `fundingRoundHint`, and the round's won deals are what it has committed.

The equity ledger holds every issuance, grant, transfer and cancellation as signed lines: `company_equity_list` before writing, `company_equity_add` for each line, two lines for a transfer. To start from a shareholder register, add one opening line per holder dated on the register's day. Take share counts from the register or the issuance documents; never derive them from amounts or percentages.

## Profile

Use `company_info_get` before answering or changing profile data. Call `company_info_set` with the requested language and only changed fields. Store country-specific identifiers in `legalAttributes`; never put company facts in files or memory instead of this table.

To save a company seal or logo, ask the user to select the exact image and indicate whether it is the seal or logo. Use the attachment only if the client supports uploading a user-selected file to a signed HTTPS destination. Request the upload with `company_image_upload` using the selected image's filename, type, and the fields in the tool descriptor. Send only that file with the expected content type through the client's file-upload control to the `uploadURL` returned by InternKim. Once the upload succeeds, call `company_info_set` with the returned `storagePath` in `sealImage` or `logoImage`, as requested. Keep the signed URL private.

If the client lacks a supported upload control, leave the profile unchanged and direct the user to their [InternKim workspace](https://intern.kim) to select the file there.

## Document ledger

Search with `company_document_search` before reading a file when a ledger summary can answer the question; use `company_document_list` for inventories. Save an attached received contract under the member documents area, then register it with kind and a concise summary. Do not use this skill to create documents.

## Rules

- Record only user-stated facts; never estimate values, dates, investors, or exchange rates.
- Confirm a successful write in one line with the metric or record, period, and value so mistakes surface immediately.
- These tables feed decks, business plans, and grant applications; preserve structured facts instead of replacing them with prose.
