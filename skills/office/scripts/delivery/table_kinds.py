from __future__ import annotations

from host import script_host


WORKED, RECORD, FORM = "worked", "record", "form"
TABLE_KINDS = {
    WORKED: "the cells are what the writer was asked to work out, assign, schedule, calculate, classify or lay out from people, rules or figures the sources give; nobody expects the sources to hold these cells",
    RECORD: ("the cells state names, prices, amounts, readings, results, dates, terms or features, such as only the person or their files can give, whether the request or an attachment states them or not; "
             "a price list, a quote, an invoice or a budget is record, also when it adds up its lines"),
    FORM: "the cells are labels, or blanks for the reader to fill",
}
ABOUT = "tables holds the tables of the document; firstColumn lists the first cells of a table's rows, and rows its first three."
QUESTION = "Which kind of table is tables.{key}? The kinds are defined in tableKinds. Judge only which kind the table is. Do not judge whether its cells are right, and do not add a kind."


def table_state(tables: list[dict]) -> dict:
    shown = [{name: value for name, value in table.items() if name != "path"} for table in tables]
    return {"aboutTables": ABOUT, "tableKinds": TABLE_KINDS, "tables": {table_key(index): table for index, table in enumerate(shown)}} if tables else {}


def table_questions(tables: list[dict]) -> dict:
    return {table_key(index): script_host.choice_question(QUESTION.format(key=table_key(index)), {kind: kind for kind in TABLE_KINDS}) for index in range(len(tables))}


def answered_kinds(tables: list[dict], answers: dict) -> dict[str, str]:
    return {table["path"]: str((answers.get(table_key(index)) or {}).get("choice") or "") for index, table in enumerate(tables)}


def table_key(index: int) -> str:
    return f"table{index}"
