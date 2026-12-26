import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

from company_template_fixture import COLORS, OLD_SLIDE_TEXT, STANDARD, company_template
from composed_deck_fixture import ASKS, CHART, COVER, POINTS, TABLE, build_deck, check_deck, issue_codes, write_deck
from core.css_color import contrast_ratio
from deck.company_template.kept_file import PRESENTATION_CONTENT_TYPE, TEMPLATE_CONTENT_TYPE  # noqa: E402
from deck.deck_look import template_look  # noqa: E402
from render_fixture import can_render
from task_context_fixture import CONTEXT_VARIABLE, write_context_at


LONG_TITLE = "토요일 오전 교실을 두 번으로 나누어 기다리는 분을 모두 받습니다"
FIGURES = {"title": "참가비는 10,000원입니다", "figures": [{"value": "10,000원", "label": "참가비"}, {"value": "8명", "label": "한 반 정원"}], "space": "신청서 QR 코드"}
ALONE = {"title": "이제 두 번째 이야기입니다", "lead": "다음 분기에 무엇을 정할지 봅니다", "notes": "잠시 쉬었다가 시작합니다."}
DECK = [COVER, {**POINTS, "title": LONG_TITLE}, TABLE, ALONE, CHART, FIGURES, ASKS]


def as_template_file(source: Path, target: Path) -> Path:
    with zipfile.ZipFile(source) as package, zipfile.ZipFile(target, "w") as written:
        for name in package.namelist():
            written.writestr(name, package.read(name).replace(PRESENTATION_CONTENT_TYPE, TEMPLATE_CONTENT_TYPE))
    return target


def without_look(directory: Path, pages: list[dict]) -> Path:
    deck_path = write_deck(directory, pages)
    (deck_path / "look.json").unlink()
    return deck_path


