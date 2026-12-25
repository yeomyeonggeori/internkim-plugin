from __future__ import annotations

from decimal import Decimal

from core.office_result import INVALID_VALUE, OfficeFailure
from doc.blocks.stationery import LetterheadBlock, SignatureBlock
from paperwork.jurisdictions import JURISDICTIONS, DEFAULT_JURISDICTION
from paperwork.stationery import Signer, existing_file, letterhead_of
from schemas.resolution import Instance, render_template
from schemas.typed_values import BLANK, NUMBER_TYPES, format_value, grouped, numeric_value, parse_number


WORDS = {
    "ko": {"total": "합계", "item": "항목", "detail": "내용", "owner": "담당", "due": "기한", "recipient": "수신", "sender": "발신", "date": "일자"},
    "en": {"total": "Total", "item": "Item", "detail": "Detail", "owner": "Owner", "due": "Due", "recipient": "To", "sender": "From", "date": "Date"},
}
ITEM_DETAILS = ("date", "owner", "due", "quantity", "amount", "percent", "status")
BLANK_WHEN_NULL = ("owner", "due")
PERCENT_UNIT = "%"
KEY_FIGURES_MINIMUM = 2


def localized(text: object, language: str) -> str:
    return text.get(language) or next(iter(text.values()), "") if isinstance(text, dict) else str(text)


