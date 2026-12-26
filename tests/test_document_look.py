from pathlib import Path
import re
import tempfile
import unittest
import zipfile

from docx import Document
import pypdfium2

from doc_fixture import run_office, write_json
from render_fixture import can_render
from doc.blocks.composition import Caption, FieldStrip, FigureRow, KeyFigure, Kind, Lead, Section, Title, composed
from doc.blocks.design import Design
from doc.blocks.fences import fence_issues
from doc.blocks.grids import MEASURING_SLACK, figure_grid, one_line_width, text_width_points
from doc.blocks.markdown import Paragraph, Table, ThematicBreak, parse_markdown
from doc.blocks.pagination import page_foot_start
from core.css_color import contrast_ratio
from core.figure_phrase import figure_phrase
from core.office_routing import LOOK_SUFFIX
from doc.model.charts import specification
from look.derive import Look
from look.plain import plain_look
from look.seeds import seeds_of


SEEDS = {
    "subject": "slate roof, copper gutter, lichen", "paper": "#FFFFFF", "ink": "#1D2329", "accent": "#A4502A", "support": "#6B7F4E",
    "display": "NanumMyeongjo", "text": "Pretendard", "contrast": "firm", "corner": "square", "grouping": "rule", "density": "regular",
}
FIGURE_DESIGN = Design(plain_look())
REPORT = """지붕 점검 보고

# 견본관 지붕 점검 결과

동판 홈통 두 곳이 새고 있다. 장마 전에 고치면 천장은 손대지 않아도 된다.

**점검일:** 2026년 5월 4일
**점검자:** 이샘플

```figures
점검한 구역 | 12곳
새는 곳 | 2곳
고칠 값 | 약 3,400,000원
```

---

## 상태

북쪽 처마의 홈통이 벌어졌다.

*구역별 상태*

| 구역 | 길이(m) | 비용(원) |
|---|---|---|
| 북쪽 | 18 | 2,100,000 |
| 동쪽 | 12 | 900,000 |
| 남쪽 | 9 | 400,000 |
| 모두 | 39 | 3,400,000 |

## 고칠 일

두 가지를 차례로 한다.

1. 홈통 이음매를 **다시 납땜**한다.
2. 낙엽 거름망을 단다.

> **결정할 일** 5월 안에 작업 날짜를 정한다.

## 남은 확인

배수관 안쪽은 비가 온 뒤에 다시 본다.
"""
LATIN_NOTE = "# Roof check\n\n## State\n\nThe north gutter leaks.\n\n## Work\n\nSolder the joint again.\n"


def composition_of(markdown):
    return composed(parse_markdown(markdown))


def of_type(blocks, kind):
    return [block for block in blocks if isinstance(block, kind)]


