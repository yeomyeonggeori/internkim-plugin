from itertools import groupby
from pathlib import Path
import re
import tempfile
import unittest

import pdfplumber
from pypdf import PdfReader
import pypdfium2

from doc_fixture import write_json
from look.plain import plain_look
from png_fixture import read_png, write_png
from render_fixture import can_render, png_size
from composed_deck_fixture import run_office


STYLE = """
@page { size: A5 landscape; margin: 0 }
section { padding: 14mm; font-size: 14px; background: #fff; color: #1d2623; display: flex; flex-direction: column; justify-content: space-between }
h1 { font: 700 30px/1.2 "Playfair Display", Georgia, serif; margin: 0 }
p { margin: 0 }
"""
LOOK = {
    "subject": "pine needles, canvas tent, enamel mug", "paper": "#FFFFFF", "ink": "#1D2623", "accent": "#A4502A", "support": "#6B7F4E",
    "display": "Pretendard", "text": "Pretendard", "contrast": "firm", "corner": "square", "grouping": "rule", "density": "regular",
}
FOOTER = "<p>desk@example.com 02-000-0000</p>"
FILLED = f"<h1>봄 숲 캠프</h1><p>4월 10일 토요일 오전 10시, 샘플골 야영장</p>{FOOTER}"


def designed(*pages: str, style: str = "") -> str:
    sections = "".join(f"<section>{page}</section>" for page in pages)
    return f'<!doctype html><html lang="ko"><head><title>안내</title><style>{STYLE}{style}</style></head><body>{sections}</body></html>'


def draw_page(directory: Path, html: str, *flags: str) -> dict:
    (directory / "page.html").write_text(html, encoding="utf-8")
    return run_office(["create", "page.pdf", "page.html", *flags], directory)


def embedded_font_names(path: Path) -> set[str]:
    fonts = [font.get_object() for page in PdfReader(path).pages for font in page["/Resources"]["/Font"].values()]
    return {str(font["/BaseFont"]) for font in fonts}


