from pathlib import Path
import unittest

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from test_workbook_reading import CompiledOnce


PLAYERS = ["Alex Sample", "Robin Example", "Sam Specimen"]
GAMES = [["Alex Sample", "Robin Example", 0, 1], ["Robin Example", "Sam Specimen", 0.5, 0.5], ["Alex Sample", "Sam Specimen", None, None]]
LADDER = {
    "kind": "workbook", "language": "en", "title": "Chess ladder",
    "tables": [
        {"name": "Games", "columns": [{"name": "White"}, {"name": "Black"}, {"name": "White score", "type": "quantity"}, {"name": "Black score", "type": "quantity"}], "rows": GAMES},
        {"name": "Players", "columns": [{"name": "Player"}, {"name": "Points", "formula": "SUMIFS(Games.White score, Games.White, Player) + SUMIFS(Games.Black score, Games.Black, Player)"}], "rows": [[name] for name in PLAYERS]},
    ],
    "views": [
        {"title": "Ladder", "table": "Players", "rows": ["Player"], "measures": ["Points"], "ranked": "highest(Points)"},
        {"title": "Games", "table": "Games", "rows": ["White", "Black"], "measures": ["White score", "Black score"]},
    ],
}


class RankedViewTest(CompiledOnce):
    declaration = LADDER

    def ladder(self, workbook):
        sheet = workbook["Ladder"]
        first = self.row_of(sheet, "Player") + 1
        return [(sheet.cell(row, 1).value, sheet.cell(row, 2).value) for row in range(first, first + len(PLAYERS))]

    def test_the_first_row_is_the_highest_and_equals_keep_the_order_of_the_table(self):
        self.assertEqual(self.ladder(self.values), [("Robin Example", 1.5), ("Sam Specimen", 0.5), ("Alex Sample", 0)])

    def test_a_result_typed_later_moves_the_rows(self):
        edited = load_workbook(self.directory / "book.xlsx")
        sheet = edited["Ladder"]
        last_game = self.row_of(sheet, "White") + len(GAMES)
        sheet.cell(last_game, 3).value, sheet.cell(last_game, 4).value = 2, 0
        edited.save(self.directory / "later.xlsx")
        write_json(self.directory / "note.json", [{"op": "set_cell", "sheet": "Players", "cell": "K1", "value": "played"}])
        self.assertNotEqual(run_office(["apply", "later.xlsx", "note.json"], self.directory)["status"], "error")
        self.assertEqual(self.ladder(load_workbook(Path(self.directory, "later.xlsx"), data_only=True)), [("Alex Sample", 2), ("Robin Example", 1.5), ("Sam Specimen", 0.5)])

    def test_rows_that_gather_several_records_cannot_be_ranked(self):
        issue, = self.create({**LADDER, "views": [{"title": "White", "table": "Games", "rows": ["White"], "measures": ["White score"], "ranked": "highest(White score)"}]}, "gathered")["issues"]
        self.assertEqual((issue["code"], issue["location"]), ("DECLARATION_INVALID", "declaration.views[0].ranked"))


if __name__ == "__main__":
    unittest.main()