class CompositionTest(unittest.TestCase):
    def test_the_title_block_is_read_from_where_the_source_puts_things(self):
        kind, title, lead, fields, figures, first, *_ = composition_of(REPORT)
        self.assertEqual((kind, title), (Kind("지붕 점검 보고"), Title("견본관 지붕 점검 결과")))
        self.assertIsInstance(lead, Lead)
        self.assertEqual([pair.label for pair in fields.pairs], ["점검일", "점검자"])
        self.assertEqual([(figure.caption, figure.phrase.text) for figure in figures.figures], [("점검한 구역", "12곳"), ("새는 곳", "2곳"), ("고칠 값", "약 3,400,000원")])
        self.assertEqual(first, Section(1, "상태", "1"))

    def test_a_title_block_leaves_the_line_to_the_section_right_under_it(self):
        cases = {
            "# A\n\n**Day:** 3 May\n\n## B\n": [True],
            "# A\n\n**Day:** 3 May\n\n```figures\na | 2\n```\n\n## B\n": [False, True],
            "# A\n\n**Day:** 3 May\n\nOne.\n\nTwo.\n\n## B\n": [False],
        }
        for markdown, shared in cases.items():
            with self.subTest(markdown):
                self.assertEqual([block.is_over_section for block in composition_of(markdown) if isinstance(block, (FieldStrip, FigureRow))], shared)

    def test_a_figures_block_that_is_not_label_and_number_pairs_is_refused(self):
        cases = {"no number": "Repairs | soon", "no label": "| 12", "a header row": "a | b | c\n1 | 2 | 3", "a clause": "Left | 12 boxes once the van is back", "five figures": "\n".join(f"n{count} | {count}" for count in range(5))}
        for reason, lines in cases.items():
            with self.subTest(reason):
                self.assertEqual([issue.kind.code for issue in fence_issues(parse_markdown(f"```figures\n{lines}\n```\n"), "a.md")][:1], ["FIGURES_BLOCK_INVALID"])

    def test_nothing_is_promoted_that_the_source_did_not_set_apart(self):
        cases = {
            "a labelled step stays a step": ("# A\n\n1. **Date:** the day we move\n\n## B\n", FieldStrip),
            "a table stays a table": ("# A\n\n| Day | Room |\n|---|---|\n| 3 | 14 |\n\n## B\n", FigureRow),
            "two opening paragraphs are body text": ("# A\n\nOne.\n\nTwo.\n\n## B\n", Lead),
        }
        for reason, (markdown, promoted) in cases.items():
            with self.subTest(reason):
                self.assertEqual(of_type(composition_of(markdown), promoted), [])

    def test_sections_are_numbered_once(self):
        cases = {
            "## A\n\n## B\n\n## C\n": ["1", "2", "3"],
            "## A\n\n## B\n": ["", ""],
            "## 1. A\n\n## 2. B\n\n## Notes\n": ["1", "2", ""],
            "## Week 1\n\n## Week 2\n\n## Week 3\n": ["", "", ""],
        }
        for markdown, numbers in cases.items():
            with self.subTest(markdown):
                self.assertEqual([section.number for section in of_type(composition_of(markdown), Section)], numbers)

    def test_a_total_row_is_known_by_its_sums_or_its_bold_and_never_by_its_word(self):
        header = "| item | a | b |\n|---|---|---|\n"
        cases = {
            "| x | 1 | 2 |\n| y | 3 | 4 |\n| z | 4 | 6 |\n": True,
            "| x | 1 | 2 |\n| y | 3 | 4 |\n| **z** | **9** | **9** |\n": True,
            "| x | 1 | 2 |\n| y | 3 | 4 |\n| Total | 9 | 9 |\n": False,
        }
        for rows, has_total in cases.items():
            with self.subTest(rows):
                self.assertEqual(of_type(composition_of(header + rows), Table)[0].has_total, has_total)

    def test_a_page_never_ends_on_a_line_whose_table_starts_the_next(self):
        blocks = composition_of("# A\n\n## B\n\nIt is wet.\n\nThe depths:\n\n| a |\n|---|\n| b |\n\n## C\n\nThe widths:\n\n| a |\n|---|\n| b |\n")
        section, following = [index for index, block in enumerate(blocks) if isinstance(block, Section)]
        cases = {
            "a heading alone": ((section, following, "", "Itiswet.", True), section),
            "a line that introduces": ((section, following, "Itiswet.Thedepths:", "ab", True), section + 2),
            "a heading with its introducing line": ((following, len(blocks), "Thewidths:", "ab", True), following),
            "plain text": ((section, following, "Itiswet.", "Thedepths:ab", True), None),
            "the same words again before the line that introduces": ((section, following, "Thedepths:", "Thedepths:ab", True), None),
        }
        for reason, (foot, start) in cases.items():
            with self.subTest(reason):
                self.assertEqual(page_foot_start(blocks, *foot), start)

    def test_an_emphasized_line_is_a_caption_only_beside_what_it_names(self):
        self.assertEqual(of_type(composition_of("*Fig*\n\n| a |\n|---|\n| b |\n"), Caption), [Caption("Fig", is_above=True)])
        self.assertEqual(composition_of("*alone*\n\ntext\n"), [Paragraph("*alone*"), Paragraph("text")])

    def test_a_caption_between_two_tables_names_the_one_the_others_show(self):
        table = "| a |\n|---|\n| b |"
        cases = {
            "captions stand above": (["*1*", table, "*2*", table], [True, True]),
            "captions stand below": ([table, "*1*", table, "*2*"], [False, False]),
            "only the second has one": ([table, "*2*", table], [True]),
        }
        for reason, (parts, sides) in cases.items():
            with self.subTest(reason):
                self.assertEqual([caption.is_above for caption in of_type(composition_of("\n\n".join(parts)), Caption)], sides)

    def test_a_rule_is_kept_only_where_nothing_else_draws_one(self):
        self.assertEqual(of_type(composition_of(REPORT), ThematicBreak), [])
        self.assertEqual(len(of_type(composition_of("# A\n\none\n\n---\n\ntwo\n"), ThematicBreak)), 1)


