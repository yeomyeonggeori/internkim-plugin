from __future__ import annotations

from dataclasses import dataclass

from core.excel_limits import fitting_sheet_name
from sheet.declared.places import FIRST_ROW


MOST_INPUTS_ON_THE_FIRST_SHEET = 6
FIRST_SENTENCE_ROW = 2
INPUT_SHEETS = {"ko": "입력값", "en": "Inputs"}
LEGENDS = {
    "ko": {
        "views": "다른 시트에 있는 표: {titles}.",
        "beside": "색이 든 칸은 입력값입니다. 바꾸면 이 값을 읽는 계산이 모두 따라 바뀝니다.", "more": " 입력값이 있는 다른 시트: {sheets}.",
        "elsewhere": "색이 든 칸은 입력값이며 다음 시트에 있습니다: {sheets}. 바꾸면 이 값을 읽는 계산이 모두 따라 바뀝니다.",
    },
    "en": {
        "views": "On sheets of their own: {titles}.",
        "beside": "Tinted cells are inputs. Change one and every figure that reads it follows.", "more": " More inputs are on: {sheets}.",
        "elsewhere": "Tinted cells are inputs, on: {sheets}. Change one and every figure that reads it follows.",
    },
}


@dataclass(frozen=True)
class Opening:
    sheet: str
    title: str
    sentence_count: int
    input_count: int
    has_inputs: bool

    @property
    def first_input_row(self) -> int:
        return FIRST_SENTENCE_ROW + self.sentence_count + 1

    @property
    def legend_row(self) -> int:
        return self.first_input_row + self.input_count

    @property
    def first_part_row(self) -> int:
        if self.has_inputs:
            return self.legend_row + 2
        return FIRST_SENTENCE_ROW + self.sentence_count + int(self.sentence_count > 0)


def opening_of(entries: list, title: str | None, input_count: int, follows_a_document: bool, opens_with_a_grid: bool, taken: set[str]) -> Opening:
    if not entries:
        return Opening("", title or "", 0, input_count, has_inputs=False)
    first = entries[0]
    has_inputs = not follows_a_document and not opens_with_a_grid and 0 < input_count <= MOST_INPUTS_ON_THE_FIRST_SHEET
    heading = first.title if follows_a_document else title or first.title
    return Opening(free_name(first.title, taken), heading, len(first.declared.get("says") or []), input_count, has_inputs)


def inputs_place(opening: Opening, language: str) -> tuple[str, int]:
    return (opening.sheet, opening.first_input_row) if opening.has_inputs else (INPUT_SHEETS[language], FIRST_ROW)


def legend(language: str, sheets: list[str], is_beside_inputs: bool) -> str:
    words, listed = LEGENDS[language], ", ".join(sheets)
    if not is_beside_inputs:
        return words["elsewhere"].format(sheets=listed) if sheets else ""
    return words["beside"] + (words["more"].format(sheets=listed) if sheets else "")


def views_elsewhere(language: str, titles: list[str]) -> list[str]:
    return [LEGENDS[language]["views"].format(titles=", ".join(titles))] if titles else []


def free_name(wanted: str, used: set[str]) -> str:
    candidates = (fitting_sheet_name(f"{number} {wanted}" if number > 1 else wanted) for number in range(1, len(used) + 2))
    return next(name for name in candidates if name.casefold() not in used)
