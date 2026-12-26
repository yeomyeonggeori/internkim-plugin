from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from sheet.workbook.package import Package, main_tag, worksheet_parts


HEIGHT = "ht"
FIXED_HEIGHT = "customHeight"
TRUE_TEXTS = ("1", "true")


@dataclass(frozen=True)
class RowHeight:
    points: float
    is_automatic: bool


def numbered_rows(root) -> Iterator[tuple[int, object]]:
    number = 0
    for row in root.iterfind(f"{main_tag('sheetData')}/{main_tag('row')}"):
        number = int(row.get("r", number + 1))
        yield number, row


def automatic_rows(package: Package) -> dict[str, set[int]]:
    return {title: {number for number, row in numbered_rows(package.xml(part)) if row.get(HEIGHT) and row.get(FIXED_HEIGHT) not in TRUE_TEXTS} for part, title in worksheet_parts(package).items() if holds_heights(package, part)}


def holds_heights(package: Package, part: str) -> bool:
    return f' {HEIGHT}="'.encode() in package.entries[part]


def write_heights(package: Package, heights: dict[str, dict[int, RowHeight]]) -> None:
    for part, title in worksheet_parts(package).items():
        if not heights.get(title):
            continue
        root = package.xml(part)
        for number, row in numbered_rows(root):
            if number in heights[title]:
                write_height(row, heights[title][number])
        package.set_xml(part, root)


def write_height(row, height: RowHeight) -> None:
    row.set(HEIGHT, f"{height.points:g}")
    row.attrib.pop(FIXED_HEIGHT, None)
    if not height.is_automatic:
        row.set(FIXED_HEIGHT, "1")
