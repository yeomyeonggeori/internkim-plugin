from __future__ import annotations

from dataclasses import dataclass, field


HEADER_ROW = 2
FIRST_ROW = HEADER_ROW + 1


@dataclass(frozen=True)
class ListPlace:
    sheet: str
    letters: dict[str, str]
    first_row: int = FIRST_ROW
    has_subtotals: bool = False

    def address(self, name: str, position: int) -> tuple[str, int]:
        return self.letters[name], self.first_row + position


@dataclass(frozen=True)
class GroupedPlace:
    sheet: str
    letters: dict[str, str]
    rows: tuple[int, ...]
    heading_rows: tuple[int, ...]
    heading_letter: str = "A"
    has_subtotals: bool = True

    def address(self, name: str, position: int) -> tuple[str, int]:
        if name not in self.letters:
            return self.heading_letter, self.heading_rows[position]
        return self.letters[name], self.rows[position]


@dataclass(frozen=True)
class FiguresPlace:
    sheet: str
    letter: str
    rows: dict[str, int] = field(default_factory=dict)
    has_subtotals: bool = False

    def address(self, name: str, position: int) -> tuple[str, int]:
        return self.letter, self.rows[name]


@dataclass(frozen=True)
class HeadsPlace:
    sheet: str
    letters: tuple[str, ...]
    rows: dict[str, int]
    has_subtotals: bool = False

    def address(self, name: str, position: int) -> tuple[str, int]:
        return self.letters[position], self.rows[name]


Place = ListPlace | GroupedPlace | FiguresPlace | HeadsPlace
