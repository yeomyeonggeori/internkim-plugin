from pathlib import Path
import tempfile
import unittest

from docx import Document
from docx.oxml.ns import qn
from pypdf import PdfReader

from doc_fixture import run_office, write_json
from balance.rhythm import Rhythm
from doc.blocks.composition import aligned
from doc.blocks.design import POINTS_PER_MILLIMETRE, WIDTHS, WRITING_ROW, WRITING_WIDTH_MINIMUM, Design
from doc.blocks.grids import is_kept_whole, table_grid, widest
from doc.blocks.markdown import Table
from doc.model.table_columns import BLANK_IN_A_PHRASE, cell_figure, with_figures_aligned
from look.plain import plain_look


DESIGN = Design(plain_look(), is_east_asian=False, hangs_from_headings=False)
TEXT_WIDTH = DESIGN.page.text_width * POINTS_PER_MILLIMETRE


class FigureColumnTest(unittest.TestCase):
    def test_a_figure_is_a_number_with_at_most_a_short_unit_and_an_aside(self):
        for cell in ("29", "13.8% (4건)", "**28.23시간**", "₩1,200", "$3.40", "-24.1%", "10시간 아래", "3 days"):
            with self.subTest(cell=cell):
                self.assertIsNotNone(cell_figure(cell))
        for cell in ("6/1–6/7", "2026-06-01", "10:30", "INV-3381", "3 were hired after the second interview round", "미달 (+0.35시간)", ""):
            with self.subTest(cell=cell):
                self.assertIsNone(cell_figure(cell))

    def test_only_unmarked_columns_of_figures_after_the_first_are_right_aligned(self):
        rows = [["분기", "매출", "담당", "비고", "이익"], ["1", "412", "이샘플", "2", "—"], ["2", "468", "박예시", "증가", "21"]]
        self.assertEqual(with_figures_aligned(rows, ("", "", "", "", "")), ("", "right", "", "", "right"))
        self.assertEqual(with_figures_aligned(rows, ("", "left", "", "", "center")), ("", "left", "", "", "center"))


    def test_numbers_of_one_unit_are_right_aligned_beside_a_few_words(self):
        rows = [["Item", "Now", "Later", "Mixed", "Mostly words"], ["Repairs", "$3,180", "in the rent", "4 kg", "$20"], ["Fuel", "fuel $2,960", "$1,050", "5 cm", "none"], ["Rent", "—", "$2,976", "open", "none"], ["Total", "**$7,780**", "$4,026", "", "none"]]
        table = aligned(Table(rows, ("",) * 5))
        self.assertEqual(table.alignments, ("", "right", "right", "", ""))
        self.assertEqual([alignments[1:3] for alignments in table.row_alignments()], [("right", "right"), ("right", ""), ("right", "right"), ("right", "right"), ("right", "right")])
        self.assertEqual(aligned(Table(rows, ("", "right", "right", "", ""))).row_alignments()[1], ("", "right", "right", "", ""))