def text_of(shape) -> str:
    return shape.text_frame.text if shape.has_text_frame else ""


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class CompanyTemplateDeckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        cls.template_path = company_template(directory / "company.pptx", STANDARD)
        deck_path = without_look(directory / "deck", DECK)
        cls.envelope = build_deck(deck_path, extra=["--template", str(as_template_file(cls.template_path, directory / "company.potx"))])
        cls.deck = Presentation(cls.envelope["outputPath"])
        cls.has_look_file = (deck_path / "look.json").exists()

    def test_the_deck_stands_on_the_layouts_of_the_template_and_holds_none_of_its_slides(self):
        template = Presentation(str(self.template_path))
        self.assertEqual((self.envelope["status"], issue_codes(self.envelope), self.has_look_file), ("ok", set(), False))
        self.assertEqual((self.deck.slide_width, self.deck.slide_height), STANDARD)
        self.assertEqual([slide.slide_layout.name for slide in self.deck.slides], ["Title Slide", "Title Only", "Title Only", "Section Header", "Title Only", "Title Only", "Title Only"])
        self.assertEqual([layout.name for layout in self.deck.slide_layouts], [layout.name for layout in template.slide_layouts])
        self.assertNotIn(OLD_SLIDE_TEXT, [text_of(shape) for slide in self.deck.slides for shape in slide.shapes])

    def test_titles_and_numbers_fill_the_placeholders_the_template_places(self):
        self.assertEqual([slide.shapes.title.text_frame.text for slide in self.deck.slides], [page["title"] for page in DECK])
        placeholders = [shape for slide in self.deck.slides for shape in slide.placeholders]
        self.assertTrue(all(shape._element.spPr.find(qn("a:xfrm")) is None for shape in placeholders))
        self.assertEqual([sum(shape._element.ph.get("type") == "sldNum" for shape in slide.placeholders) for slide in self.deck.slides], [0, 1, 1, 0, 1, 1, 1])
        self.assertEqual(self.deck.slides[0].placeholders[1].text_frame.text.split("\n"), [COVER["lead"], COVER["meta"]])

    def test_only_a_title_too_long_for_its_place_is_set_smaller(self):
        sizes = [slide.shapes.title.text_frame.paragraphs[0].runs[0].font.size for slide in self.deck.slides]
        self.assertEqual([size is not None for size in sizes], [page["title"] == LONG_TITLE for page in DECK])

    def test_every_run_names_the_fonts_and_the_main_colors_of_the_theme(self):
        faces = {node.get("typeface") for slide in self.deck.slides for node in slide._element.iter(qn("a:latin"), qn("a:ea"))}
        self.assertTrue(faces and all(face.startswith("+m") for face in faces), faces)
        written = {node.get("val") for slide in self.deck.slides for node in slide._element.iter(qn("a:srgbClr"))}
        self.assertEqual(written & set(COLORS.values()), set())

    def test_the_drawn_parts_keep_clear_of_the_title_and_the_foot(self):
        frame = template_look(self.template_path, {"pages": [COVER]})[0].frame
        emu = self.deck.slide_height / 900
        for slide in list(self.deck.slides)[1:]:
            for shape in slide.shapes:
                if not shape.is_placeholder:
                    with self.subTest(shape.name):
                        self.assertGreaterEqual(shape.top / emu, frame.top - 12)
                        self.assertLessEqual((shape.top + shape.height) / emu, frame.foot_line + 12)
                        self.assertLessEqual((shape.left + shape.width) / emu, frame.right + 12)

    def test_the_chart_opens_with_its_workbook_and_the_notes_are_kept(self):
        chart = next(shape.chart for shape in self.deck.slides[4].shapes if shape.has_chart)
        self.assertEqual(list(chart.plots[0].series[0].values), CHART["chart"]["series"][0]["values"])
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(chart.part.chart_workbook.xlsx_part.blob)))
        self.assertEqual(self.deck.slides[3].notes_slide.notes_text_frame.text, ALONE["notes"])

    def test_no_two_shapes_of_a_slide_share_an_identifier(self):
        for slide in self.deck.slides:
            identifiers = [node.get("id") for node in slide._element.iter(qn("p:cNvPr"))]
            self.assertEqual(len(identifiers), len(set(identifiers)))


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class TemplateOnALoopTest(unittest.TestCase):
    def test_a_looping_deck_leaves_out_the_foot_of_the_template_and_sets_its_text_large(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        deck_path = without_look(directory / "deck", [COVER, {"title": "배송이 빨라졌습니다", "points": [{"head": "밤에 분류합니다"}, {"head": "지역별로 돕니다"}]}])
        (deck_path / "look.json").write_text('{"shown": "loop"}', encoding="utf-8")
        built = build_deck(deck_path, extra=["--template", str(company_template(directory / "company.pptx", STANDARD))])
        slide = Presentation(built["outputPath"]).slides[1]
        self.assertEqual([shape._element.ph.get("type") for shape in slide.placeholders], ["title"])
        sizes = [run.font.size.pt for shape in slide.shapes if shape.has_text_frame and not shape.is_placeholder for paragraph in shape.text_frame.paragraphs for run in paragraph.runs]
        self.assertGreaterEqual(min(sizes), 26)
        self.assertTrue(built["details"]["pptx"]["show"]["loops"])


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class TemplateTitleFitTest(unittest.TestCase):
    def test_a_title_fits_its_place_in_the_template_font_and_in_the_family_the_pdf_draws(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        title = "The harbour line keeps its spring timetable"

        def share(font: str, title: str) -> float:
            template = template_look(company_template(directory / f"{font}.pptx", STANDARD, font), {"pages": [{"title": title}]})[0].template
            return template.share_that_fits(template.page.title, (title,))

        self.assertEqual(share("Calibri", title), share("Pretendard", title))
        self.assertLess(share("Courier New", title.removesuffix(" timetable")), share("D2Coding", title.removesuffix(" timetable")))


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class TemplateRefusalTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def refused(self, template: Path, pages: list[dict]) -> set[str]:
        return issue_codes(check_deck(without_look(self.directory / "deck", pages), ["--template", str(template)]))

    def test_a_file_that_is_no_presentation_is_refused(self):
        path = self.directory / "company.pptx"
        path.write_text("a price list", encoding="utf-8")
        self.assertEqual(self.refused(path, [COVER, POINTS]), {"TEMPLATE_UNREADABLE"})

    def test_a_template_without_a_titled_layout_is_refused(self):
        path = company_template(self.directory / "company.pptx")
        presentation = Presentation(str(path))
        for layout in presentation.slide_layouts:
            for shape in list(layout.placeholders):
                shape._element.getparent().remove(shape._element)
        presentation.save(str(path))
        self.assertEqual(self.refused(path, [COVER, POINTS]), {"TEMPLATE_WITHOUT_FRAME"})

    def test_what_the_cover_of_the_template_has_no_place_for_is_refused(self):
        path = company_template(self.directory / "company.pptx")
        self.assertEqual(self.refused(path, [COVER | {"space": "협력사 로고"}, POINTS]), {"SPACE_NOT_PLACED"})

    def test_a_photo_stands_as_a_picture_inside_the_frame(self):
        photo = self.directory / "wide.png"
        Image.new("RGB", (1600, 400), (200, 120, 40)).save(photo)
        state = self.directory / "office"
        state.mkdir()
        (state / "deck-preparation.json").write_text(json.dumps({"images": [{"path": str(photo)}]}), encoding="utf-8")
        context = write_context_at(self.directory / "task-context.json", {"today": "2026-10-04"})
        deck_path = without_look(self.directory / "deck", [COVER, POINTS | {"photo": str(photo)}])
        envelope = build_deck(deck_path, extra=["--template", str(company_template(self.directory / "company.pptx"))], environment={**os.environ, CONTEXT_VARIABLE: str(context)})
        picture = next(shape for shape in Presentation(envelope["outputPath"]).slides[1].shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE)
        drawn = (1600 * (1 - picture.crop_left - picture.crop_right)) / (400 * (1 - picture.crop_top - picture.crop_bottom))
        self.assertAlmostEqual(drawn, picture.width / picture.height, places=2)


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class TemplateLookTest(unittest.TestCase):
    def test_the_look_reads_on_the_ground_the_template_draws(self):
        dark = {"dk1": "F3F1EA", "lt1": "13262F", "dk2": "F2C14E", "accent1": "1A3340", "accent2": "F2C14E"}
        for name, colors in (("light", {}), ("dark", dark)):
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                look, issues = template_look(company_template(Path(directory) / "company.pptx", colors=colors), {"pages": [COVER]})
                self.assertEqual((issues, look.seeds.paper), ([], (COLORS | colors)["lt1"]))
                self.assertGreaterEqual(contrast_ratio(look.seeds.ink, look.seeds.paper), 7)
                self.assertGreaterEqual(contrast_ratio(look.seeds.accent, look.seeds.paper), 3)

    def test_a_template_widened_without_its_layouts_is_used_and_the_person_told(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "company.pptx"
            narrow = Presentation()
            narrow.slide_width = round(narrow.slide_height * 16 / 9)
            narrow.save(str(path))
            look, issues = template_look(path, {"pages": [COVER]})
        self.assertIsNotNone(look)
        self.assertEqual([issue.kind.code for issue in issues], ["TEMPLATE_SIDE_EMPTY"])
        self.assertIn("right 29%", issues[0].message)


if __name__ == "__main__":
    unittest.main()
