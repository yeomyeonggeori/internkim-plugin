from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

from delivery.nested_office import nested_result
from delivery.units import Units, grid_units, series_units, text_units


PAGE_PARTS = ("header", "footer")
PDF_PAGES_MAXIMUM = "100000"
FORMULA_MARK = "="


def read_units(file_path: Path) -> Units:
    reader = READERS.get(file_path.suffix.lower())
    return reader(file_path) if reader else Units()


def shown_text(file_path: Path) -> str:
    return pdf_text(file_path) if file_path.suffix.lower() == ".pdf" else "\n".join(read_units(file_path).texts)


def pdf_text(file_path: Path) -> str:
    pages = (nested_result("read", str(file_path), "--limit", PDF_PAGES_MAXIMUM).get("details") or {}).get("pages") or []
    return "\n".join(page.get("text") or "" for page in pages)


def docx_units(file_path: Path) -> Units:
    from doc.model.body import block_kind, body_block_elements, element_text, table_cell_texts, wrap_block
    from doc.model.charts import describe, document_charts
    from doc.model.package import open_document
    from doc.read_docx import describe_section

    document = open_document(str(file_path))
    elements = body_block_elements(document)
    parts, title = [], ""
    for index, element in enumerate(elements):
        kind, path = block_kind(element, document), f"docx/{index}"
        if kind == "table":
            parts.append(grid_units(table_cell_texts(wrap_block(element, document)), path, title or "table"))
            continue
        text = element_text(element)
        title = text.strip() if kind == "heading" and text.strip() else title
        parts.append(text_units(text, path, title or text))
    parts += [text_units(section[part], f"docx/{part}/{section['index']}", part) for section in map(describe_section, document.sections, range(len(document.sections))) for part in owned_parts(section)]
    return Units.joined([*parts, *(series_units(describe(chart), f"docx/chart/{chart.index}", "chart") for chart in document_charts(document, elements))])


def owned_parts(section: dict) -> list[str]:
    return [part for part in PAGE_PARTS if section[part] and (section["index"] == 0 or not section[f"{part}LinkedToPrevious"])]


def pptx_units(file_path: Path) -> Units:
    from pptx import Presentation

    from powerpoint.description import describe_presentation

    presentation = Presentation(str(file_path))
    slides = describe_presentation(presentation, list(range(1, len(presentation.slides) + 1)), False)["slides"]
    return Units.joined(shape_units(shape, f"pptx/{slide['slide']}/{shape['index']}", f"slide {slide['slide']}") for slide in slides for shape in flattened(slide.get("shapes") or []))


def shape_units(shape: dict, path: str, title: str) -> Units:
    return Units.joined([grid_units(shape.get("rows") or [], path, title), text_units(shape.get("text") or "", path, title)])


def flattened(shapes: list[dict]) -> Iterator[dict]:
    for shape in shapes:
        yield shape
        yield from flattened(shape.get("shapes") or [])


def xlsx_units(file_path: Path) -> Units:
    from sheet.hand_sheets import filled_blocks, is_table
    from sheet.workbook.access import open_workbook

    return Units.joined(region_units(block, is_table(block)) for sheet in open_workbook(str(file_path)).worksheets for block in filled_blocks(sheet))


def region_units(rows: list[list], is_table: bool) -> Units:
    first = rows[0][0]
    sheet = first.parent.title
    if not is_table:
        return typed_only(Units.joined(text_units(cell_text(cell), f"xlsx/{sheet}/{cell.coordinate}", sheet) for row in rows for cell in row))
    columns = sorted({cell.column for row in rows for cell in row})
    return typed_only(grid_units([texts_under(columns, row) for row in rows], f"xlsx/{sheet}/{first.coordinate}", sheet))


def texts_under(columns: list[int], row: list) -> list[str]:
    texts = {cell.column: cell_text(cell) for cell in row}
    return [texts.get(column, "") for column in columns]


def cell_text(cell) -> str:
    from sheet.workbook.access import formula_text, json_value

    return formula_text(cell) or str(json_value(cell.value))


def typed_only(units: Units) -> Units:
    return Units(tuple(claim for claim in units.claims if not claim.text.startswith(FORMULA_MARK)), units.tables)


def html_units(file_path: Path) -> Units:
    from delivery.block_units import units_of_blocks
    from convert.html_to_blocks import read_html_blocks
    from core.office_inputs import read_text_input

    return units_of_blocks(read_html_blocks(read_text_input(str(file_path))))


READERS: dict[str, Callable[[Path], Units]] = {".docx": docx_units, ".pptx": pptx_units, ".xlsx": xlsx_units, ".html": html_units, ".htm": html_units}
