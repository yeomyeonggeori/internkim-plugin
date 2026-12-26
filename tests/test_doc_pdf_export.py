import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from doc_fixture import OFFICE_ENTRY, run_office, run_office_python
from render_fixture import run_office_without_renderer
from report_fixture import CHART_IMAGE, REPORT_MARKDOWN, pdf_text


def export_pdf(markdown_name, working_directory):
    return run_office(["create", str(Path(markdown_name).with_suffix(".pdf")), markdown_name], working_directory)


class DocumentPdfTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        (self.directory / "보고서.md").write_text(REPORT_MARKDOWN, encoding="utf-8")
        run_office_python(CHART_IMAGE, self.directory)

    def tearDown(self):
        self.temporary_directory.cleanup()

    @unittest.skipUnless(shutil.which("bun"), "bun is not installed")
    def test_markdown_pdf_is_typeset_with_extractable_korean_text(self):
        envelope = export_pdf("보고서.md", self.directory)
        self.assertEqual(envelope["status"], "ok", envelope["issues"])
        text = pdf_text("보고서.pdf", self.directory)
        self.assertIn("42억 3,000만 원", text)
        self.assertIn("1 / 1", text)
        validation = run_office(["check", "보고서.pdf", "--required-text", "대형 고객 3곳"], self.directory)
        self.assertEqual(validation["status"], "ok", validation["issues"])

    @unittest.skipUnless(shutil.which("bun"), "bun is not installed")
    def test_no_heading_is_left_alone_at_the_bottom_of_a_page(self):
        sentence = "본 절은 사업 추진 현황과 향후 계획을 설명하며, 각 항목의 근거 자료와 일정, 담당 조직을 함께 정리한다. "
        sections = [f"## {number}. 추진 항목 {number}\n\n{sentence * (2 + number * 7 % 9)}\n" for number in range(1, 31)]
        (self.directory / "긴보고서.md").write_text("# 하반기 사업 보고서\n\n서른 개 항목의 현황과 계획입니다.\n\n" + "\n".join(sections), encoding="utf-8")
        self.assertEqual(export_pdf("긴보고서.md", self.directory)["status"], "ok")
        code = (
            "import json, pypdfium2\n"
            "document = pypdfium2.PdfDocument('긴보고서.pdf')\n"
            "print(json.dumps([[line.strip() for line in page.get_textpage().get_text_range().splitlines() if line.strip()] for page in document]))\n"
        )
        completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "python", "-c", code], capture_output=True, text=True, cwd=self.directory, check=True)
        pages = json.loads(completed.stdout)
        self.assertGreater(len(pages), 3)
        for number, lines in enumerate(pages[:-1], start=1):
            body = [line for line in lines if line.replace(" ", "") != f"{number}/{len(pages)}" and line != "하반기 사업 보고서"]
            self.assertNotRegex(body[-1], r"^(\d+ ?)?추진 항목 \d+$", f"page {number} ends with a heading")

    @unittest.skipUnless(shutil.which("bun"), "bun is not installed")
    def test_a_heading_with_a_chart_under_it_stays_on_its_page(self):
        chart = "```chart\ntype: column\nlabels: 봄, 여름\nvalues: 3, 5\n```\n"
        (self.directory / "차트.md").write_text(f"# 계절별 방문\n\n여름 방문이 봄보다 많습니다.\n\n## 첫째\n\n{chart}\n## 둘째\n\n{chart}\n## 셋째\n\n{chart}", encoding="utf-8")
        self.assertEqual(export_pdf("차트.md", self.directory)["status"], "ok")
        self.assertEqual(run_office(["check", "차트.pdf"], self.directory)["details"]["pageCount"], 2)

    @unittest.skipUnless(shutil.which("bun"), "bun is not installed")
    def test_a_character_no_font_draws_is_named(self):
        (self.directory / "기호.md").write_text("# 기호\n\n완료 😀\n", encoding="utf-8")
        envelope = export_pdf("기호.md", self.directory)
        self.assertEqual([(issue["code"], issue["location"]) for issue in envelope["issues"]], [("GLYPH_NOT_COVERED", "😀")])


    def test_without_a_renderer_the_export_refuses_and_writes_nothing(self):
        before = sorted(self.directory.iterdir())
        completed = run_office_without_renderer(["create", "보고서.pdf", "보고서.md"], self.directory)
        envelope = json.loads(completed.stdout)
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stderr, "")
        self.assertEqual([issue["code"] for issue in envelope["issues"]], ["RENDERER_UNAVAILABLE"])
        self.assertIn("office setup", envelope["issues"][0]["suggestion"])
        self.assertEqual(sorted(self.directory.iterdir()), before)


class ExportFormatTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        (self.directory / "메모.md").write_text("# 메모\n\n이샘플이 작성했다.\n", encoding="utf-8")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_the_output_extension_picks_the_format(self):
        for name, signature in (("메모.pdf", b"%PDF-"), ("메모.docx", b"PK")):
            with self.subTest(output=name):
                envelope = run_office(["create", name, "메모.md"], self.directory)
                self.assertNotEqual(envelope["status"], "error", envelope["issues"])
                self.assertTrue((self.directory / name).read_bytes().startswith(signature))

    def test_an_output_that_is_neither_docx_nor_pdf_is_refused_before_writing(self):
        envelope = run_office(["create", "메모.doc", "메모.md"], self.directory)
        self.assertEqual([issue["code"] for issue in envelope["issues"]], ["WRONG_OUTPUT_FORMAT"])
        self.assertIn("메모.pdf", envelope["issues"][0]["suggestion"])
        self.assertFalse((self.directory / "메모.doc").exists())

    def test_there_is_no_format_flag_to_disagree_with_the_extension(self):
        envelope = run_office(["create", "메모.docx", "메모.md", "--format", "pdf"], self.directory)
        self.assertEqual([issue["code"] for issue in envelope["issues"]], ["INVALID_ARGUMENTS"])
        self.assertFalse((self.directory / "메모.docx").exists())


if __name__ == "__main__":
    unittest.main()
