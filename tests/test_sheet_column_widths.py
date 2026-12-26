import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from sheet_fixture import run_office_python


def column_width(rows, letter="A"):
    with tempfile.TemporaryDirectory() as directory:
        run_office_python(f"""
            from sheet.tabular_workbook import create_workbook
            create_workbook({{"sheets": [{{"title": "Sheet", "rows": {json.dumps(rows, ensure_ascii=False)}}}]}}).save("book.xlsx")
        """, directory)
        return load_workbook(Path(directory) / "book.xlsx")["Sheet"].column_dimensions[letter].width


class ColumnWidthTest(unittest.TestCase):
    def test_a_column_is_as_wide_as_its_text_is_drawn(self):
        korean, capitals, narrow = (column_width([["a"], [text * 14]]) for text in ("가", "W", "i"))
        self.assertGreater(min(korean, capitals), 2 * narrow)

    def test_a_multi_line_cell_is_measured_by_its_longest_line(self):
        self.assertEqual(column_width([["메모"], ["가나다라마바사아자차\nabc"]]), column_width([["메모"], ["가나다라마바사아자차"]]))

    def test_width_stays_within_its_limits(self):
        self.assertEqual(column_width([["제목"], ["가" * 60]]), 48)
        self.assertEqual(column_width([["a"], ["b"]]), 10)


if __name__ == "__main__":
    unittest.main()
