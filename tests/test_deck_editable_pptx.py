from __future__ import annotations

import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from xml.etree import ElementTree
import zipfile

from composed_deck_fixture import COVER, POINTS, build_deck, draw_pages, read_look, write_deck
from render_fixture import can_render


SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts" / "deck"
sys.path.insert(0, str(SCRIPTS_PATH.parent))

from deck.deck_look import as_deck_look  # noqa: E402
from deck.pptx_export.editable import read_text_layers, write_editable_pptx  # noqa: E402
from deck.pptx_export.text import SlideScale, placed_frame  # noqa: E402
from deck.pptx_export.theme import DeckTheme, deck_theme  # noqa: E402
from look.plain import plain_look  # noqa: E402
from powerpoint.model.line_box import EXACT_BASELINE_SHARE  # noqa: E402
from png_fixture import read_png, write_png  # noqa: E402
from deck.resource_inlining import PAPERLOGY  # noqa: E402
from fonts.truetype import read_truetype_face, sfnt_data  # noqa: E402
from fonts.font_files import mapped_code_points  # noqa: E402
from fonts.registry import SANS_BODY, default_family  # noqa: E402


NAMESPACES = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
PACKAGE_RELATIONSHIPS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
EOT_MAGIC_NUMBER = 0x504C
EMU_PER_PIXEL = 7620
PLAIN_THEME = deck_theme(as_deck_look(plain_look()), "Deck")
DECK_LOOK = {"paper": "#F8FAFC", "ink": "#14213D", "accent": "#2563EB", "support": "#B91C1C", "display": "Paperlogy", "text": "Paperlogy"}
DECK_STYLE = """
section { gap: var(--s1); }
section > * { flex-shrink: 0; }
.card { background: var(--tint); border: 2px solid var(--line); border-radius: 24px; padding: 24px; margin-top: 8px; }
.meter { position: relative; height: 14px; width: 400px; margin-top: 8px; background: var(--surface); }
.meter span { position: absolute; left: 0; top: 0; bottom: 0; width: 60%; background: rgba(37, 99, 235, 0.5); border-radius: 7px; }
.stamp { position: absolute; right: 420px; top: 90px; transform: rotate(-8deg); border: 4px solid var(--support); font-weight: 700; }
.narrow { width: 440px; }
.rail { position: relative; height: 30px; }
.rail::before { content: ""; position: absolute; left: 0; right: 0; top: 10px; height: 4px; background: var(--ink); }
.byline { display: flex; gap: 48px; }
.byline span + span::before { content: ""; display: inline-block; width: 2px; height: 26px; background: var(--support); margin-right: 48px; }
.divider { display: inline-block; width: 3px; height: 24px; background: var(--support); margin: 4px 1.5em; }
"""
DECK_PAGES = [
    '<section><h1>샘플전자 매출은<br>3분기에 18% 늘었습니다</h1><p>박예시 · <em>전략기획팀</em></p>'
    '<div class="byline"><span>신청 기업: 샘플전자</span><span>발표자: 박예시</span></div><p>왼쪽<span class="divider"></span>오른쪽</p></section>',
    '<section><h2>성장은 두 가지에서 나왔습니다</h2>'
    '<ul><li>프리미엄 전환이 <strong>2배</strong> 늘었습니다</li><li>설치가 하루로 줄었습니다</li></ul>'
    '<ol start="3"><li>공공 계약 12건</li><li>자세한 표는 <a href="https://example.com/q3">부록</a>에 있습니다</li></ol>'
    '<div class="card"><span>카드 안의 문장</span></div><div class="meter"><span></span></div>'
    '<p class="narrow">연간 물류비 4.2억원 절감 · 회수 약 4.3년</p><div class="rail"></div></section>',
    '<section><h2>지역별 매출</h2>'
    '<table><tr><th>지역</th><th>3분기</th></tr><tr><td>수도권</td><td class="number">₩25억</td></tr></table>'
    '<div class="stamp">잠정</div></section>',
]
NOTED_PAGES = (COVER | {"notes": "표지 노트"}, POINTS | {"notes": "요점 노트"})


