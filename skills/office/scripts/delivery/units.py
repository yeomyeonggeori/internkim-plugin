from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from delivery.claim_kinds import Claim, collapsed_space
from schemas.claims import PLACE_SEPARATOR, cell_place, described_table, sentences


@dataclass(frozen=True)
class Units:
    claims: tuple[Claim, ...] = ()
    tables: dict[str, dict] = field(default_factory=dict)

    @staticmethod
    def of(claims: Iterable[dict], tables: Iterable[dict]) -> "Units":
        return Units(tuple(map(Claim.from_json, claims)), {str(table["path"]): table for table in tables})

    @staticmethod
    def joined(parts: Iterable["Units"]) -> "Units":
        parts = list(parts)
        return Units(tuple(claim for part in parts for claim in part.claims), {path: table for part in parts for path, table in part.tables.items()})

    def to_json(self) -> dict:
        return {"claims": [claim.to_json() for claim in self.claims], "claimTables": list(self.tables.values())}

    def without(self, texts: Iterable[str]) -> "Units":
        known = {collapsed_space(text) for text in texts}
        return Units(tuple(claim for claim in self.claims if collapsed_space(claim.text) not in known), self.tables)

    def with_texts(self, texts: Iterable[str]) -> "Units":
        known = {collapsed_space(text) for text in texts}
        return Units(tuple(claim for claim in self.claims if collapsed_space(claim.text) in known), self.tables)

    def cells_of(self, table: str) -> list[Claim]:
        return [claim for claim in self.claims if claim.table == table]

    @property
    def prose(self) -> str:
        return "\n".join(f"{claim.at}: {claim.text}" for claim in self.cells_of(""))

    @property
    def texts(self) -> list[str]:
        return [claim.text for claim in self.claims]


def text_units(text: str, path: str, at: str) -> Units:
    pieces = [piece for line in text.splitlines() for piece in sentences(line)]
    return Units(tuple(Claim(f"{path}#{index}" if len(pieces) > 1 else path, piece, at) for index, piece in enumerate(pieces)))


def grid_units(grid: list[list], path: str, title: str) -> Units:
    if not grid:
        return Units()
    columns, *rows = grid
    heads = [text_units(shown(name), f"{path}.columns[{index}]", title) for index, name in enumerate(columns)]
    cells = [
        text_units(shown(cell), f"{path}.rows[{row_index}][{index}]", PLACE_SEPARATOR.join((title, *cell_place(row, index, {"name": shown(columns[index]) if index < len(columns) else ""}))))
        for row_index, row in enumerate(rows) for index, cell in enumerate(row)
    ]
    return Units.joined([*heads, *cells, Units(tables={path: described_table(path, title, columns, rows)})])


def series_units(chart: dict, path: str, title: str) -> Units:
    own_title = chart.get("title") or ""
    values = [(category, series.get("name"), value) for series in chart.get("series") or [] for category, value in zip(chart.get("categories") or [], series.get("values") or [])]
    named = [(PLACE_SEPARATOR.join(shown(name) for name in (own_title or title, category, series) if shown(name)), value) for category, series, value in values if value is not None]
    return Units.joined([text_units(own_title, path, title), *(text_units(shown(value), f"{path}/{index}", at) for index, (at, value) in enumerate(named))])


def shown(cell: object) -> str:
    return "" if cell is None else str(cell)
