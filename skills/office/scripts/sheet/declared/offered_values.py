from __future__ import annotations

from collections.abc import Iterable

from openpyxl.worksheet.datavalidation import DataValidation

from sheet.declared.places import FiguresPlace
from sheet.declared.source_tables import SourceTable


# ECMA-376 Part 1, 18.3.1.33 dataValidation: a list written into the cell's rule holds at most 255 characters
LONGEST_LIST = 255


def offer_members(sheet, table: SourceTable, compiler) -> None:
    listed = [column for column in table.typed_columns if not isinstance(table.place, FiguresPlace) or column.name in table.place.rows]
    for column in () if table.is_attached else listed:
        listing = compiler.listing_of(table, column.name)
        offered = f"={listing.range(column.name)}" if listing is not None else written_list(column.codes)
        offer(sheet, f"{table.cell(column.name, 0)}:{table.cell(column.name, max(table.row_count - 1, 0))}", offered)


def written_list(values: Iterable[str]) -> str:
    written = '"' + ",".join(values) + '"'
    return "" if not values or len(written) > LONGEST_LIST or "," in "".join(values) else written


def offer(sheet, cells: str, offered: str) -> None:
    if offered:
        rule = DataValidation(type="list", formula1=offered, allow_blank=True, showErrorMessage=True, errorStyle="warning")
        rule.add(cells)
        sheet.add_data_validation(rule)