def run_properties(slide_xml: ElementTree.Element) -> list[ElementTree.Element]:
    return slide_xml.findall(".//a:rPr", NAMESPACES) + slide_xml.findall(".//a:endParaRPr", NAMESPACES)


def text_box_texts(slide_xml: ElementTree.Element) -> list[str]:
    return ["".join(text.text or "" for text in shape.iterfind(".//a:t", NAMESPACES)) for shape in slide_xml.iterfind(".//p:sp", NAMESPACES)]


def table_cell_texts(slide_xml: ElementTree.Element) -> list[str]:
    return ["".join(text.text or "" for text in cell.iterfind(".//a:t", NAMESPACES)) for cell in slide_xml.iterfind(".//a:tc", NAMESPACES)]


def without_whitespace(text: str) -> str:
    return re.sub(r"\s+", "", text)


def slide_size(archive: zipfile.ZipFile) -> tuple[int, int]:
    size = ElementTree.fromstring(archive.read("ppt/presentation.xml")).find("p:sldSz", NAMESPACES)
    return int(size.get("cx")), int(size.get("cy"))


def shape_frames(slide_xml: ElementTree.Element) -> list[tuple[int, int, int, int]]:
    frames = []
    for transform in slide_xml.iterfind(".//a:xfrm", NAMESPACES):
        offset, extent = transform.find("a:off", NAMESPACES), transform.find("a:ext", NAMESPACES)
        frames.append((int(offset.get("x")), int(offset.get("y")), int(extent.get("cx")), int(extent.get("cy"))))
    return frames


def shape_tree_kinds(slide_xml: ElementTree.Element) -> list[str]:
    tree = slide_xml.find("p:cSld/p:spTree", NAMESPACES)
    kinds = []
    for child in tree:
        tag = child.tag.rsplit("}", 1)[1]
        if tag == "sp":
            is_text_box = child.find("p:nvSpPr/p:cNvSpPr", NAMESPACES).get("txBox") == "1" or child.find("p:nvSpPr/p:nvPr/p:ph", NAMESPACES) is not None
            tag = "text" if is_text_box else child.find("p:spPr/a:prstGeom", NAMESPACES).get("prst")
        kinds.append(tag)
    return [kind for kind in kinds if kind not in ("nvGrpSpPr", "grpSpPr")]


def preset_shapes(slide_xml: ElementTree.Element, preset: str) -> list[ElementTree.Element]:
    return [shape for shape in slide_xml.iterfind(".//p:spPr", NAMESPACES) if shape.find("a:prstGeom", NAMESPACES).get("prst") == preset]


def solid_color(parent: ElementTree.Element, theme: DeckTheme = PLAIN_THEME) -> tuple[str | None, str | None]:
    color = parent.find("a:solidFill/*", NAMESPACES)
    if color is None:
        return None, None
    alpha = color.find("a:alpha", NAMESPACES)
    written = {name: value for value, name in theme.scheme_names.items()}.get(color.get("val"), color.get("val"))
    return written, None if alpha is None else alpha.get("val")


