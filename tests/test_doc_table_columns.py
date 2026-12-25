from pathlib import Path
import tempfile
import unittest

from docx import Document

from doc_fixture import run_office, write_json
from doc.model.table_columns import column_shares, is_figure, with_figures_aligned


class FigureColumnTest(unittest.TestCase):
    def test_a_figure_is_a_number_with_at_most_a_short_unit_and_an_aside(self):
        for cell in ("29", "13.8% (4건)", "**28.23시간**", "₩1,200", "$3.40", "-24.1%", "10시간 아래", "3 days"):
            with self.subTest(cell=cell):
                self.assertTrue(is_figure(cell))
        for cell in ("6/1–6/7", "2026-06-01", "10:30", "INV-3381", "3 were hired after the second interview round", "미달 (+0.35시간)", ""):
            with self.subTest(cell=cell):
                self.assertFalse(is_figure(cell))

    def test_only_unmarked_columns_of_figures_after_the_first_are_right_aligned(self):
        rows = [["분기", "매출", "담당", "비고", "이익"], ["1", "412", "이샘플", "2", "—"], ["2", "468", "박예시", "증가", "21"]]
        self.assertEqual(with_figures_aligned(rows, ("", "", "", "", "")), ("", "right", "", "", "right"))
        self.assertEqual(with_figures_aligned(rows, ("", "left", "", "", "center")), ("", "left", "", "", "center"))


class ColumnShareTest(unittest.TestCase):
    def test_a_short_column_leaves_its_room_to_the_long_one(self):
        rows = [["#", "Finding", "Share"], ["1", "Refunds wait for one approval a day and that wait is the longest step of the whole process", "22.2% (4 tickets)"]]
        number, finding, share = column_shares(rows, 80)
        self.assertLess(number, 0.1)
        self.assertGreater(finding, 0.5)
        self.assertGreaterEqual(share * 80, len("22.2%"))

    def test_the_shares_always_fill_the_table(self):
        for rows, available in (([["a", "b"]], 80), ([["word " * 40, "word " * 40]], 80), ([["unbreakable" * 9, "x"]], 40), ([["", ""]], 10)):
            with self.subTest(rows=rows):
                self.assertAlmostEqual(sum(column_shares(rows, available)), 1)


class WrittenTableTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def table_of(self, source: str):
        self.assertEqual(run_office(["create", "table.docx", source], self.directory)["status"], "ok")
        return Document(self.directory / "table.docx").tables[0]

    def assert_sized_by_content(self, table) -> None:
        widths = [column.width for column in table.columns]
        self.assertLess(widths[0] * 3, widths[1])
        self.assertEqual([cell.width for cell in table.rows[1].cells], widths)
        self.assertEqual([cell.paragraphs[0].alignment for cell in table.rows[1].cells], [None, None, 2])

    def test_markdown_and_json_tables_follow_the_same_rule(self):
        rows = [["#", "Finding", "Count"], ["1", "Refunds wait for one approval a day", "29"], ["2", "Payment questions follow every release", "20"]]
        (self.directory / "table.md").write_text("\n".join(["| " + " | ".join(row) + " |" for row in (rows[0], ["---"] * 3, *rows[1:])]) + "\n", encoding="utf-8")
        write_json(self.directory / "table.json", {"blocks": [{"type": "table", "rows": rows}]})
        for source in ("table.md", "table.json"):
            with self.subTest(source=source):
                self.assert_sized_by_content(self.table_of(source))


if __name__ == "__main__":
    unittest.main()
