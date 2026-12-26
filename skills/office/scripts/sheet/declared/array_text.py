from __future__ import annotations

from openpyxl.worksheet.formula import ArrayFormula


class ArrayText(str):
    pass


def written_content(content: object, coordinate: str) -> object:
    return ArrayFormula(coordinate, str(content)) if isinstance(content, ArrayText) else content
