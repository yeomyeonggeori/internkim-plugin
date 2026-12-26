from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from doc.preview.document import DocxModelBuilder  # noqa: E402
from fonts.font_files import BUNDLED_FAMILY_NAMES  # noqa: E402
from fonts.measure import font_face, line_height_points, text_width_points  # noqa: E402
from fonts.preview import FontRequest, css_font_family  # noqa: E402
from fonts.registry import WIDTH_MATCHES, drawn_family_names, renderer_fonts, resolved_face, shipped_family  # noqa: E402
from fonts.type_setting import KERNED, UNKERNED  # noqa: E402
from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, drawn_pixels  # noqa: E402

# Advance widths in em: Arial 5.01, Times New Roman 5.01 and Courier New 5.00 as macOS ships them; Calibri and Cambria as GenOffice's probes of Word give them
PUBLISHED_WIDTHS = {
    ("Calibri", False): {" ": 0.226, "S": 0.459, "N": 0.646, "a": 0.479, "m": 0.799},
    ("Calibri", True): {"A": 0.606, "B": 0.561, "C": 0.529, "D": 0.630},
    ("Cambria", False): {" ": 0.220, "\N{MULTIPLICATION SIGN}": 0.554, "\N{LEFT DOUBLE QUOTATION MARK}": 0.375},
    ("Arial", False): {" ": 0.278, "0": 0.556, "W": 0.944, "i": 0.222, "m": 0.833},
    ("Arial", True): {" ": 0.278, "0": 0.556, "A": 0.722, "i": 0.278, "m": 0.889},
    ("Times New Roman", False): {" ": 0.250, "0": 0.500, "W": 0.944, "i": 0.278, "m": 0.778},
    ("Times New Roman", True): {" ": 0.250, "0": 0.500, "W": 1.000, "i": 0.278, "m": 0.833},
    ("Courier New", False): {" ": 0.600, "0": 0.600, "W": 0.600, "i": 0.600},
}
SINGLE_LINE_HEIGHTS = {"Calibri": 1.2207, "Cambria": 1.172, "Arial": 1.1499, "Times New Roman": 1.1499, "Courier New": 1.1328}


def width(name: str, text: str, bold: bool = False) -> float:
    return text_width_points(font_face(name, bold), text, 1)


class WidthMatchedFontsTest(unittest.TestCase):
    def test_letters_are_as_wide_as_in_the_font_the_file_names(self):
        for (name, bold), published in PUBLISHED_WIDTHS.items():
            for character, expected in published.items():
                with self.subTest(font=name, bold=bold, character=character):
                    self.assertAlmostEqual(width(name, character, bold), expected, delta=0.001)

    def test_a_line_is_as_tall_as_in_the_font_the_file_names(self):
        for name, expected in SINGLE_LINE_HEIGHTS.items():
            with self.subTest(font=name):
                self.assertAlmostEqual(line_height_points(font_face(name, False), 1), expected, places=3)

    def test_korean_is_drawn_and_measured_in_the_family_the_role_gives(self):
        for name in ("Calibri", "Times New Roman", "Courier New"):
            family = resolved_face(name).family.name
            with self.subTest(font=name):
                self.assertAlmostEqual(width(name, "정비 일정"), width(family, "정비") + width(name, " ") + width(family, "일정"))
                self.assertEqual(line_height_points(font_face(name, False), 1, "정"), line_height_points(font_face(family, False), 1))
                self.assertEqual(css_font_family(name), f'"{name}", "{family}"')

    def test_a_number_that_fits_its_column_in_excel_is_not_called_too_wide(self):
        seven_digits_wide = 7 * MAXIMUM_DIGIT_PIXELS
        self.assertLessEqual(drawn_pixels(FontRequest("Calibri", "맑은 고딕", 11), "482,500"), seven_digits_wide)

    def test_no_stand_in_is_offered_or_written(self):
        offered = {family for family in drawn_family_names().values()} | {entry["family"] for entry in renderer_fonts()} | set(BUNDLED_FAMILY_NAMES.split(", "))
        for match in WIDTH_MATCHES:
            with self.subTest(family=match.family.name):
                self.assertNotIn(match.family.name, offered)
                self.assertEqual([name for name in match.names if shipped_family(name)], [])


class KerningTest(unittest.TestCase):
    def test_a_word_run_is_kerned_only_from_the_size_it_names(self):
        document = Document()
        for kerned_from in (None, 20, 40):
            run = document.add_paragraph().add_run("Total")
            run.font.size = 152400
            if kerned_from:
                kern = OxmlElement("w:kern")
                kern.set(qn("w:val"), str(kerned_from))
                run._element.get_or_add_rPr().append(kern)
        path = Path(self.enterContext(TemporaryDirectory())) / "kern.docx"
        document.save(path)
        settings = [item.style.font.setting for section in DocxModelBuilder(path).sections() for block in section.blocks for item in block.items]
        self.assertEqual(settings, [UNKERNED, KERNED, UNKERNED])


if __name__ == "__main__":
    unittest.main()