class MarkdownDocument:
    def __init__(self, instance: Instance):
        self.instance = instance
        self.language = instance.language
        self.words = WORDS.get(self.language, WORDS["en"])
        self.lines: list[str] = []
        self.blanks: list[dict] = []

    def text(self) -> str:
        return "\n".join(self.lines).strip() + "\n"

    def add(self, *lines: str) -> None:
        self.lines.extend(lines)

    def render(self) -> "MarkdownDocument":
        layout = self.instance.schema.layout
        for part in layout.get("parts", []):
            if part.get("for", self.language) == self.language:
                getattr(self, f"part_{part['type']}")(part)
        return self

    def company(self) -> dict:
        company = self.instance.known.get("company")
        return company if isinstance(company, dict) else {}

    def part_letterhead(self, part: dict) -> None:
        labels = next((jurisdiction for jurisdiction in JURISDICTIONS if jurisdiction.language == self.language), DEFAULT_JURISDICTION).labels
        self.add(LetterheadBlock(letterhead_of(self.company(), labels)).source(), "")

    def part_signature(self, part: dict) -> None:
        lines = tuple(line for line in (self.template(template) for template in part["lines"]) if line is not None)
        seal_mark = localized(part.get("sealMark", ""), self.language)
        stamp_path = existing_file(self.company().get("stampPath")) if part.get("stamp") else ""
        self.add(SignatureBlock(Signer(lines, seal_mark, stamp_path), part.get("align", "center")).source(), "")

    def part_enclosures(self, part: dict) -> None:
        names = [name for name in self.instance.given.get(part["field"]) or [] if name]
        if names:
            self.add(f"**{localized(part['label'], self.language)}**  ", *(f"{number}. {name}  " for number, name in enumerate(names, start=1)), "")

    def template(self, template, row: dict | None = None) -> str | None:
        return render_template(self.instance, localized(template, self.language), row, whole_blank=BLANK)

    def part_lines(self, part: dict) -> None:
        rendered = [self.template(line) for line in part["lines"]]
        self.add(*[f"{line}  " for line in rendered if line is not None], "")

    def part_heading(self, part: dict) -> None:
        heading = self.template(part["text"])
        if heading:
            self.add(f"{'#' * part.get('level', 1)} {heading}", "")

    def part_labeled(self, part: dict) -> None:
        for entry in part["rows"]:
            value = self.template(entry["value"])
            if value is not None:
                self.add(f"**{localized(entry['label'], self.language)}**: {value}  ")
        self.add("")

    def part_figures(self, part: dict) -> None:
        location = part["field"]
        figures = [(index, figure) for index, figure in enumerate(self.instance.given.get(location) or []) if figure.get("value") is not None]
        shown = [(figure.get("label") or "", format_value(figure.get("type") or "text", figure["value"], figure.get("unit") or "", self.language, f"{location}[{index}].value")) for index, figure in figures]
        if len(shown) < KEY_FIGURES_MINIMUM:
            self.add(*(f"**{label}**: {value}  " for label, value in shown), "")
            return
        for cells in ([label for label, _ in shown], ["---"] * len(shown), [value for _, value in shown]):
            self.add("| " + " | ".join(cells) + " |")
        self.add("")

    def part_sections(self, part: dict) -> None:
        sections = self.instance.given.get(part["field"]) or []
        for section_index, section in enumerate(sections):
            if section.get("heading"):
                self.add(f"## {section['heading']}", "")
            body_start = len(self.lines)
            blocks = section.get("blocks") or []
            for block_index, block in enumerate(blocks):
                self.block(block, f"{part['field']}[{section_index}].blocks[{block_index}]")
            if blocks and len(self.lines) == body_start:
                self.add(BLANK, "")

    def block(self, block: dict, location: str) -> None:
        kind = block.get("type")
        if kind == "paragraph":
            if block.get("text"):
                self.add(block["text"], "")
        elif kind == "items":
            self.items(block, location)
        elif kind == "table":
            self.table(block, location)
        elif kind == "fields":
            self.fields(block, location)
        elif kind == "chart":
            self.chart(block, location)

    def items(self, block: dict, location: str) -> None:
        shown = [(index, item) for index, item in enumerate(block.get("items") or []) if any(value is not None for value in item.values())]
        for number, (index, item) in enumerate(shown, start=1):
            marker = f"{number}." if block.get("numbered") else "-"
            self.add(f"{marker} {self.item_line(item, f'{location}.items[{index}]')}")
        if shown:
            self.add("")

    def item_line(self, item: dict, location: str) -> str:
        details = [self.item_detail(item, name, location) for name in ITEM_DETAILS if item.get(name) is not None or name in BLANK_WHEN_NULL and name in item]
        text = item.get("text") or BLANK
        return f"{text} — {' · '.join(details)}" if details else text

    def item_detail(self, item: dict, name: str, location: str) -> str:
        label = f"{self.words[name]} " if name in ("owner", "due") else ""
        value = item.get(name)
        if value is None:
            self.blanks.append({"field": f"{location}.{name}", "label": f"{item.get('text') or ''} {self.words.get(name, name)}".strip()})
            return f"{label}{BLANK}"
        value_type = {"date": "date", "due": "date", "amount": "amount", "quantity": "quantity", "percent": "percent"}.get(name, "text")
        unit = item.get("currency", "") if name == "amount" else item.get("unit", "")
        return f"{label}{format_value(value_type, value, unit, self.language, f'{location}.{name}')}"

    def table(self, block: dict, location: str) -> None:
        columns = block.get("columns") or []
        rows = block.get("rows") or []
        if not columns:
            raise OfficeFailure(INVALID_VALUE.issue(f"{location}.columns: a table needs its columns", f"{location}.columns"))
        decimals = [column_decimals(column, index, rows, location) for index, column in enumerate(columns)]
        if block.get("caption"):
            self.add(f"*{block['caption']}*", "")
        self.add("| " + " | ".join(column_header(column) for column in columns) + " |")
        self.add("|" + "|".join("---:" if column.get("type") in NUMBER_TYPES else "---" for column in columns) + "|")
        for row_index, row in enumerate(rows):
            cells = [self.cell(columns[index], row[index] if index < len(row) else None, f"{location}.rows[{row_index}][{index}]", row, decimals[index]) for index in range(len(columns))]
            self.add("| " + " | ".join(cells) + " |")
        if any(column.get("summed") or column.get("overall") is not None for column in columns):
            self.add("| " + " | ".join(self.total_cell(index, column, rows, location, decimals[index]) for index, column in enumerate(columns)) + " |")
        self.add("")

    def cell(self, column: dict, value: object, location: str, row: list, decimals: int = 0) -> str:
        if value is None:
            self.blanks.append({"field": location, "label": f"{row[0] if row and row[0] is not None else ''} {column.get('name') or ''}".strip()})
            return " "
        value_type = column.get("type", "text")
        if value_type in NUMBER_TYPES:
            return grouped(parse_number(value, location), decimals)
        return format_value(value_type, value, column.get("unit", ""), self.language, location).replace("|", "/")

    def total_cell(self, index: int, column: dict, rows: list, location: str, decimals: int) -> str:
        if index == 0:
            return f"**{self.words['total']}**"
        if column.get("overall") is not None:
            return f"**{self.cell(column, column['overall'], f'{location}.columns[{index}].overall', [], decimals)}**"
        if not column.get("summed") or column.get("type") not in ("amount", "quantity"):
            return " "
        values = [numeric_value(row[index] if index < len(row) else None, location) for row in rows]
        if any(value is None for value in values):
            return " "
        return f"**{self.cell(column, sum(values, Decimal(0)), location, [], decimals)}**"

    def fields(self, block: dict, location: str) -> None:
        self.add(f"| {self.words['item']} | {self.words['detail']} |", "|---|---|")
        for index, entry in enumerate(block.get("fields") or []):
            value = entry.get("value")
            label = entry.get("label") or ""
            if value is None:
                self.blanks.append({"field": f"{location}.fields[{index}].value", "label": label})
                shown = BLANK
            else:
                shown = format_value(entry.get("type") or "text", value, entry.get("unit") or "", self.language, f"{location}.fields[{index}].value")
            self.add(f"| {label} | {shown} |")
        self.add("")

    def chart(self, block: dict, location: str) -> None:
        series = block.get("series") or []
        if any(value is None for entry in series for value in entry.get("values") or []):
            raise OfficeFailure(INVALID_VALUE.issue(f"{location}.series: a chart cannot draw a blank value", f"{location}.series", "leave the point out of the chart; a table beside it can keep the blank"))
        lines = ["```chart", f"type: {block.get('chart') or 'column'}", f"labels: {', '.join(str(label) for label in block.get('labels') or [])}"]
        if block.get("caption"):
            lines.append(f"title: {block['caption']}")
        lines.append("series: " + "; ".join(f"{entry.get('name')}: {', '.join(chart_number(value) for value in entry.get('values') or [])}" for entry in series))
        self.add(*lines, "```", "")


def column_decimals(column: dict, index: int, rows: list, location: str) -> int:
    cells = [*(row[index] for row in rows if index < len(row)), column.get("overall")]
    numbers = [number for number in (numeric_value(cell, location) for cell in cells) if number is not None]
    return max((-min(number.normalize().as_tuple().exponent, 0) for number in numbers), default=0)


def column_header(column: dict) -> str:
    unit = PERCENT_UNIT if column.get("type") == "percent" else column.get("unit") or ""
    name = column.get("name") or ""
    names_its_unit = f"({unit})" in name.replace(" ", "") or unit == PERCENT_UNIT and PERCENT_UNIT in name
    return f"{name} ({unit})" if unit and not names_its_unit and column.get("type") in NUMBER_TYPES else name


def chart_number(value: object) -> str:
    number = numeric_value(value, "chart")
    return grouped(number).replace(",", "") if number is not None else ""