class ColumnWidthTest(unittest.TestCase):
    def widths(self, *rows):
        return table_grid(DESIGN, aligned(Table([list(row) for row in rows]))).widths

    def test_a_small_table_is_no_wider_than_its_words_need(self):
        self.assertLess(sum(self.widths(("Day", "Opens"), ("Monday", "10"))), TEXT_WIDTH / 2)

    def test_a_column_that_fits_keeps_its_line_when_another_has_to_wrap(self):
        cells = ("22.2% (4 tickets)", "Refunds wait for one approval a day and that wait is the longest step of the whole process " * 2)
        widths = self.widths(("#", "Share", "Finding"), ("1", *cells))
        self.assertAlmostEqual(sum(widths), TEXT_WIDTH, places=3)
        self.assertGreaterEqual(widths[1] - WIDTHS.column * POINTS_PER_MILLIMETRE, widest(DESIGN, "cell", cells[0]) - 0.01)
        self.assertGreater(widths[2], TEXT_WIDTH / 2)

    def test_a_column_to_write_in_takes_the_width_the_others_leave(self):
        label, *written = self.widths(("Item", "Your notes"), ("Medicines", "___"))
        self.assertAlmostEqual(label + sum(written), TEXT_WIDTH, places=3)
        self.assertGreater(written[0], TEXT_WIDTH * 0.7)
        day, morning, evening = self.widths(("Day", "Morning", "Evening"), ("Monday", "___", "___"), ("Tuesday", "", "___"))
        self.assertAlmostEqual(morning, evening, places=3)
        self.assertGreater(morning, day)

    def test_a_label_beside_each_mark_stays_and_leaves_as_much_room_to_write(self):
        labels = "First: ___\nSecond: ___"
        table = aligned(Table([["Day", "Morning", "Evening"], ["Monday", labels, labels], ["Tuesday", labels, "___"]]))
        self.assertEqual((table.write_in_columns, table.rows[2]), ((1, 2), ["Tuesday", "First:\nSecond:", ""]))
        gap = WIDTHS.column * POINTS_PER_MILLIMETRE
        for width in table_grid(DESIGN, table).widths[1:]:
            self.assertGreaterEqual(width - gap - widest(DESIGN, "cell", "Second:"), WRITING_WIDTH_MINIMUM * POINTS_PER_MILLIMETRE)

    def test_a_mark_inside_a_phrase_is_drawn_long_enough_to_write_on(self):
        table = aligned(Table([["Dose", "Time", "Given by"], ["1", "___ h ___ min", "nurse"], ["2", "___ h ___ min", "___"]]))
        self.assertEqual((table.write_in_columns, table.rows[1][1], table.rows[2][2]), ((1,), f"{BLANK_IN_A_PHRASE} h {BLANK_IN_A_PHRASE} min", ""))
        dose, time, given = table_grid(DESIGN, table).widths
        self.assertGreater(widest(DESIGN, "cell", BLANK_IN_A_PHRASE), 10 * POINTS_PER_MILLIMETRE)
        self.assertLess(dose + time + given, TEXT_WIDTH)

    def test_words_keep_their_line_while_the_room_to_write_can_shrink(self):
        day = "The third day (date: ___)"
        widths = self.widths(("Day", "Morning", "Noon", "Evening", "Night"), (day, *["First: ___"] * 4))
        self.assertGreaterEqual(widths[0], widest(DESIGN, "cell", day) - 0.01)
        self.assertAlmostEqual(sum(widths), TEXT_WIDTH, places=3)

    def test_a_blank_beside_filled_cells_is_a_missing_value_and_no_place_to_write(self):
        table = aligned(Table([["Task", "Owner"], ["Count", "Jordan Example"], ["Report", "___"]]))
        self.assertEqual((table.write_in_columns, table.rows[2]), ((), ["Report", "___"]))

    def test_a_column_of_marks_is_empty_whatever_ends_them_and_a_lone_mark_among_facts_is_an_empty_cell(self):
        signed = aligned(Table([["Day", "Turn", "Signed"], ["Mon", "a", "___."], ["Tue", "b", "___"]]))
        compared = aligned(Table([["", "Now", "Offer"], ["Price", "31", "27"], ["Least order", "___", "40"]]))
        self.assertEqual([row[2] for row in signed.rows[1:]], ["", ""])
        self.assertEqual((compared.rows[2], compared.write_in_columns), (["Least order", "", "40"], ()))

    def test_a_table_is_kept_whole_only_while_moving_it_leaves_the_page_before_it_filled(self):
        sheet = {count: aligned(Table([["Day", "Read"], *([str(day), "___"] for day in range(count))])) for count in (10, 16, 21)}
        long_cells = aligned(Table([["Step", "What"], *([str(step), "word " * 160] for step in range(9))]))
        self.assertEqual([is_kept_whole(DESIGN, table) for table in (*sheet.values(), long_cells)], [True, False, False, False])
        self.assertTrue(is_kept_whole(DESIGN.at(Rhythm(1.0)), sheet[21]))

    def test_no_table_is_wider_than_the_page_text(self):
        for rows in ((("a", "b"),), (("word " * 40, "b", "c", "d"), ("word " * 40, "___", "___", "___")), (("word " * 40, "word " * 40),), (("unbreakable" * 19, "x"),), (("", ""),)):
            with self.subTest(rows=rows):
                self.assertLessEqual(sum(self.widths(*rows)), TEXT_WIDTH + 0.01)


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
        self.assertLess(widths[0] * 2, widths[1])
        self.assertEqual([cell.width for cell in table.rows[1].cells], widths)
        self.assertEqual([cell.paragraphs[0].alignment for cell in table.rows[1].cells], [None, None, 2])

    def test_the_rows_to_write_in_are_tall_and_hold_no_mark(self):
        (self.directory / "table.md").write_text("| Item | Your notes |\n|---|---|\n| Medicines | ___ |\n| Questions | ___ |\n", encoding="utf-8")
        header, *rows = self.table_of("table.md").rows
        self.assertIsNone(header.height)
        self.assertEqual({(round(row.height.mm), row.cells[1].text) for row in rows}, {(WRITING_ROW, "")})
        self.assertEqual({margin.get(qn("w:w")) for row in rows for cell in row.cells for side in ("top", "bottom") for margin in cell._tc.tcPr.findall(f"{qn('w:tcMar')}/{qn(f'w:{side}')}")}, {"0"})
        run_office(["create", "table.html", "table.md"], self.directory)
        self.assertIn('<table class="write-in"', (self.directory / "table.html").read_text(encoding="utf-8"))

    def test_a_row_to_write_in_grows_with_the_lines_of_its_cells(self):
        def line_positions(source: str) -> list[float]:
            (self.directory / "table.md").write_text(source, encoding="utf-8")
            run_office(["create", "table.pdf", "table.md"], self.directory)
            found: list[float] = []
            PdfReader(self.directory / "table.pdf").pages[0].extract_text(visitor_text=lambda text, _, matrix, *rest: found.append(matrix[5]) if text.strip() in ("Monday", "Tuesday") else None)
            return found

        table = "| Day | Morning |\n|---|---|\n| Monday | {0} |\n| Tuesday | {0} |\n"
        one, three = (abs(first - second) for first, second in (line_positions(table.format(cell)) for cell in ("___", "<br>".join(["a: ___"] * 3))))
        self.assertGreater(three, one * 1.5)

    def test_a_column_of_numbers_and_words_comes_back_from_word_unmarked(self):
        (self.directory / "words.md").write_text("| Item | Now | Later |\n|---|---|---|\n| Fuel | $310 | $120 |\n| Rent | $900 | $870 |\n| Repairs | $480 | in the rent |\n", encoding="utf-8")
        run_office(["create", "words.docx", "words.md"], self.directory)
        run_office(["convert", "words.docx", "back.md"], self.directory)
        divider = next(line for line in (self.directory / "back.md").read_text(encoding="utf-8").splitlines() if set(line) <= set("|-: "))
        self.assertEqual([cell.strip().endswith(":") for cell in divider.strip("|").split("|")], [False, True, False])

    def test_markdown_and_json_tables_follow_the_same_rule(self):
        rows = [["#", "Finding", "Count"], ["1", "Refunds wait for one approval a day", "29"], ["2", "Payment questions follow every release", "20"]]
        (self.directory / "table.md").write_text("\n".join(["| " + " | ".join(row) + " |" for row in (rows[0], ["---"] * 3, *rows[1:])]) + "\n", encoding="utf-8")
        write_json(self.directory / "table.json", {"blocks": [{"type": "table", "rows": rows}]})
        for source in ("table.md", "table.json"):
            with self.subTest(source=source):
                self.assert_sized_by_content(self.table_of(source))


if __name__ == "__main__":
    unittest.main()
