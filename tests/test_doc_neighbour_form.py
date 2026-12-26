from pathlib import Path
import tempfile
import unittest

from docx import Document
from docx.shared import Pt

from doc_fixture import run_office, write_json


TABLE = "| 조항 | 지금 | 새로 |\n|---|---|---|\n" + "| 제2조 | 월 10,000원 | 월 12,000원 |\n" * 7
ARTICLE, ITEM = "제3조(모임) ① 매월 셋째 주에 모인다.", "② 장소는 미리 알린다."


def write_rules(path, room_above_the_last_line=0):
    document = Document()
    for head, rest in (("제1조(이름)", " 이 모임은 견본 책모임이라 한다."), ("제2조(회비)", " ① 회비는 매월 낸다.")):
        article = document.add_paragraph()
        article.paragraph_format.space_before = Pt(9)
        article.add_run(head).bold = True
        article.add_run(rest)
    item = document.add_paragraph("② 낸 회비는 돌려주지 않는다.")
    item.paragraph_format.left_indent = Pt(20)
    item.runs[0].font.size = Pt(10)
    ending = document.add_paragraph("이 회칙은 2026년 3월 2일부터 쓴다.")
    ending.paragraph_format.space_before = Pt(room_above_the_last_line)
    document.save(path)


class NeighbourFormTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def edited(self, operation, **rules):
        write_rules(self.directory / "rules.docx", **rules)
        write_json(self.directory / "operations.json", [operation])
        envelope = run_office(["apply", "rules.docx", "operations.json"], self.directory)
        self.assertEqual(envelope["status"], "ok", envelope)
        return {paragraph.text: paragraph for paragraph in Document(self.directory / "rules.docx").paragraphs}

    def test_an_article_and_its_item_put_between_others_take_their_form(self):
        for operation in ({"op": "insert_paragraph", "after": 2, "text": ARTICLE}, {"op": "insert_markdown", "after": 2, "markdown": f"{ARTICLE}\n\n{ITEM}"}):
            with self.subTest(operation["op"]):
                paragraphs = self.edited(operation)
                article = paragraphs[ARTICLE]
                self.assertEqual([(run.text, bool(run.bold)) for run in article.runs], [("제3조(모임)", True), (" ① 매월 셋째 주에 모인다.", False)])
                self.assertEqual(article.paragraph_format.space_before, Pt(9))
        self.assertEqual((paragraphs[ITEM].paragraph_format.left_indent, paragraphs[ITEM].runs[0].font.size), (Pt(20), Pt(10)))

    def test_a_title_written_above_a_table_goes_to_the_page_the_table_goes_to(self):
        for room, starts_a_page in ((0, None), (480, True)):
            with self.subTest(room=room):
                title = self.edited({"op": "insert_markdown", "after": 3, "markdown": f"새 조문 견줌표\n\n{TABLE}"}, room_above_the_last_line=room)["새 조문 견줌표"]
                self.assertEqual((title.paragraph_format.keep_with_next, title.paragraph_format.page_break_before), (True, starts_a_page))


if __name__ == "__main__":
    unittest.main()
