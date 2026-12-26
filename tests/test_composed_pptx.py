from collections import defaultdict
from pathlib import Path
import re
import tempfile
import unittest
import zipfile

from pptx import Presentation

from composed_deck_fixture import ASKS, CHART, COVER, POINTS, TABLE, build_deck, drawn_layout, write_deck
from deck.compose.outline import read_outline  # noqa: E402
from deck.compose.written import texts_in  # noqa: E402
from powerpoint.layout_audit import audit_presentation  # noqa: E402
from render_fixture import can_render


SMALLEST_HUNDREDTHS_OF_A_POINT = 1200
PAGES = (
    COVER,
    POINTS,
    {"title": "한 해 비용은 380만 원 더 듭니다", "table": {"columns": ["항목", "시민회관", "아트홀"], "rows": [["대관료", "960만 원", "1,520만 원"], ["음향", "320만 원", "0만 원"]], "total": ["합계", "1,280만 원", "1,520만 원"], "reading": "대관료는 비싸지만 음향이 들어 있습니다."}, "caveat": "네 차례 공연을 기준으로 했습니다."},
    TABLE,
    {"title": "가을에는 수입이 갈립니다", "chart": {"shows": "change", "unit": "만 원", "labels": ["봄", "여름", "가을"], "series": [{"name": "시민회관", "values": [960, 885, 1058]}, {"name": "아트홀", "values": [930, 885, 930]}], "reading": "봄과 여름은 거의 같고 가을만 128만 원 벌어집니다."}},
    CHART,
    {"title": "아트홀이 먼저 찹니다", "chart": {"shows": "change", "unit": "석", "labels": ["1주", "2주", "3주", "4주", "5주", "6주", "7주", "8주", "9주"], "series": [{"name": "아트홀", "values": [40, 90, 160, 240, 330, 410, 480, 540, 600]}, {"name": "시민회관", "values": [30, 60, 100, 150, 210, 270, 330, 400, 470]}], "reading": "같은 기간에 아트홀 예매가 130석 앞섭니다."}},
    {"title": "객석 열 자리 중 넷이 비었습니다", "figures": [{"value": "약 61%", "label": "평균 점유율", "text": "공연마다 평균 460석이 비었습니다."}, {"value": "1,180석", "label": "대강당 객석"}, {"value": "4회", "label": "정기 공연"}]},
    {"title": "절반이 버스를 탑니다", "chart": {"shows": "share", "unit": "%", "labels": ["버스", "자전거", "승용차"], "series": [{"name": "", "values": ["52", "28", "20"]}], "highlight": "버스", "reading": "버스가 나머지를 더한 것보다 많습니다."}},
    {"title": "이 순서로 진행합니다", "steps": [{"when": "1월", "head": "의결", "text": "이전 여부를 정합니다."}, {"when": "2월", "head": "대관 신청", "text": "토요일을 먼저 잡습니다."}, {"when": "4월", "head": "봄 공연", "text": "첫 공연에서 설문을 받습니다."}]},
    {"title": "예약이 정산까지 이어집니다", "drawing": {"links": [["예약", "대관"], ["대관", "공연"], ["공연", "정산"]], "accent": "공연", "reading": "공연이 끝나면 정산이 바로 시작됩니다."}},
    ASKS,
)


def without_spaces(text: str) -> str:
    return re.sub(r"\s+", "", text)


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class ComposedPptxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            deck_path = write_deck(Path(directory), PAGES)
            cls.envelope = build_deck(deck_path)
            if cls.envelope["status"] == "error":
                raise AssertionError(cls.envelope["summary"])
            cls.layout = drawn_layout(deck_path)
            cls.outline = read_outline(deck_path / "outline.json")[0]
            pptx_path = deck_path / "build" / "deck.pptx"
            presentation = Presentation(str(pptx_path))
            cls.shapes = [[(shape.has_table, shape.has_chart) for shape in slide.shapes] for slide in presentation.slides]
            cls.audit = audit_presentation(presentation, list(enumerate(presentation.slides, start=1)))
            with zipfile.ZipFile(pptx_path) as archive:
                cls.parts = {name: archive.read(name).decode("utf-8") for name in archive.namelist() if re.fullmatch(r"ppt/(slides/slide|charts/chart)\d+\.xml", name)}
                cls.pictures = [name for name in archive.namelist() if name.startswith("ppt/media/")]

    def test_the_smallest_text_of_the_file_is_twelve_points(self):
        sizes = {int(size) for part in self.parts.values() for size in re.findall(r'<a:(?:rPr|defRPr)[^>]*? sz="(\d+)"', part)}
        self.assertGreaterEqual(min(sizes), SMALLEST_HUNDREDTHS_OF_A_POINT)

    def test_every_word_of_the_outline_stands_in_the_file_as_text(self):
        written = without_spaces("".join("".join(re.findall(r"<(?:a:t|c:v)>([^<]*)<", part)) for part in self.parts.values()))
        missing = [text for text in texts_in(self.outline) if not re.search(r"\d", text) and without_spaces(text) not in written]
        self.assertEqual(missing, [])

    def test_tables_charts_and_drawings_are_native_and_nothing_is_a_picture(self):
        for number, page in enumerate(PAGES, start=1):
            shapes = self.shapes[number - 1]
            with self.subTest(page=page["title"]):
                self.assertEqual(any(has_table for has_table, _ in shapes), "table" in page)
                self.assertEqual(any(has_chart for _, has_chart in shapes), "chart" in page)
        self.assertEqual(self.envelope["details"]["pptx"]["textKeptAsPicture"], [])
        self.assertEqual(self.pictures, [])
        self.assertEqual(self.envelope["details"]["pptx"]["connectors"], 3)
        drawn = next(part for name, part in self.parts.items() if "예약" in part and "<p:cxnSp>" in part and "stCxn" in part)
        self.assertEqual((drawn.count("<a:stCxn"), drawn.count("<a:endCxn")), (3, 3))

    def test_the_file_check_finds_nothing_to_move_in_a_composed_deck(self):
        self.assertEqual([issue.message for issue in self.audit.issues], [])

    def test_a_name_that_recurs_keeps_one_color_on_every_page(self):
        colors = defaultdict(set)
        for slide in self.layout["slides"]:
            for chart in slide["charts"]:
                for series, color in zip(chart["series"], chart["colors"]["series"]):
                    if series["name"]:
                        colors[series["name"]].add(color)
        self.assertEqual({name: len(found) for name, found in colors.items()}, {"시민회관": 1, "아트홀": 1})
        self.assertEqual(len(set.union(*colors.values())), 2)


if __name__ == "__main__":
    unittest.main()
