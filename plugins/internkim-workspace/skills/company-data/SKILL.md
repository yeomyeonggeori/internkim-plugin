---
name: company-data
description: "Look up the company profile, recorded metrics, business milestones and document ledger (회사 정보, 지표, 연혁, 자료)."
---

# Company information

Use `company_info_get` for the profile, `company_metric_list` for figures and `company_record_list` for milestones. Preserve each metric’s unit and reporting period. When a query returns zero records, report the empty result. For documents, start with `company_document_search` or `company_document_list` and return only the matching records.
