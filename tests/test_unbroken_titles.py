import tempfile
import unittest
from pathlib import Path

from docx import Document

from doc_fixture import run_office, write_json
from core.text_script import NO_BREAK_SPACE, with_plain_spaces
from doc.blocks.composition import Title, composed
from doc.blocks.markdown import parse_markdown
from doc.blocks.unbroken import unbroken
from fonts.measure import split_breakable


class UnbrokenTitleTest(unittest.TestCase):
    def test_a_date_and_a_number_with_its_unit_are_held_together_by_their_shape(self):
        cases = (
            "Roof check — 4~May~2026", "Roof check — Monday, May~4,~2026", "Roof 4~May~2026", "Work~4~May to 9~June~2026", "Q2~2026 results",
            "2026년~5월~4일 지붕 점검", "5월 지붕 점검 보고", "수리비 약 3,400만~원 정산", "Repair~18~metres", "Phase~2, roof", "Budget of $4,500~approved", "방문 230명 참가",
            "Visit by Dr.~Sample",
        )
        for title in cases:
            with self.subTest(title):
                self.assertEqual(unbroken(title.replace("~", " ")).replace(NO_BREAK_SPACE, "~"), title)

    def test_a_phrase_too_long_for_a_line_may_still_break(self):
        title = "Recommendations 10 internationalisation"
        self.assertEqual(unbroken(title), title)

    def test_a_name_with_its_title_is_known_from_the_field_that_states_it(self):
        title = next(block for block in composed(parse_markdown("# 이샘플 과장 인사 안내\n\n**대상:** 이샘플 과장\n\n## 내용\n")) if isinstance(block, Title))
        self.assertEqual(unbroken(title.text, title.stated_values), f"이샘플{NO_BREAK_SPACE}과장 인사 안내")

    def test_a_line_is_measured_without_a_break_at_a_kept_space(self):
        self.assertEqual(split_breakable(f"on 4{NO_BREAK_SPACE}May"), ["on", " ", f"4{NO_BREAK_SPACE}May"])

    def test_an_edit_still_finds_the_date_in_the_title(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (directory / "roof.md").write_text("# Roof check 4 May 2026\n\nChecked on 4 May 2026.\n", encoding="utf-8")
        run_office(["create", "roof.docx", "roof.md"], directory)
        self.assertIn(NO_BREAK_SPACE, Document(directory / "roof.docx").paragraphs[0].text)
        write_json(directory / "edit.json", [{"op": "replace_text", "find": "4 May 2026", "replace": "5 May 2026"}])
        run_office(["apply", "roof.docx", "edit.json", "--output", "moved.docx"], directory)
        self.assertEqual([with_plain_spaces(paragraph.text) for paragraph in Document(directory / "moved.docx").paragraphs][:2], ["Roof check 5 May 2026", "Checked on 5 May 2026."])


if __name__ == "__main__":
    unittest.main()
