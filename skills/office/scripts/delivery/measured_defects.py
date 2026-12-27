from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from delivery.drawn_file import DrawnFile


WORKBOOK_EXTENSION = ".xlsx"


@dataclass(frozen=True)
class Defect:
    place: str
    told: str
    known_as: tuple[str, ...]
    page: int = 0


def measured_defects(file_path: Path, drawn: DrawnFile) -> list[Defect]:
    if file_path.suffix.lower() == WORKBOOK_EXTENSION:
        return list(workbook_defects(file_path))
    from pdf.covered_text import covered_texts
    from pdf.off_page import off_page_objects

    past = [Defect(f"page {found.page}", found.told(), (found.what,), found.page) for found in off_page_objects(drawn.pdf)]
    return past + [Defect(f"page {found.page}", found.told(), (found.text, found.over), found.page) for found in covered_texts(drawn.pdf)]


def workbook_defects(file_path: Path) -> Iterator[Defect]:
    from sheet.check_xlsx import cell_label, chart_gap_cells
    from sheet.checks.cut_text import cut_texts, place_of
    from sheet.checks.number_display import computed_values, narrow_numbers
    from sheet.formulas.evaluation import evaluate_workbook
    from sheet.workbook.access import open_workbook

    workbook, evaluation = open_workbook(str(file_path)), evaluate_workbook(str(file_path))
    value_of, chart_gaps = computed_values(evaluation), chart_gap_cells(workbook, evaluation)
    for (sheet, coordinate), value in evaluation.values.items():
        if value.is_error and cell_label(sheet, coordinate) not in chart_gaps:
            yield Defect(cell_label(sheet, coordinate), f"the formula shows {value.text}", (sheet, coordinate.rstrip("0123456789"), value.text))
    for worksheet in shown_sheets(workbook):
        for cell, _, _ in narrow_numbers(worksheet, value_of):
            yield Defect(f"{worksheet.title}!{cell.coordinate}", "the number shows as ####", (worksheet.title, cell.column_letter, "####"))
        for text in cut_texts(worksheet, value_of):
            yield Defect(place_of(text), f'the text "{text.shown}" is cut off', (worksheet.title, text.text))


def shown_sheets(workbook) -> list:
    return [worksheet for worksheet in workbook.worksheets if worksheet.sheet_state == "visible"]
