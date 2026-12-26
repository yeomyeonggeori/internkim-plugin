import json
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import ASKS, CHART, COVER, POINTS, TABLE, build_deck, outline_pages, write_deck
from render_fixture import can_render


def blank_arguments(blanked: list[str], replaced: dict[str, str] | None = None) -> list[str]:
    return [argument for path in blanked for argument in ("--blank", path)] + [argument for path, text in (replaced or {}).items() for argument in ("--replace", f"{path}={text}")]


@unittest.skipUnless(can_render(), "the renderer is not available")
class BlankRemakeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = write_deck(Path(temporary.name) / "deck")

    def remake(self, blanked: list[str], replaced: dict[str, str] | None = None) -> dict:
        envelope = build_deck(self.directory, extension="pdf", extra=blank_arguments(blanked, replaced))
        self.assertNotEqual(envelope["status"], "error", envelope["summary"])
        return envelope

    def test_a_blanked_cell_leaves_the_outline_and_the_result_lists_it(self):
        envelope = self.remake(["pages[2].table.rows[1][2]"])
        self.assertEqual(outline_pages(self.directory)[2]["table"]["rows"][1], ["부산", "830건", ""])
        self.assertEqual([blank["label"] for blank in envelope["details"]["blanks"]], ["슬라이드 3 표 > 부산 > 2분기"])

    def test_a_page_whose_body_is_blanked_leaves_the_deck_and_the_pages_after_it_move_up(self):
        self.remake([f"pages[1].points[{place}].{field}" for place in range(3) for field in ("head", "text")])
        self.assertEqual([page["title"] for page in outline_pages(self.directory)], [page["title"] for page in (COVER, TABLE, CHART, ASKS)])

    def test_a_remake_that_would_break_a_forms_rules_still_builds(self):
        self.remake(["pages[1].points[1].head", "pages[1].points[2].head", "pages[3].chart.series[0].values[0]", "pages[3].chart.series[0].values[1]", "pages[3].chart.reading"], {"pages[2].title": "지역별 결과"})
        pages = outline_pages(self.directory)
        self.assertEqual((len(pages[1]["points"]), pages[2]["title"], pages[3]["chart"]["labels"]), (1, "지역별 결과", ["3분기", "4분기"]))

    def test_a_deck_built_again_after_a_remake_keeps_its_blanks(self):
        self.remake(["pages[1].points[1].text"])
        self.remake([])
        snapshot = json.loads((self.directory / "build" / "deck.pdf.source.json").read_text(encoding="utf-8"))
        self.assertEqual([blank["field"] for blank in snapshot["blanks"]], ["pages[1].points[1].text"])
        self.assertEqual(outline_pages(self.directory)[1]["points"][0], POINTS["points"][0])


if __name__ == "__main__":
    unittest.main()