def shape_center_pixel(shape_properties: ElementTree.Element) -> tuple[int, int]:
    offset, extent = shape_properties.find("a:xfrm/a:off", NAMESPACES), shape_properties.find("a:xfrm/a:ext", NAMESPACES)
    return (int(offset.get("x")) + int(extent.get("cx")) // 2) // EMU_PER_PIXEL, (int(offset.get("y")) + int(extent.get("cy")) // 2) // EMU_PER_PIXEL


def paragraph_lines(slide_xml: ElementTree.Element) -> list[list[str]]:
    paragraphs = []
    for paragraph in slide_xml.iterfind(".//p:txBody/a:p", NAMESPACES):
        lines = [""]
        for child in paragraph:
            tag = child.tag.rsplit("}", 1)[1]
            if tag == "br":
                lines.append("")
            if tag in ("r", "fld"):
                lines[-1] += child.find("a:t", NAMESPACES).text or ""
        paragraphs.append([without_whitespace(line) for line in lines])
    return paragraphs


def notes_text(archive: zipfile.ZipFile, number: int) -> str | None:
    relationships = ElementTree.fromstring(archive.read(f"ppt/slides/_rels/slide{number}.xml.rels"))
    for relationship in relationships.iter(f"{PACKAGE_RELATIONSHIPS}Relationship"):
        if relationship.get("Type").endswith("/notesSlide"):
            notes = ElementTree.fromstring(archive.read("ppt/notesSlides/" + Path(relationship.get("Target")).name))
            return "".join(text.text or "" for text in notes.iterfind(".//a:t", NAMESPACES))
    return None


def layout_run(text: str, **overrides) -> dict:
    run = {"text": text, "fontFamily": "PaperlogyLocal", "fontWeight": 400, "italic": False, "sizePx": 30, "color": "rgb(15, 23, 42)", "opacity": 1, "letterSpacingPx": 0, "underline": False, "strike": False, "baseline": "", "href": None}
    return {**run, **overrides}


def layout_block(runs: list[dict], box: dict, bullet: dict | None = None) -> dict:
    paragraph = {"alignment": "l", "lineHeightPx": 45, "spaceBeforePx": 0, "bullet": bullet, "runs": runs, "lines": [{"widthPx": 200, "sizePx": 30, "text": "".join(run["text"] for run in runs)}]}
    return {"box": box, "insets": {"left": 0, "top": 0, "right": 0, "bottom": 0}, "anchor": "t", "noWrap": False, "keepWords": True, "firstBaselinePx": 36, "paragraphs": [paragraph]}


def write_layers(review_path: Path, blocks: list[dict], shapes: list[dict] | None = None) -> None:
    layers_path = review_path / "pptx-layers"
    layers_path.mkdir(parents=True)
    slide = {"width": 1600, "height": 900, "visibleText": "", "pictureTexts": [], "blocks": blocks, "shapes": shapes or [], "boxesKeptAsPicture": 0}
    (layers_path / "layout.json").write_text(json.dumps({"language": "ko", "slides": [slide]}), encoding="utf-8")
    write_png(layers_path / "background.001.png", 32, 18, [[(255, 255, 255, 255)] * 32 for _ in range(18)])


class EditablePptxPackageTest(unittest.TestCase):
    def write(self, blocks: list[dict]) -> tuple[zipfile.ZipFile, object]:
        directory = Path(self.temporary_directory())
        write_layers(directory / "review", blocks)
        written = write_editable_pptx(read_text_layers(directory / "review", 1), [""], directory / "deck.pptx", PLAIN_THEME)
        archive = zipfile.ZipFile(directory / "deck.pptx")
        self.addCleanup(archive.close)
        return archive, written

    def temporary_directory(self) -> str:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return directory.name

    def test_weights_map_to_their_own_embedded_paperlogy_face(self):
        blocks = [
            layout_block([layout_run("본문 "), layout_run("굵게", fontWeight=700)], {"left": 100, "top": 100, "right": 900, "bottom": 150}),
            layout_block([layout_run("제목", fontWeight=800, sizePx=80)], {"left": 100, "top": 200, "right": 900, "bottom": 300}),
        ]
        archive, written = self.write(blocks)
        slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))
        typefaces = [(properties.find("a:latin", NAMESPACES).get("typeface"), properties.find("a:ea", NAMESPACES).get("typeface")) for properties in run_properties(slide)]
        self.assertEqual(set(typefaces), {("Paperlogy 4 Regular", "Paperlogy 4 Regular"), ("Paperlogy 7 Bold", "Paperlogy 7 Bold"), ("Paperlogy 8 ExtraBold", "Paperlogy 8 ExtraBold")})
        self.assertFalse(any(properties.get("b") == "1" for properties in run_properties(slide)))
        self.assertEqual(written.embedded_typefaces, ("Paperlogy 4 Regular", "Paperlogy 7 Bold", "Paperlogy 8 ExtraBold"))

    def test_a_line_of_any_height_keeps_the_baseline_it_was_drawn_on(self):
        place = {"left": 100, "top": 200, "right": 900, "bottom": 400}
        for line_height, first_baseline in ((213, 172), (45, 36), (36, 31)):
            block = layout_block([layout_run("5월 8일")], place) | {"firstBaselinePx": first_baseline}
            block["paragraphs"][0]["lineHeightPx"] = line_height
            frame, insets = placed_frame(block, SlideScale(1600, 900))
            with self.subTest(line_height):
                self.assertAlmostEqual(frame.top + insets.top + EXACT_BASELINE_SHARE * line_height, place["top"] + first_baseline)

    def test_embedded_fonts_are_listed_related_and_wrapped_as_embedded_open_type(self):
        archive, _ = self.write([layout_block([layout_run("본문")], {"left": 100, "top": 100, "right": 900, "bottom": 150})])
        presentation = ElementTree.fromstring(archive.read("ppt/presentation.xml"))
        self.assertEqual(presentation.get("embedTrueTypeFonts"), "1")
        relationships = {relationship.get("Id"): relationship.get("Target") for relationship in ElementTree.fromstring(archive.read("ppt/_rels/presentation.xml.rels")).iter(f"{PACKAGE_RELATIONSHIPS}Relationship")}
        embedded = presentation.findall("p:embeddedFontLst/p:embeddedFont", NAMESPACES)
        self.assertEqual([font.find("p:font", NAMESPACES).get("typeface") for font in embedded], ["Paperlogy 4 Regular"])
        font_part = "ppt/" + relationships[embedded[0].find("p:regular", NAMESPACES).get(f"{{{NAMESPACES['r']}}}id")]
        font_data = archive.read(font_part)
        eot_size, font_data_size, version = struct.unpack_from("<III", font_data)
        self.assertEqual(eot_size, len(font_data))
        self.assertEqual(version, 0x00020002)
        self.assertEqual(struct.unpack_from("<H", font_data, 34)[0], EOT_MAGIC_NUMBER)
        self.assertEqual(font_data[-font_data_size:], sfnt_data(PAPERLOGY.path(PAPERLOGY.face(400))))
        self.assertIn('Extension="fntdata"', archive.read("[Content_Types].xml").decode())

    def test_text_boxes_never_autofit_and_wrap_inside_the_slide(self):
        archive, _ = self.write([layout_block([layout_run("오른쪽 끝에 닿는 한 줄")], {"left": 1200, "top": 820, "right": 1600, "bottom": 900})])
        slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))
        body = slide.find(".//p:txBody/a:bodyPr", NAMESPACES)
        self.assertEqual(body.get("wrap"), "square")
        self.assertIsNotNone(body.find("a:noAutofit", NAMESPACES))
        width, height = slide_size(archive)
        for left, top, frame_width, frame_height in shape_frames(slide):
            self.assertGreaterEqual(min(left, top), 0)
            self.assertLessEqual(left + frame_width, width)
            self.assertLessEqual(top + frame_height, height)

    def test_an_ordered_list_numbers_from_its_start_and_a_default_start_is_left_implicit(self):
        numbering = {"character": "", "numbering": "arabicPeriod", "color": "rgb(15, 23, 42)", "outside": True, "markerWidthPx": 30}
        blocks = [
            layout_block([layout_run("첫째")], {"left": 100, "top": 100, "right": 900, "bottom": 150}, {**numbering, "startAt": 1}),
            layout_block([layout_run("셋째")], {"left": 100, "top": 200, "right": 900, "bottom": 250}, {**numbering, "startAt": 3}),
        ]
        archive, _ = self.write(blocks)
        numbers = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml")).findall(".//a:buAutoNum", NAMESPACES)
        self.assertEqual([number.get("startAt") for number in numbers], [None, "3"])

    def test_boxes_become_native_shapes_under_the_text_and_a_flat_page_needs_no_picture(self):
        card = {"geometry": "roundRect", "box": {"left": 101, "top": 101, "right": 499, "bottom": 299}, "radiusPx": 23, "fill": {"color": "rgb(255, 255, 255)", "opacity": 1}, "line": {"color": "rgb(203, 213, 225)", "opacity": 1, "widthPx": 2}}
        chip = {"geometry": "round2SameRect", "box": {"left": 120, "top": 240, "right": 220, "bottom": 280}, "radiusPx": 8, "bottomRadiusPx": 0, "fill": {"color": "rgba(37, 99, 235, 0.5)", "opacity": 0.8}, "line": None}
        rule = {"geometry": "line", "from": {"x": 100, "y": 400.5}, "to": {"x": 500, "y": 400.5}, "line": {"color": "rgb(20, 33, 61)", "opacity": 1, "widthPx": 3}}
        directory = Path(self.temporary_directory())
        write_layers(directory / "review", [layout_block([layout_run("카드")], {"left": 130, "top": 130, "right": 400, "bottom": 175})], [card, chip, rule])
        written = write_editable_pptx(read_text_layers(directory / "review", 1), [""], directory / "deck.pptx", PLAIN_THEME)
        with zipfile.ZipFile(directory / "deck.pptx") as archive:
            slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))
        self.assertEqual(written.shape_count, 3)
        self.assertEqual(shape_tree_kinds(slide), ["roundRect", "round2SameRect", "cxnSp", "text"])
        card_properties, = preset_shapes(slide, "roundRect")
        self.assertEqual(card_properties.find("a:prstGeom/a:avLst/a:gd", NAMESPACES).get("fmla"), f"val {round(23 / 198 * 100000)}")
        self.assertEqual(solid_color(card_properties), ("FFFFFF", None))
        self.assertEqual(card_properties.find("a:ln", NAMESPACES).get("w"), str(2 * EMU_PER_PIXEL))
        self.assertEqual(solid_color(card_properties.find("a:ln", NAMESPACES)), ("CBD5E1", None))
        chip_properties, = preset_shapes(slide, "round2SameRect")
        self.assertEqual([guide.get("fmla") for guide in chip_properties.iterfind("a:prstGeom/a:avLst/a:gd", NAMESPACES)], ["val 20000", "val 0"])
        self.assertEqual(solid_color(chip_properties), ("2563EB", "40000"))
        rule_properties, = preset_shapes(slide, "line")
        self.assertEqual(rule_properties.find("a:xfrm/a:ext", NAMESPACES).get("cy"), "0")
        self.assertEqual(rule_properties.find("a:ln", NAMESPACES).get("w"), str(3 * EMU_PER_PIXEL))

    def test_measured_lines_are_written_as_breaks_and_the_box_widens_by_the_measured_slack(self):
        runs = [layout_run("연간 물류비 4.2억원 절감 · 회수 약 "), {"isBreak": True, "text": ""}, layout_run("4.3년")]
        block = layout_block(runs, {"left": 100, "top": 100, "right": 400, "bottom": 190})
        block["paragraphs"][0]["lines"] = [
            {"widthPx": 298, "sizePx": 24, "text": "연간 물류비 4.2억원 절감 · 회수 약"},
            {"widthPx": 50, "sizePx": 24, "text": "4.3년"},
        ]
        archive, _ = self.write([block])
        slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))
        self.assertEqual(paragraph_lines(slide), [["연간물류비4.2억원절감·회수약", "4.3년"]])
        transitions_in_first_line = 4
        expected_width = 298 * 1.01 + transitions_in_first_line * 0.25 * 24
        frame = shape_frames(slide)[-1]
        self.assertEqual(frame[0], 100 * EMU_PER_PIXEL)
        self.assertEqual(frame[2], round(expected_width * EMU_PER_PIXEL))

    def test_a_box_whose_lines_already_fit_with_slack_keeps_its_measured_width(self):
        archive, _ = self.write([layout_block([layout_run("짧은 줄")], {"left": 100, "top": 100, "right": 900, "bottom": 150})])
        frame = shape_frames(ElementTree.fromstring(archive.read("ppt/slides/slide1.xml")))[-1]
        self.assertEqual(frame[2], 800 * EMU_PER_PIXEL)

    def test_an_unknown_family_is_named_as_rendered_and_reported_unembedded(self):
        archive, written = self.write([layout_block([layout_run("Hello", fontFamily="Georgia")], {"left": 100, "top": 100, "right": 900, "bottom": 150})])
        self.assertEqual(written.unembedded_families, ("Georgia",))
        properties = run_properties(ElementTree.fromstring(archive.read("ppt/slides/slide1.xml")))[0]
        self.assertEqual(properties.find("a:latin", NAMESPACES).get("typeface"), "Georgia")
        self.assertEqual(properties.find("a:ea", NAMESPACES).get("typeface"), "Georgia")

    def test_a_character_the_run_font_cannot_draw_is_written_in_the_body_font(self):
        undrawn = next(chr(code_point) for code_point in range(0xAC00, 0xD7A4) if code_point not in mapped_code_points(PAPERLOGY.path(PAPERLOGY.face(700))))
        archive, written = self.write([layout_block([layout_run(f"가{undrawn}나", fontWeight=700)], {"left": 100, "top": 100, "right": 900, "bottom": 150})])
        slide = ElementTree.fromstring(archive.read("ppt/slides/slide1.xml"))
        runs = [(run.find("a:t", NAMESPACES).text, run.find("a:rPr/a:latin", NAMESPACES).get("typeface")) for run in slide.iter(f"{{{NAMESPACES['a']}}}r")]
        self.assertEqual(runs, [("가", "Paperlogy 7 Bold"), (undrawn, "+mn-lt"), ("나", "Paperlogy 7 Bold")])
        self.assertEqual(PLAIN_THEME.minor.latin, default_family(SANS_BODY).name)
        self.assertIn(PLAIN_THEME.minor.latin, written.embedded_typefaces)