class KeyFigureTest(unittest.TestCase):
    def grid(self, *figures: str):
        row = FigureRow(tuple(KeyFigure("Caption", figure_phrase(figure)) for figure in figures))
        return row, figure_grid(FIGURE_DESIGN, row)

    def test_a_phrase_takes_a_wider_cell_or_a_smaller_size_before_it_breaks(self):
        full, whole = FIGURE_DESIGN.sizes.figure, text_width_points(FIGURE_DESIGN)
        for figures, is_full_size in (
            (("$18,400", "$23,900", "$5,500", "about 6,300 kWh"), True),
            (("약 1,240,000 킬로와트시", "12.5%", "42건", "3,754만원"), True),
            (("3,180만원", "$1,413,900", "월 1,248만원", "2027년 1월 29일까지"), False),
            (("약 1,240,000 킬로와트시", "3,250 킬로볼트암페어", "2027년 1월 29일", "3,754만원"), False),
        ):
            with self.subTest(figures=figures):
                row, grid = self.grid(*figures)
                self.assertFalse(grid.is_wrapped)
                self.assertEqual(grid.size == full, is_full_size)
                self.assertAlmostEqual(sum(grid.widths), whole, places=3)
                for figure, width in zip(row.figures, grid.widths):
                    self.assertGreaterEqual(width + MEASURING_SLACK, one_line_width(FIGURE_DESIGN, figure, grid.size / full))

    def test_cells_stay_even_while_every_phrase_fits_and_only_a_row_too_long_for_the_page_breaks(self):
        _, even = self.grid("96건", "10.4시간", "12.5%")
        self.assertEqual(len(set(even.widths)), 1)
        self.assertTrue(self.grid(*["약 1,240,000 킬로와트시"] * 4)[1].is_wrapped)


class WrittenLookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary_directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary_directory.cleanup)
        cls.directory = Path(cls.temporary_directory.name)
        cls.look = Look(seeds_of(SEEDS, "roof")[0])
        for name, markdown in (("roof", REPORT), ("note", LATIN_NOTE)):
            (cls.directory / f"{name}.md").write_text(markdown, encoding="utf-8")
            write_json(cls.directory / f"{name}{LOOK_SUFFIX}", SEEDS)
            assert run_office(["create", f"{name}.docx", f"{name}.md"], cls.directory)["status"] == "ok"

    def part(self, name, document="roof.docx"):
        with zipfile.ZipFile(self.directory / document) as archive:
            return archive.read(f"word/{name}.xml").decode()

    def test_the_theme_carries_the_looks_colors_and_fonts_and_the_styles_point_at_it(self):
        theme, styles, document = self.part("theme/theme1"), self.part("styles"), self.part("document")
        for slot, color in self.look.theme_colors(self.look.print).items():
            self.assertRegex(theme, rf'<a:{slot}><a:srgbClr val="{color.lstrip("#")}"')
        self.assertIn('<a:ea typeface="NanumMyeongjo"/>', theme)
        for style in ("Title", "Heading1", "BodyText"):
            self.assertRegex(re.search(rf'<w:style [^>]*w:styleId="{style}".*?</w:style>', styles, re.S).group(0), r'<w:rFonts [^>]*Theme="(major|minor)HAnsi"')
        self.assertEqual([color for color in re.findall(r"<w:color [^>]*>", document) if "themeColor" not in color], [])

    def test_the_word_file_is_built_from_named_styles_and_real_numbering(self):
        document = Document(self.directory / "roof.docx")
        self.assertEqual([paragraph.text for paragraph in document.paragraphs if paragraph.style.name == "Heading 1"], ["상태", "고칠 일", "남은 확인"])
        self.assertEqual([table.style.name for table in document.tables], ["Look Fields", "Look Figures", "Look Table"])
        self.assertEqual(document.tables[2].rows[-1].cells[0].paragraphs[0].style.name, "Table Total")
        self.assertIn('<w:pStyle w:val="Heading1"/>', self.part("numbering"))

    def test_a_line_stays_on_the_page_of_what_it_introduces(self):
        kept = {paragraph.text: paragraph.paragraph_format.keep_with_next for paragraph in Document(self.directory / "roof.docx").paragraphs}
        self.assertEqual((kept["두 가지를 차례로 한다."], kept["북쪽 처마의 홈통이 벌어졌다."]), (True, True))
        self.assertIsNone(kept["배수관 안쪽은 비가 온 뒤에 다시 본다."])

    def test_a_caption_starts_where_its_table_starts(self):
        wide = " | ".join(["a long header that needs its width"] * 5)
        (self.directory / "wide.md").write_text(f"{LATIN_NOTE}\n*Every joint*\n\n| {wide} |\n|---|---|---|---|---|\n| {wide} |\n\n*One joint*\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
        write_json(self.directory / f"wide{LOOK_SUFFIX}", SEEDS)
        run_office(["create", "wide.docx", "wide.md"], self.directory)
        indents = {paragraph.text: paragraph.paragraph_format.left_indent for paragraph in Document(self.directory / "wide.docx").paragraphs}
        self.assertEqual((indents["Every joint"], indents["One joint"]), (0, None))

    def test_the_first_page_carries_only_its_number_and_later_pages_name_the_document(self):
        section = Document(self.directory / "roof.docx").sections[0]
        self.assertTrue(section.different_first_page_header_footer)
        self.assertEqual((section.header.paragraphs[0].text, section.first_page_header.paragraphs[0].text), ("지붕 점검 보고\t견본관 지붕 점검 결과", ""))
        for footer in (section.footer, section.first_page_footer):
            self.assertRegex(footer._element.xml, r'w:instr=" PAGE "[\s\S]*w:instr=" NUMPAGES "')

    def test_every_chart_label_reads_on_the_color_under_it(self):
        palette = self.look.print
        chart = specification({"type": "pie", "categories": list("abcdefg"), "series": [{"name": "s", "values": [7, 6, 5, 4, 3, 2, 1]}]}).look_in(palette)
        for index in range(7):
            with self.subTest(slice=index):
                self.assertGreaterEqual(contrast_ratio(chart.labels[0].at(index).text.color, chart.slice_color(index)), 3)

    def test_latin_text_hangs_from_a_side_column_and_korean_text_does_not(self):
        indents = [Document(self.directory / name).styles["Body Text"].paragraph_format.left_indent.mm for name in ("note.docx", "roof.docx")]
        self.assertGreater(indents[0], 30)
        self.assertEqual(indents[1], 0)

    def test_the_markdown_comes_back_as_it_was_written(self):
        run_office(["convert", "roof.docx", "back.md"], self.directory)
        back = (self.directory / "back.md").read_text(encoding="utf-8")
        self.assertEqual(composition_of(back), composition_of(REPORT.replace("2. 낙엽", "1. 낙엽")))

    def test_an_edit_continues_the_look(self):
        write_json(self.directory / "edits.json", [
            {"op": "insert_markdown", "at": "end", "markdown": "## 덧붙임\n\n사진은 따로 보낸다.\n\n| 사진 | 장 |\n|---|---|\n| 처마 | 4 |\n"},
            {"op": "insert_paragraph", "at": "end", "text": "끝에 붙인 문단."},
        ])
        self.assertEqual(run_office(["apply", "roof.docx", "edits.json", "--output", "edited.docx"], self.directory)["status"], "ok")
        edited = Document(self.directory / "edited.docx")
        styles = {paragraph.text: paragraph.style.name for paragraph in edited.paragraphs}
        self.assertEqual((styles["덧붙임"], styles["사진은 따로 보낸다."], styles["끝에 붙인 문단."]), ("Heading 1", "Body Text", "Body Text"))
        self.assertEqual(edited.tables[-1].style.name, "Look Table")

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_the_pdf_says_the_same_in_the_same_order(self):
        self.assertEqual(run_office(["create", "roof.pdf", "roof.md"], self.directory)["status"], "ok")
        drawn = "".join(page.get_textpage().get_text_range() for page in pypdfium2.PdfDocument(str(self.directory / "roof.pdf")))
        document = Document(self.directory / "roof.docx")
        written = [paragraph.text for block in document.iter_inner_content() for paragraph in ([block] if hasattr(block, "runs") else [inner for cell in block._cells for inner in cell.paragraphs])]
        position, drawn = 0, re.sub(r"\s+", "", drawn)
        for text in (re.sub(r"\s+", "", text) for text in written):
            position = drawn.find(text, position)
            self.assertNotEqual(position, -1, text)


if __name__ == "__main__":
    unittest.main()
