from __future__ import annotations

from dataclasses import dataclass

from openpyxl.styles.styleable import StyleableObject

from sheet.checks.number_display import ValueOf
from sheet.operations.formatting import changed_alignment
from sheet.operations.styling import HeaderOverFormulas, is_number
from sheet.workbook.package import Package, main_tag, worksheet_parts


@dataclass(frozen=True)
class PreparedHeader:
    header: HeaderOverFormulas
    style_index: int


def prepared_headers(workbook, headers: list[HeaderOverFormulas]) -> list[PreparedHeader]:
    kept = [header for header in headers if header.cell.parent in workbook.worksheets and header.cell.alignment.horizontal == header.dressed]
    return [PreparedHeader(header, style_index_when_aligned(header.cell, header.over_numbers)) for header in kept]


def style_index_when_aligned(cell, horizontal: str) -> int:
    trial = StyleableObject(cell.parent, cell._style)
    trial.alignment = changed_alignment(cell.alignment, {"alignment": horizontal})
    return trial.style_id


def align_over_numbers(package: Package, prepared: list[PreparedHeader], value_of: ValueOf) -> None:
    settled = [entry for entry in prepared if is_number(value_of(cell_under(entry.header.cell)))]
    by_sheet = {entry.header.cell.parent.title: {} for entry in settled}
    for entry in settled:
        by_sheet[entry.header.cell.parent.title][entry.header.cell.coordinate] = str(entry.style_index)
    for part, title in worksheet_parts(package).items():
        if title not in by_sheet:
            continue
        root = package.xml(part)
        for cell in root.iter(main_tag("c")):
            if cell.get("r") in by_sheet[title]:
                cell.set("s", by_sheet[title][cell.get("r")])
        package.set_xml(part, root)


def cell_under(cell):
    return cell.parent.cell(cell.row + 1, cell.column)
