from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook
import pypdfium2

from doc_fixture import run_office, write_json
from pptx_edit_fixture import build_korean_deck
from render_fixture import can_render


PORTRAIT, LANDSCAPE, SLIDE = (595, 842), (842, 595), (960, 540)
DOCUMENT = "# 점검\n\n표가 가운데 있습니다.\n\n## 앞\n\n앞 문단\n\n| 가 | 나 |\n|---|---|\n| 하나 | 둘 |\n\n## 뒤\n\n뒤 문단\n"


def write_workbook(path, orientations):
    book = Workbook()
    book.remove(book.active)
    for number, orientation in enumerate(orientations, start=1):
        sheet = book.create_sheet(f"시트 {number}")
        sheet.append([f"항목 {column}" for column in range(1, 13 if orientation == "landscape" else 4)])
        sheet.page_setup.paperSize, sheet.page_setup.orientation = sheet.PAPERSIZE_A4, orientation
    book.save(path)


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class PdfPageSizeTest(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.directory = Path(temporary_directory.name)

    def assert_printed(self, source, page_sizes):
        envelope = run_office(["convert", source, "out.pdf"], self.directory)
        self.assertNotEqual(envelope["status"], "error", envelope["issues"])
        with pypdfium2.PdfDocument(self.directory / "out.pdf") as document:
            self.assertEqual([tuple(map(round, page.get_mediabox())) for page in document], [(0, 0, *size) for size in page_sizes])
            for page in document:
                self.assert_text_is_inside(page)

    def assert_text_is_inside(self, page):
        text = page.get_textpage()
        left, bottom, right, top = zip(*(text.get_charbox(index) for index in range(text.count_chars())))
        self.assertGreaterEqual(min(*left, *bottom), 0)
        self.assertLessEqual(max(right), page.get_width())
        self.assertLessEqual(max(top), page.get_height())

    def test_a_document_prints_each_section_at_its_own_size(self):
        (self.directory / "구역.md").write_text(DOCUMENT, encoding="utf-8")
        run_office(["create", "구역.docx", "구역.md"], self.directory)
        for operations in ([{"op": "insert_section_break", "after": 4}, {"op": "insert_section_break", "after": 3}], [{"op": "set_page_setup", "section": 1, "orientation": "landscape"}]):
            write_json(self.directory / "ops.json", operations)
            self.assertEqual(run_office(["apply", "구역.docx", "ops.json"], self.directory)["status"], "ok")
        self.assert_printed("구역.docx", [PORTRAIT, LANDSCAPE, PORTRAIT])

    def test_a_workbook_prints_each_sheet_at_its_own_size_whichever_comes_first(self):
        for orientations, page_sizes in ((("portrait", "landscape"), [PORTRAIT, LANDSCAPE]), (("landscape", "portrait"), [LANDSCAPE, PORTRAIT])):
            with self.subTest(orientations=orientations):
                write_workbook(self.directory / "표.xlsx", orientations)
                self.assert_printed("표.xlsx", page_sizes)

    def test_a_deck_prints_every_slide_at_the_size_of_the_deck(self):
        build_korean_deck(self.directory / "발표.pptx")
        self.assert_printed("발표.pptx", [SLIDE] * 5)


if __name__ == "__main__":
    unittest.main()
