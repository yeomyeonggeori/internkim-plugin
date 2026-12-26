from pathlib import Path
import re
import tempfile
import unittest
import zipfile

from docx import Document
import pypdfium2

from doc_fixture import run_office, write_json
from balance.measure import measure_docx
from render_fixture import can_render
from doc.blocks.composition import Caption, FieldStrip, FigureRow, KeyFigure, Kind, Lead, Section, Title, composed
from doc.blocks.design import Design
from doc.blocks.fences import fence_issues
from doc.blocks.grids import MEASURING_SLACK, SPACE_BESIDE_A_FIGURE, figure_grid, one_line_width, table_grid, text_width_points, with_shared_edges
from doc.blocks.markdown import Paragraph, Table, ThematicBreak, parse_markdown
from doc.blocks.pagination import page_foot_start
from core.css_color import contrast_ratio
from core.figure_phrase import figure_phrase
from fonts.registry import BUNDLED_FAMILIES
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

```steps
5월 6일 09:00 | 비계를 **북쪽**에 세운다.
5월 7~8일 | 이음매를 납땜한다.
```

## 남은 확인

배수관 안쪽은 비가 온 뒤에 다시 본다.
"""
LATIN_NOTE = "# Roof check\n\n## State\n\nThe north gutter leaks.\n\n## Work\n\nSolder the joint again.\n"


def written_log(columns, days=4, turns=("a", "b", "c")):
    rows = "".join(f"| {day} | {turn} |{' ___ |' * columns}\n" for day in range(1, days + 1) for turn in turns)
    return f"| Day | Turn |{' Mark |' * columns}\n|---|---|{'---|' * columns}\n{rows}"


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

    def test_a_labelled_line_too_long_for_the_title_block_opens_the_document(self):
        told = "**Asked:** " + "Approve the new gutters this month. " * 5
        long, short = Lead(told.strip()), "**Day:** 3 May"
        cases = {
            f"{told}\n\n{short}": [long, ["Day"]],
            f"The gutters leak.\n\n{told}\n\n{short}": [Lead("The gutters leak."), ["Day"], Paragraph(told.strip())],
        }
        for opening, expected in cases.items():
            with self.subTest(opening):
                _, *read, _ = composition_of(f"# A\n\n{opening}\n\n## B\n")
                self.assertEqual([[pair.label for pair in block.pairs] if isinstance(block, FieldStrip) else block for block in read], expected)

    def test_a_log_of_every_day_and_turn_sets_the_turns_side_by_side(self):
        def shape(markdown):
            rows = composition_of(markdown)[0].rows
            return len(rows), len(rows[0])

        self.assertEqual(composition_of(written_log(1))[0].rows[:2], [["Day", "a Mark", "b Mark", "c Mark"], ["1", "", "", ""]])
        self.assertEqual(composition_of(written_log(2))[0].rows[:3], [["Day", "", "a", "b", "c"], ["1", "Mark", "", "", ""], ["", "Mark", "", "", ""]])
        self.assertEqual(composition_of(re.sub(r"\| \d \| ([bc])", r"|  | \1", written_log(1)))[0].rows, composition_of(written_log(1))[0].rows)
        left_alone = {"short": written_log(1, days=2), "one row missing": written_log(1).rsplit("|\n", 2)[0] + "|\n", "a value filled in": written_log(1).replace("___", "5", 1)}
        for reason, markdown in left_alone.items():
            with self.subTest(reason):
                self.assertEqual(shape(markdown)[0], markdown.count("\n") - 1)
        self.assertEqual([row[:2] for row in composition_of(written_log(3))[0].rows[1:5]], [["1", "a"], ["", "b"], ["", "c"], ["2", "a"]])

    def test_a_blank_in_a_line_is_long_enough_to_write_on_and_one_already_long_stays(self):
        self.assertEqual([block.text for block in composition_of(f"Name: ___ Date: {'_' * 12}\n\n- Signed ___, on ___/___ or ___월 ___일\n")], [f"Name: {'_' * 14} Date: {'_' * 12}", "Signed {0}{0}, on {0}/{0} or {0}월 {0}일".format("_" * 7)])

    def test_a_day_with_a_date_to_write_beside_it_still_names_its_rows(self):
        dated = re.sub(r"^\| (\d) \|", r"| Day \1 ___/___ |", written_log(3), flags=re.MULTILINE)
        between = re.sub(r"^\| (\w+) \|", r"| \1 | ___ |", written_log(3), flags=re.MULTILINE).replace("|---|", "|---|---|", 1)
        self.assertEqual([row[:3] for row in composition_of(between)[0].rows[1:4]], [["1", "", "a"], ["", "", "b"], ["", "", "c"]])
        first_only = re.sub(r"^\| (Day \d) \S+ \| ([bc])", r"| \1 | \2", dated, flags=re.MULTILINE)
        self.assertEqual(composition_of(first_only)[0].rows, composition_of(dated)[0].rows)
        self.assertEqual([row[0] for row in composition_of(dated)[0].rows[1:5]], [f"Day 1 {'_' * 7}/{'_' * 7}", "", "", f"Day 2 {'_' * 7}/{'_' * 7}"])

    def test_a_stronger_line_ends_each_day_of_a_log(self):
        logs = {
            "days named": (written_log(3), (3, 6, 9)),
            "days to write in": (re.sub(r"^\| \d \|", "| ___ |", written_log(3), flags=re.MULTILINE), (3, 6, 9)),
            "boxes to tick": (written_log(3).replace("| ___ | ___ | ___ |", "| ☐ | ☐ | ___ |"), (3, 6, 9)),
            "two things a day": (written_log(2), (2, 4, 6)),
            "one line a day": (written_log(1), ()),
            "no turns": (re.sub(r"\| [abc] \|", lambda turn, count=iter(range(99)): f"| {next(count)} |", written_log(3)), ()),
        }
        for reason, (markdown, ends) in logs.items():
            with self.subTest(reason):
                self.assertEqual(composition_of(markdown)[0].group_ends, ends)

    def test_labels_on_one_line_are_read_apart(self):
        strip = composition_of("# A\n\n**Clinic:** ___  **Week of:** ___ to ___  **Fridge:** 2\n\n## B\n")[1]
        self.assertEqual([pair.label for pair in strip.pairs], ["Clinic", "Week of", "Fridge"])

    def test_a_step_does_not_say_again_when_it_happens(self):
        steps = composition_of("```steps\n8 May | 8 May: the pump is changed\n9 May | 9 Mayors come\n9:00 | Doors open at 9:00\n```\n")[0]
        self.assertEqual([step.text for step in steps.entries], ["the pump is changed", "9 Mayors come", "Doors open at 9:00"])

    def test_tables_of_one_section_start_on_one_edge(self):
        wide = "| Item | What it means for the hall | What it costs in a year | Who pays |\n|---|---|---|---|\n| Roof | The north side is dry again | 4,000 with the scaffold | The trust |\n"
        design = Design(plain_look(), is_east_asian=False)
        blocks = with_shared_edges(design, composition_of(f"# A\n\n## B\n\n{wide}\nThen:\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## C\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"))
        self.assertEqual([table_grid(design, table).indent > 0 for table in of_type(blocks, Table)], [False, False, True])

    def test_a_figure_does_not_say_again_what_its_caption_counts(self):
        row = composition_of("# A\n\n```figures\nBoats launched | 9 boats\nLength | 12 m\nLate | 12%\n```\n\n## B\n")[1]
        self.assertEqual([figure.phrase.text for figure in row.figures], ["9", "12 m", "12%"])

    def test_a_steps_block_holds_when_and_what_on_each_line(self):
        cases = {"no what": "09:00 | ", "no line says when": "| a\n| b", "no separator": "09:00 we start"}
        for reason, lines in cases.items():
            with self.subTest(reason):
                self.assertEqual({issue.kind.code for issue in fence_issues(parse_markdown(f"```steps\n{lines}\n```\n"), "a.md")}, {"STEPS_BLOCK_INVALID"})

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
            "## 3 — A\n\n## 1 — B\n\n## 2 — C\n\n## Notes\n": ["3", "1", "2", ""],
            "## A. North\n\n## B. South\n\n## C. East\n": ["A", "B", "C"],
            "## 제1조 목적\n\n## 제2조 적용\n\n## 제3조 시행\n": ["", "", ""],
            "## 3 rooms left\n\n## Food\n\n## Travel\n": ["1", "2", "3"],
            "## Cost\n\n## Time\n\n## Risk\n\n## Annex B\n": ["1", "2", "3", ""],
        }
        for markdown, numbers in cases.items():
            with self.subTest(markdown):
                self.assertEqual([section.number for section in of_type(composition_of(markdown), Section)], numbers)

    def test_a_reading_that_happens_to_be_the_sum_of_the_earlier_ones_is_no_total(self):
        table = "| At | Drop | Hours |\n|---|---|---|\n| 7 May 02:00 | 6 | 4 |\n| 7 May 06:00 | 12 | 8 |\n| {} | 18 | 12 |\n"
        self.assertEqual([composition_of(table.format(last))[0].has_total for last in ("7 May 10:00", "All day")], [False, True])

    def test_a_kind_that_only_says_the_title_again_is_left_out(self):
        self.assertEqual(of_type(composition_of("Fridge log\n\n# Fridge Log\n\n## A\n"), Kind), [])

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

    def test_a_unit_keeps_its_line_in_a_program_that_puts_a_space_before_it(self):
        for figures in (("526,500,000원", "483,010,000원", "43,490,000원", "91.7%"), ("2026년 3월", "약 32,702,400원", "36명")):
            with self.subTest(figures=figures):
                row, grid = self.grid(*figures)
                scale = grid.size / FIGURE_DESIGN.sizes.figure
                for figure, width in zip(row.figures, grid.widths):
                    self.assertGreaterEqual(width + MEASURING_SLACK, one_line_width(FIGURE_DESIGN, figure, scale, SPACE_BESIDE_A_FIGURE))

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
        (self.directory / "wide.md").write_text(f"{LATIN_NOTE}\n*Every joint*\n\n| {wide} |\n|---|---|---|---|---|\n| {wide} |\n\n## Joints\n\n*One joint*\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
        write_json(self.directory / f"wide{LOOK_SUFFIX}", SEEDS)
        run_office(["create", "wide.docx", "wide.md"], self.directory)
        indents = {paragraph.text: paragraph.paragraph_format.left_indent for paragraph in Document(self.directory / "wide.docx").paragraphs}
        self.assertEqual((indents["Every joint"], indents["One joint"]), (0, None))

    def test_a_word_file_whose_look_names_a_font_it_cannot_carry_says_so_and_a_pdf_has_nothing_to_say(self):
        left_out = next(family.name for family in BUNDLED_FAMILIES if not family.is_carried_by_office)
        (self.directory / "named.md").write_text(LATIN_NOTE, encoding="utf-8")
        write_json(self.directory / f"named{LOOK_SUFFIX}", {**SEEDS, "display": left_out})
        codes = {name: [issue["code"] for issue in run_office(["create", name, "named.md"], self.directory)["issues"]] for name in ("named.docx", "named.pdf")}
        self.assertEqual({name: "FONT_NOT_EMBEDDED" in found for name, found in codes.items()}, {"named.docx": True, "named.pdf": False})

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

    def test_a_sheet_to_fill_by_hand_stands_on_one_page_with_the_text_around_it(self):
        rows = "".join(f"| {day if turn == 'Opening' else ''} | {turn} | ___ | ___ | ___ | ___ |\n" for day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun") for turn in ("Opening", "Midday", "Closing"))
        steps = "".join(f"{number}. Read it again after a quarter of an hour, write both readings down and tell the person on duty.\n" for number in range(1, 5))
        (self.directory / "sheet.md").write_text(f"# Cold room\n\nWrite all four down.\n\n| Day | Check | Now | Min | Max | By |\n|---|---|---|---|---|---|\n{rows}\n## Too warm\n\n{steps}", encoding="utf-8")
        write_json(self.directory / f"sheet{LOOK_SUFFIX}", SEEDS)
        run_office(["create", "sheet.docx", "sheet.md"], self.directory)
        pages = measure_docx(self.directory / "sheet.docx")
        self.assertEqual(([page.fill <= 0.96 for page in pages], len(pages)), ([True], 1))
        (self.directory / "long.md").write_text((self.directory / "sheet.md").read_text(encoding="utf-8") + steps * 3, encoding="utf-8")
        told = run_office(["create", "long.docx", "long.md", "--look", f"sheet{LOOK_SUFFIX}"], self.directory)
        self.assertEqual([issue["code"] for issue in told["issues"]], ["SHEET_RUNS_OVER"])
        self.assertGreaterEqual(min(row.height.mm for row in Document(self.directory / "sheet.docx").tables[0].rows[1:]), 6.9)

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