def codes_by_page(envelope: dict) -> dict[str, set[str]]:
    located: dict[str, set[str]] = {}
    for issue in envelope["issues"]:
        located.setdefault(issue["location"], set()).add(issue["code"])
    return located


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class DesignedPageTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_a_well_made_page_is_drawn_on_its_own_sheet_with_real_text_and_no_issue(self):
        envelope = draw_page(self.directory, designed(FILLED, FILLED, style="section { font-size: 21px } h1 { font-size: 46px }"))
        self.assertEqual((envelope["status"], envelope["issues"]), ("ok", []))
        self.assertEqual([png_size(page) for page in envelope["details"]["pages"]], [(893, 630)] * 2)
        self.assertEqual(envelope["details"]["fonts"], {"Playfair Display": "NanumMyeongjo", "Georgia": "NanumMyeongjo"})
        read = run_office(["read", "page.pdf"], self.directory)
        self.assertEqual(read["details"]["source"], str((self.directory / "page.html").resolve()))
        self.assertIn("4월 10일 토요일 오전 10시", read["details"]["pages"][1]["text"])
        self.assertEqual(run_office(["check", "page.pdf"], self.directory)["issues"], [])
        families = {re.sub(r"^/[A-Z]{6}\+(Pretendard|NanumMyeongjo).*", r"\1", name) for name in embedded_font_names(self.directory / "page.pdf")}
        self.assertEqual(families, {"Pretendard", "NanumMyeongjo"})

    def test_a_line_thinner_than_a_whole_pixel_adds_no_empty_line_to_its_box(self):
        def drawn_with(border: str) -> bytes:
            chips = "".join(f'<span style="border: {border} solid #067a8c; padding: 6px 14px">{text}</span>' for text in ("봄 숲 캠프", "텐트와 침낭"))
            details = draw_page(self.directory, designed(f'<h1>캠프</h1><div style="display: flex; gap: 8px">{chips}</div>{FOOTER}'))["details"]
            return Path(details["pages"][0]).read_bytes()

        self.assertEqual(drawn_with("0.4mm"), drawn_with("1px"))

    def test_each_defect_is_reported_on_the_page_that_has_it(self):
        write_png(self.directory / "small.png", 30, 20, [[(90, 120, 110, 255)] * 30] * 20)
        defects = {
            "OUT_OF_FRAME": f'<h1 style="white-space: nowrap; font-size: 90px">샘플골 야영장 봄 숲 캠프 안내문</h1>{FOOTER}',
            "CONTENT_OVERFLOW": f'<div style="height: 40px; width: 200px; background: #eef; overflow: hidden"><p>{"텐트와 침낭, 네 끼 식사는 저희가 준비합니다. " * 6}</p></div>{FOOTER}',
            "CONTENT_OVERLAP": f'<div style="position: relative"><h1>봄 숲 캠프</h1><p style="position: absolute; top: 8px; left: 20px">토요일 오전 10시</p></div>{FOOTER}',
            "TEXT_TOO_SMALL": f'<h1>봄 숲 캠프</h1><p style="font-size: 9px">{"텐트와 침낭, 네 끼 식사는 저희가 준비합니다. " * 3}</p>{FOOTER}',
            "TEXT_LOW_CONTRAST": f'<h1 style="color: #ddd">봄 숲 캠프</h1>{FOOTER}',
            "TEXT_COVERED": f'<div style="position: relative"><h1>봄 숲 캠프</h1><div style="position: absolute; inset: 0; background: #22483c"></div></div>{FOOTER}',
            "TEXT_AT_EDGE": f'<h1 style="margin: -48px 0 0 -48px">봄 숲 캠프</h1>{FOOTER}',
            "BROKEN_WORD": f'<p style="width: 60px; word-break: break-all">1,240,000원</p>{FOOTER}',
            "TEXT_RUNT": f'<p style="width: 62px; font-size: 20px">봄 숲 캠 프</p>{FOOTER}',
            "ONE_SIDED_ACCENT_BAR": f'<h1>봄 숲 캠프</h1><div style="background: #eef; border-left: 6px solid #0a6; padding: 12px"><p>4월 10일 토요일 오전 10시</p></div>{FOOTER}',
            "LOWER_PART_EMPTY": f"<div>{FILLED}</div>",
            "GLYPH_NOT_COVERED": f"<h1>봄 숲 캠프 \N{EVERGREEN TREE}</h1>{FOOTER}",
            "IMAGE_NOT_FOUND": f'<h1>봄 숲 캠프</h1><img src="missing.png" style="width: 90px; height: 60px">{FOOTER}',
            "IMAGE_LOW_RESOLUTION": f'<h1>봄 숲 캠프</h1><img src="small.png" style="width: 300px; height: 200px">{FOOTER}',
            "IMAGE_DISTORTED": f'<h1>봄 숲 캠프</h1><img src="small.png" style="width: 28px; height: 28px">{FOOTER}',
            "PAINT_WITHOUT_CONTENT": f'<div style="display: flex; gap: 8px"><div style="width: 32px; height: 32px; border-radius: 50%; background: #0a6"></div><h1>봄 숲 캠프</h1></div>{FOOTER}',
            "DRAWING_ORNAMENTAL": f'<h1><svg viewBox="0 0 24 24" width="32" height="32"><path d="M4 12h16" stroke="#0a6"/></svg> 봄 숲 캠프</h1>{FOOTER}',
            "MARGIN_OVERRUN": f'<h1>봄 숲 캠프</h1><div style="background: #eef; margin-bottom: -24px; padding: 16px">{FOOTER}</div>',
            "COLUMNS_DRIFT": f'<h1>봄 숲 캠프</h1><div>{"".join(f'<div style="display: flex; gap: 16px"><p>{when}</p><p>{what}</p></div>' for when, what in (("오전", "텐트 치기"), ("점심을 먹고 나서", "숲길 걷기"), ("오후 네 시", "불 피우기")))}</div>{FOOTER}',
            "PLACEHOLDER_LEFT": f"<h1>{{{{제목}}}}</h1>{FOOTER}",
            "TABLE_COLUMN_EMPTY": f'<h1>봄 숲 캠프</h1><table><tr><th>시간</th><th>하는 일</th><th>비고</th></tr><tr><td>오전</td><td>텐트 치기</td><td></td></tr><tr><td>오후</td><td>숲길 걷기</td><td></td></tr></table>{FOOTER}',
        }
        envelope = draw_page(self.directory, designed(*defects.values(), FILLED))
        found = codes_by_page(envelope)
        for number, code in enumerate(defects, start=1):
            with self.subTest(code=code):
                self.assertIn(code, found.get(f"page {number}", set()))
        self.assertNotIn(f"page {len(defects) + 1}", found)
        self.assertEqual(len(envelope["details"]["pages"]), len(defects) + 1)
        self.assertTrue(all(issue["suggestion"] for issue in envelope["issues"]))

    def test_a_diagram_that_names_its_parts_a_line_to_write_on_and_a_painted_group_are_no_ornament(self):
        diagram = '<svg viewBox="0 0 200 60" width="400" height="120"><path d="M20 40h160" stroke="#0a6" fill="none"/><text x="20" y="30">입구</text><text x="150" y="30">야영장</text></svg>'
        body = f'<h1>봄 숲 캠프</h1>{diagram}<div style="background: #eef; padding: 12px"><p>4월 10일 토요일 오전 10시</p></div><div style="border-bottom: 1px solid #333; height: 28px; width: 240px"></div>{FOOTER}'
        self.assertFalse({"PAINT_WITHOUT_CONTENT", "DRAWING_ORNAMENTAL"} & codes_by_page(draw_page(self.directory, designed(body))).get("page 1", set()))

    def test_a_drawing_keeps_its_proportions_in_a_box_of_any_shape(self):
        boxes = ('style="width: 120px; height: 200px"', 'width="100%" height="60" preserveAspectRatio="none"', 'width="90" height="150"', 'preserveAspectRatio="none" style="width: 300px; height: 50px"')
        for box in boxes:
            with self.subTest(box=box):
                drawing = f'<svg viewBox="0 0 300 100" {box}><rect x="110" y="10" width="80" height="80" fill="#ff0000"/><text x="5" y="50" font-size="14">입구</text><text x="230" y="50" font-size="14">야영장</text></svg>'
                rows = read_png(Path(draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1><div>{drawing}</div>{FOOTER}"))["details"]["pages"][0]))["rows"]
                red = [(across, down) for down, row in enumerate(rows) for across, pixel in enumerate(row) if pixel[:3] == (255, 0, 0)]
                width, height = (max(axis) - min(axis) for axis in zip(*red))
                self.assertLessEqual(abs(width - height), 2)

    def test_the_labels_of_a_drawing_are_held_to_the_size_they_are_drawn_at(self):
        def codes(size: int) -> set[str]:
            drawing = f'<svg viewBox="0 0 600 200" style="width: 300px"><path d="M20 100h560" stroke="#0a6"/><text x="20" y="80" font-size="{size}">입구</text><text x="500" y="80" font-size="{size}">야영장</text></svg>'
            return codes_by_page(draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{drawing}{FOOTER}"))).get("page 1", set())

        self.assertIn("TEXT_TOO_SMALL", codes(16))
        self.assertNotIn("TEXT_TOO_SMALL", codes(24))

    def test_the_labels_of_a_drawing_are_read_in_their_own_color_against_what_lies_behind_them(self):
        def codes(fill: str) -> set[str]:
            drawing = f'<svg viewBox="0 0 600 120" style="width: 600px; color: #ffffff"><rect width="600" height="120" fill="#0f3d2e"/><g fill="{fill}"><text x="20" y="60" font-size="18">입구</text><text x="500" y="60" font-size="18">야영장</text></g></svg>'
            return codes_by_page(draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{drawing}{FOOTER}"))).get("page 1", set())

        for fill, is_faint in (("#1d5c46", True), ("#ffffff", False), ("currentColor", False)):
            with self.subTest(fill=fill):
                self.assertEqual("TEXT_LOW_CONTRAST" in codes(fill), is_faint)

    def test_a_chart_is_drawn_to_scale_from_its_numbers_in_the_size_it_is_given(self):
        lines = "type: column\nlabels: 4월, 5월\nvalues: 100, 200\n"
        page = designed(f'<h1>봄 숲 캠프</h1><pre class="chart" style="width: 100mm; height: 50mm; color: #ff0000">\n{lines}</pre>{FOOTER}')
        envelope = draw_page(self.directory, page)
        self.assertFalse({"TEXT_LOW_CONTRAST", "TEXT_TOO_SMALL", "DRAWING_ORNAMENTAL"} & codes_by_page(envelope).get("page 1", set()))
        rows = read_png(Path(envelope["details"]["pages"][0]))["rows"]
        accent = plain_look("FF0000").screen["accent"]
        painted = [sum(pixel[:3] == tuple(bytes.fromhex(accent)) for pixel in column) for column in zip(*rows)]
        heights = [max(column for column in run) for is_bar, run in groupby(painted, key=bool) if is_bar]
        self.assertEqual(len(heights), 2)
        self.assertAlmostEqual(heights[1] / heights[0], 2, delta=0.05)
        refused = draw_page(self.directory, page.replace("100, 200", "100, 약간"))
        self.assertEqual([issue["code"] for issue in refused["issues"]], ["CHART_BLOCK_INVALID"])

    def test_a_flat_chart_takes_the_height_its_page_has_left_and_no_more(self):
        chart = '<pre class="chart" style="width: 160mm; height: 20mm">type: column\nlabels: 4월, 5월\nvalues: 100, 200\n</pre>'
        text = "<p>텐트와 침낭은 저희가 준비합니다. 여벌 옷과 물병만 챙겨 오세요.</p>"
        found = {}
        for count in (1, 13, 17):
            envelope = draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{chart}{text * count}{FOOTER}"))
            drawing = pypdfium2.PdfDocument(str(self.directory / "page.pdf"))[0]
            bars = [entry.get_bounds() for entry in drawing.get_objects() if entry.type == pypdfium2.raw.FPDF_PAGEOBJ_PATH]
            found[count] = max(top - bottom for left, bottom, right, top in bars if 20 < right - left < 250), codes_by_page(envelope).get("page 1", set())
        self.assertGreater(found[1][0], found[13][0] * 1.2)
        self.assertGreater(found[13][0], found[17][0] * 1.2)
        self.assertEqual([codes & {"OUT_OF_FRAME", "MARGIN_OVERRUN", "CHART_SQUEEZED"} for _, codes in found.values()], [set(), set(), {"CHART_SQUEEZED"}])

    def test_a_look_for_readers_who_see_poorly_asks_for_larger_text(self):
        items = f"<h1>봄 숲 캠프</h1><ul><li>텐트와 침낭</li><li>네 끼 식사</li></ul>{FOOTER}"
        for reading, is_small in (("regular", False), ("large", True)):
            with self.subTest(reading=reading):
                write_json(self.directory / "page.look.json", {**LOOK, "reading": reading})
                self.assertEqual("TEXT_TOO_SMALL" in codes_by_page(draw_page(self.directory, designed(items))).get("page 1", set()), is_small)

    def test_a_column_to_write_in_is_drawn_without_its_mark_and_with_room(self):
        table = "<table><tr><th>날짜</th><th>적는 곳</th></tr><tr><td>4월 10일</td><td>___</td></tr><tr><td>4월 11일</td><td>___</td></tr></table>"
        envelope = draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{table}{FOOTER}"))
        self.assertNotIn("TABLE_COLUMN_EMPTY", codes_by_page(envelope).get("page 1", set()))
        self.assertNotIn("_", PdfReader(self.directory / "page.pdf").pages[0].extract_text())

    def test_the_words_of_a_table_come_before_the_widths_its_cells_ask_for(self):
        lots = (("디지털 피아노 88건반", "페달 포함", "350,000원 ~ 500,000원", "210,000원"), ("테너 색소폰", "눌린 자국 있음, 소리는 정상", "1,250,000원 ~ 1,800,000원", "750,000원"))
        table = "".join(f'<tr><td>{name}</td><td>{state}</td><td class="price">{estimate}</td><td class="price">{start}</td></tr>' for name, state, estimate, start in lots)
        widths = ("54mm", "10mm", "45%", "auto")
        pages = [f'<h1>경매 도록</h1><table style="--price: {width}">{table}</table>{FOOTER}' for width in widths]
        envelope = draw_page(self.directory, designed(*pages, style="table { width: 100%; border-collapse: collapse } td { padding: 8px } .price { white-space: nowrap; width: var(--price) }"))
        found = codes_by_page(envelope)
        for number, width in enumerate(widths, start=1):
            with self.subTest(width=width):
                self.assertFalse({"CONTENT_OVERFLOW", "CONTENT_OVERLAP", "MARGIN_OVERRUN", "OUT_OF_FRAME"} & found.get(f"page {number}", set()))
                drawn = PdfReader(self.directory / "page.pdf").pages[number - 1].extract_text()
                self.assertTrue(all(cell in drawn for lot in lots for cell in lot), drawn)

    def test_a_label_column_keeps_the_width_it_asks_for_while_there_is_room(self):
        self.assertAlmostEqual(self.column_starts('<table style="width: 100%"><tr><td style="width: 40mm; padding: 0">오전</td><td style="padding: 0">숲길</td></tr></table>', "오전", "숲길")[1], 40 * 72 / 25.4, delta=2)

    def test_the_columns_of_a_fixed_table_are_alike_whatever_they_hold(self):
        days = "".join(f'<td style="padding: 0">{day}</td>' for day in ("월", "화", "수 샘플골 어린이 겨울 체험 교실"))
        first, second, third = self.column_starts(f'<table style="width: 100%; table-layout: fixed"><tr>{days}</tr></table>', "월", "화", "수")
        self.assertAlmostEqual(second - first, third - second, delta=1)

    def test_a_table_wider_than_its_page_is_named_with_how_far_it_reaches(self):
        envelope = draw_page(self.directory, designed(f'<h1>봄 숲 캠프</h1><table><tr><td>오전</td><td style="min-width: 180mm">숲길 걷기</td></tr></table>{FOOTER}'))
        messages = [issue["message"] for issue in envelope["issues"] if issue["code"] == "MARGIN_OVERRUN"]
        self.assertRegex(" ".join(messages), r"table .*reaches \d+px into the page's right margin")

    def test_columns_to_write_in_give_way_until_their_table_fits_its_page(self):
        days = "".join(f"<tr><td>{day}</td>{'<td>___</td>' * 6}</tr>" for day in ("4월 10일 토요일", "4월 11일 일요일"))
        heads = "".join(f"<th>{name}</th>" for name in ("날짜", "아침", "점심", "저녁", "산책", "약", "메모"))
        envelope = draw_page(self.directory, designed(f'<h1>봄 숲 캠프</h1><table style="width: 100%"><tr>{heads}</tr>{days}</table>{FOOTER}'))
        self.assertFalse({"MARGIN_OVERRUN", "OUT_OF_FRAME"} & codes_by_page(envelope).get("page 1", set()))

    def test_a_cell_lower_than_its_row_fills_the_row(self):
        table = '<table style="width: 100%"><tr><td>품목</td><td>한 줄<br>두 줄<br>세 줄<br>네 줄</td><td style="height: 11mm">상한가</td></tr></table>'
        words = self.words_drawn(table)
        self.assertAlmostEqual(words["품목"]["top"], words["상한가"]["top"], delta=1)

    def words_drawn(self, table: str) -> dict[str, dict]:
        draw_page(self.directory, designed(f"<h1>안내</h1>{table}{FOOTER}"))
        with pdfplumber.open(self.directory / "page.pdf") as document:
            return {word["text"]: word for word in document.pages[0].extract_words()}

    def column_starts(self, table: str, *words: str) -> list[float]:
        drawn = self.words_drawn(table)
        return [drawn[word]["x0"] - drawn[words[0]]["x0"] for word in words]

    def test_a_mark_to_write_on_is_drawn_as_a_line_and_never_as_letters(self):
        blanks = '<p>전화 <span style="border-bottom: 1px solid">________</span></p><p>___월 ___일</p>'
        draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{blanks}{FOOTER}"))
        drawn = PdfReader(self.directory / "page.pdf").pages[0].extract_text()
        self.assertNotIn("_", drawn)
        self.assertIn("전화", drawn)

    def test_a_page_with_room_says_how_much_larger_its_text_could_be_until_it_is(self):
        def larger(size: int) -> list[str]:
            lines = "".join(f"<p>{line}일째 아침 산책</p>" for line in range(1, 11))
            envelope = draw_page(self.directory, designed(f"<h1>봄 숲 캠프</h1>{lines}{FOOTER}", style=f"p {{ font-size: {size}px; line-height: 1.5 }}"))
            return [issue["message"] for issue in envelope["issues"] if issue["code"] == "TEXT_COULD_BE_LARGER"]

        self.assertIn("instead of 16px (12pt)", larger(16)[0])
        self.assertEqual(larger(52), [])

    def test_a_picture_sized_by_its_width_alone_is_measured_at_its_real_height(self):
        write_png(self.directory / "photo.png", 900, 600, [[(90, 120, 110, 255)] * 900] * 600)
        envelope = draw_page(self.directory, designed(f'<div><h1>봄 숲 캠프</h1><img src="photo.png" style="display: block; max-width: 100%"><p>사진 아래 글</p></div>{FOOTER}'))
        self.assertIn("OUT_OF_FRAME", codes_by_page(envelope)["page 1"])

    def test_css_the_renderer_leaves_out_is_named_with_what_to_write_instead(self):
        style = "@page { margin: 12mm } .two { columns: 2; font-style: italic } .sized { font: 700 12pt/1.4 Inter; box-shadow: 0 2px 8px #0002; cursor: pointer }"
        envelope = draw_page(self.directory, designed(f'<h1>봄 숲 캠프</h1><p class="two">하나 둘</p><p class="sized">셋 넷</p>{FOOTER}', style=style))
        messages = {issue["message"].split(":")[0] for issue in envelope["issues"] if issue["code"] == "CSS_NOT_DRAWN"}
        self.assertEqual(messages, {"@page margin", "columns", "font-style"})
        self.assertEqual(envelope["status"], "warning")

    def test_common_table_and_border_css_the_engine_skips_is_still_drawn(self):
        table = '<table style="width: 100%; border-collapse: collapse"><thead style="background: #ff0000"><tr><th>구성</th></tr></thead><tbody><tr><td>보호자</td></tr></tbody></table>'
        envelope = draw_page(self.directory, designed(f'<h1>봄 숲 캠프</h1>{table}<p style="border-top: 6px dashed #0000ff; padding-top: 8px">절취선</p>{FOOTER}'))
        colors = {pixel[:3] for row in read_png(Path(envelope["details"]["pages"][0]))["rows"] for pixel in row}
        self.assertLessEqual({(255, 0, 0), (0, 0, 255)}, colors)

    def test_a_page_without_sections_or_with_an_unknown_sheet_is_refused_with_the_fix(self):
        for html, code in ((f"<style>{STYLE}</style><h1>안내</h1>", "NO_PAGE_SECTIONS"), (designed(FILLED).replace("A5 landscape", "tabloid"), "PAGE_SIZE_UNKNOWN")):
            with self.subTest(code=code):
                envelope = draw_page(self.directory, html)
                self.assertEqual([issue["code"] for issue in envelope["issues"]], [code])
                self.assertFalse((self.directory / "page.pdf").exists())

    def test_html_inside_a_deck_folder_still_belongs_to_the_deck(self):
        (self.directory / "outline.json").write_text("{}", encoding="utf-8")
        envelope = draw_page(self.directory, designed(FILLED))
        self.assertNotIn("sheet", envelope.get("details") or {})


if __name__ == "__main__":
    unittest.main()