class VendoredFontTest(unittest.TestCase):
    def test_each_paperlogy_face_is_the_weight_the_registry_declares(self):
        for face in PAPERLOGY.faces:
            with self.subTest(font=face.file_name):
                truetype = read_truetype_face(PAPERLOGY.path(face))
                self.assertEqual(truetype.weight, face.weight)
                self.assertTrue(truetype.family.startswith("Paperlogy "))
                self.assertTrue(truetype.allows_embedding)


class RenderedEditablePptxTest(unittest.TestCase):
    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_the_pptx_holds_each_slides_visible_text_in_the_deck_font_inside_the_slide(self):
        with tempfile.TemporaryDirectory() as directory:
            deck_path = Path(directory)
            drawn = draw_pages(deck_path, DECK_PAGES, DECK_LOOK, DECK_STYLE)
            theme = deck_theme(read_look(deck_path), "Deck")
            layout = drawn.layout
            with zipfile.ZipFile(drawn.pptx_path) as archive:
                slides = [ElementTree.fromstring(archive.read(f"ppt/slides/slide{number}.xml")) for number in range(1, len(layout["slides"]) + 1)]
                width, height = slide_size(archive)
            backgrounds = [read_png(deck_path / "build" / "review" / "pptx-layers" / f"background.{number:03}.png") for number in range(1, len(slides) + 1)]
        self.assertEqual(drawn.details["textKeptAsPicture"], ["잠정"])
        self.assertEqual(table_cell_texts(slides[2]), ["지역", "3분기", "수도권", "₩25억"])
        self.assertNotIn("수도권", "".join(text_box_texts(slides[2])))
        self.assert_boxes_are_shapes_and_left_the_picture(slides, backgrounds, theme)
        self.assert_inline_rules_keep_their_own_size(slides[0], theme)
        narrow, = [lines for lines in paragraph_lines(slides[1]) if "".join(lines).startswith("연간물류비")]
        self.assertGreater(len(narrow), 1)
        self.assertTrue(any("4.3년" in line for line in narrow), narrow)
        for number, (slide, measured) in enumerate(zip(slides, layout["slides"]), start=1):
            with self.subTest(slide=number):
                visible = without_whitespace(measured["visibleText"])
                for picture_text in measured["pictureTexts"]:
                    visible = visible.replace(without_whitespace(picture_text), "", 1)
                self.assertEqual(sorted(without_whitespace("".join(text_box_texts(slide) + table_cell_texts(slide)))), sorted(visible))
                measured_lines = [[without_whitespace(line["text"]) for line in paragraph["lines"]] for block in measured["blocks"] if not block["cell"] for paragraph in block["paragraphs"]]
                self.assertEqual(paragraph_lines(slide), measured_lines)
                for properties in run_properties(slide):
                    latin, east_asian = (properties.find(f"a:{script}", NAMESPACES).get("typeface") for script in ("latin", "ea"))
                    self.assertRegex(latin, r"^(Paperlogy |\+m[jn]-lt$)")
                    self.assertEqual(latin.replace("-lt", "-ea"), east_asian)
                for left, top, frame_width, frame_height in shape_frames(slide):
                    self.assertTrue(0 <= left and 0 <= top and left + frame_width <= width and top + frame_height <= height)

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_the_pptx_carries_the_notes_each_outline_page_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            deck_path = write_deck(Path(directory), NOTED_PAGES)
            envelope = build_deck(deck_path)
            self.assertNotEqual(envelope["status"], "error", envelope["summary"])
            with zipfile.ZipFile(deck_path / "build" / "deck.pptx") as archive:
                notes = [notes_text(archive, number) for number in range(1, len(NOTED_PAGES) + 1)]
        self.assertEqual(notes, ["표지 노트", "요점 노트"])

    def assert_inline_rules_keep_their_own_size(self, cover: ElementTree.Element, theme: DeckTheme) -> None:
        rules = [shape.find("a:xfrm/a:ext", NAMESPACES) for shape in preset_shapes(cover, "rect") if solid_color(shape, theme) == ("B91C1C", None)]
        sizes = sorted((int(extent.get("cx")), int(extent.get("cy"))) for extent in rules)
        self.assertEqual(sizes, [(2 * EMU_PER_PIXEL, 26 * EMU_PER_PIXEL), (3 * EMU_PER_PIXEL, 24 * EMU_PER_PIXEL)])

    def assert_boxes_are_shapes_and_left_the_picture(self, slides: list[ElementTree.Element], backgrounds: list[dict], theme: DeckTheme) -> None:
        summary, comparison = slides[1], slides[2]
        card, = [shape for shape in preset_shapes(summary, "roundRect") if shape.find("a:ln/a:solidFill", NAMESPACES) is not None]
        self.assertNotEqual(solid_color(card, theme), (None, None))
        self.assertEqual(card.find("a:ln", NAMESPACES).get("w"), str(2 * EMU_PER_PIXEL))
        track, = [shape for shape in preset_shapes(summary, "rect") if solid_color(shape, theme) == (theme.colors["lt2"], None)]
        meter_fill, = [shape for shape in preset_shapes(summary, "roundRect") if solid_color(shape, theme)[0] == "2563EB"]
        self.assertEqual(solid_color(meter_fill, theme), ("2563EB", "50000"))
        kinds = shape_tree_kinds(summary)
        self.assertEqual(kinds.index("text"), len(kinds) - kinds.count("text"))
        shape_order = list(summary.iter())
        self.assertLess(shape_order.index(track), shape_order.index(meter_fill))
        for shape in (card, track, meter_fill):
            x, y = shape_center_pixel(shape)
            self.assertEqual(backgrounds[1]["rows"][y][x][:3], (0xF8, 0xFA, 0xFC))
        rail, = [shape for shape in preset_shapes(summary, "rect") if solid_color(shape, theme) == ("14213D", None)]
        self.assertEqual(rail.find("a:xfrm/a:ext", NAMESPACES).get("cx"), str(1408 * EMU_PER_PIXEL))
        self.assertEqual(rail.find("a:xfrm/a:ext", NAMESPACES).get("cy"), str(4 * EMU_PER_PIXEL))
        stamp_pixels = [pixel for row in backgrounds[2]["rows"] for pixel in row if pixel[3] > 200 and pixel[0] > 150 and pixel[1] < 80 and pixel[2] < 80]
        self.assertTrue(stamp_pixels, "the rotated stamp's border stays in the picture")
        stamp_outlines = [line for line in comparison.iterfind(".//p:spPr/a:ln", NAMESPACES) if solid_color(line, theme)[0] == "B91C1C"]
        self.assertEqual(stamp_outlines, [])


if __name__ == "__main__":
    unittest.main()
