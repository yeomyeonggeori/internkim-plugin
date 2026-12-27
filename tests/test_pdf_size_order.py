from pathlib import Path
import sys
import unittest

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from pdf.place import Place  # noqa: E402
from pdf.set_texts import SetText, joined_lines  # noqa: E402
from pdf.size_order import overtaken_texts  # noqa: E402

DARK, GREY, WHITE = 0.1, 0.45, 1.0


def text(shown: str, size: float, top: float, lightness: float = DARK, left: float = 0.1, width: float = 0.2) -> SetText:
    return SetText(shown, Place(left, top, left + width, top + 0.02), size, lightness, 0.02)


class SizeOrderTest(unittest.TestCase):
    def told(self, before: list[SetText], after: list[SetText]) -> list[tuple[str, str]]:
        return [(found.text, found.by) for found in overtaken_texts(before, after, WHITE)]

    def test_a_title_that_falls_below_its_text_is_found(self):
        before = [text("Heat sheet", 30, 0.05), text("Event 3", 21, 0.2)]
        self.assertEqual(self.told(before, [text("Heat sheet", 12, 0.05), text("Event 3", 21, 0.2)]), [("Heat sheet", "Event 3")])

    def test_a_page_set_smaller_as_a_whole_keeps_its_order(self):
        before = [text("Heat sheet", 30, 0.05), text("Event 3", 21, 0.2)]
        self.assertEqual(self.told(before, [text("Heat sheet", 20, 0.05), text("Event 3", 14, 0.2)]), [])

    def test_a_faint_note_set_larger_than_the_name_above_it_is_found(self):
        before = [text("Sample Copper", 9, 0.3), text("canker", 9, 0.32, GREY)]
        after = [text("Sample Copper", 9, 0.3), text("canker", 11, 0.32, GREY)]
        self.assertEqual(self.told(before, after), [("Sample Copper", "canker")])

    def test_a_note_that_was_already_larger_is_the_authors_choice(self):
        before = [text("Sample Copper", 9, 0.3), text("canker", 11, 0.32, GREY)]
        self.assertEqual(self.told(before, before), [])

    def test_a_text_that_stood_in_two_sizes_is_left_out(self):
        before = [text("Total", 30, 0.05), text("Total", 10, 0.5), text("Event 3", 21, 0.2)]
        self.assertEqual(self.told(before, [text("Total", 10, 0.5), text("Event 3", 21, 0.2)]), [])

    def test_letters_drawn_apart_on_one_line_are_one_text(self):
        parts = [text("Sample Copper 5", 9, 0.3), text("0", 9, 0.3, left=0.301, width=0.005), text("next cell", 9, 0.3, left=0.5)]
        self.assertEqual([line.text for line in joined_lines(parts)], ["Sample Copper 50", "next cell"])


if __name__ == "__main__":
    unittest.main()
