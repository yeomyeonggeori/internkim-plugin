import json
from pathlib import Path
import re
import tempfile
import unittest

from composed_deck_fixture import COVER, POINTS, build_deck, check_deck, look_text, read_look, run_office, write_deck
from host_fixture import FakeHost  # noqa: E402
from task_context_fixture import environment_with_context, write_context_at  # noqa: E402

from deck.deck_look import as_deck_look  # noqa: E402
from deck.check_deck import DeckRequest, check_staged_deck  # noqa: E402
from deck.compose.styles import composer_styles  # noqa: E402
from deck.deck_kit import KIT_PATH  # noqa: E402
from look.charts import SERIES_TONES  # noqa: E402
from look.plain import plain_look  # noqa: E402
from render_fixture import can_render  # noqa: E402


SMALL_DECK = (COVER, POINTS)
HEADS = {"title": "사진을 이렇게 찍습니다", "points": [{"head": "물건이 보이게"}, {"head": "문패가 보이게"}, {"head": "사람은 빼고"}, {"head": "차 번호는 빼고"}]}
WORDY = POINTS | {"points": POINTS["points"] + [{"head": "주말에도 갑니다", "text": "토요일 오전 배송을 네 지역에서 먼저 시작합니다."}, {"head": "반품도 같이 받습니다", "text": "기사가 돌아오는 길에 받아 다음 날 창고에 넣습니다."}]}
SMALLEST_POINTS_ON_A_LOOP = 26


class DeckLookTest(unittest.TestCase):
    def test_a_chart_takes_its_series_from_the_order_the_look_gives(self):
        kit = (KIT_PATH / "deck-kit.js").read_text(encoding="utf-8")
        declared = re.search(r"seriesInks = \[([\d, ]+)\]", kit).group(1)
        self.assertEqual([1, *json.loads(f"[{declared}]")], list(range(1, len(SERIES_TONES) + 1)))
        self.assertEqual(composer_styles(as_deck_look(plain_look())).count(f"--series-{len(SERIES_TONES)}:"), 3)

    def test_the_sizes_a_page_may_use_are_the_looks_and_grow_with_its_contrast(self):
        with tempfile.TemporaryDirectory() as directory:
            sizes = {contrast: read_look(write_deck(Path(directory) / contrast, SMALL_DECK, {"contrast": contrast})).slide_sizes for contrast in ("quiet", "loud")}
        self.assertEqual(sizes["quiet"].body, sizes["loud"].body)
        self.assertGreater(sizes["loud"].figure, sizes["quiet"].figure)

    def test_a_deck_with_a_look_that_does_not_read_stops_before_any_page(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(Path(directory), SMALL_DECK)
            (deck / "look.json").write_text(look_text({"contrast": "very"}), encoding="utf-8")
            result = check_staged_deck(DeckRequest(deck)).result
        self.assertEqual({issue.kind.code for issue in result.issues}, {"INVALID_VALUE"}, result.summary)

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_a_deck_without_a_look_and_without_a_host_takes_the_plain_look(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(Path(directory), SMALL_DECK)
            (deck / "look.json").unlink()
            result = check_staged_deck(DeckRequest(deck)).result
        self.assertNotEqual(result.status, "error", result.summary)
        self.assertEqual(result.details["look"]["source"], "plain")


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class DeckOnALoopTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)

    def test_a_deck_read_from_afar_has_no_small_text_and_no_foot_and_runs_by_itself(self):
        built = build_deck(write_deck(self.path, (COVER, HEADS), {"shown": "loop"}))
        deck = run_office(["read", built["outputPath"], "--detail"], self.path)["details"]
        texts = {run["text"]: run["size"]["value"] for slide in deck["slides"] for shape in slide["shapes"] for paragraph in shape.get("paragraphs", []) for run in paragraph["runs"] if run["text"].strip()}
        self.assertGreaterEqual(min(texts.values()), SMALLEST_POINTS_ON_A_LOOP, texts)
        self.assertEqual(set(texts), {COVER["title"], COVER["lead"], COVER["meta"], HEADS["title"], *(point["head"] for point in HEADS["points"])})
        self.assertTrue(deck["loops"])
        self.assertTrue(all(slide["transition"]["advanceAfter"] >= 8 for slide in deck["slides"]))

    def test_what_does_not_fit_from_afar_is_named_as_too_much(self):
        checked = check_deck(write_deck(self.path, (COVER, WORDY), {"shown": "loop"}))
        self.assertEqual([issue["code"] for issue in checked["issues"]], ["PAGE_TOO_FULL"])
        self.assertIn("read from far away", checked["issues"][0]["message"])

    def test_seconds_the_request_gives_move_a_presented_deck_on_without_a_loop(self):
        write_deck(self.path, (COVER, HEADS), {"shown": "room"})
        (self.path / "outline.json").write_text(json.dumps({"seconds": 20, "pages": [COVER, HEADS]}, ensure_ascii=False), encoding="utf-8")
        deck = run_office(["read", build_deck(self.path)["outputPath"]], self.path)["details"]
        self.assertNotIn("loops", deck)
        self.assertEqual([slide["transition"]["advanceAfter"] for slide in deck["slides"]], [20.0, 20.0])


class HowADeckIsShownTest(unittest.TestCase):
    def test_the_request_is_asked_once_and_the_answer_is_kept_with_the_look(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(Path(directory), (COVER, HEADS), {"shown": None})
            context_path = write_context_at(deck / "task" / "task-context.json", {"request": ["로비 화면에 종일 돌릴 두 장"]})
            with FakeHost(decide=lambda body: {"answers": {name: {"choice": "loop"} for name in body["questions"]}}) as host:
                environment = environment_with_context(context_path)
                shown = [check_deck(deck, environment=environment)["details"]["look"]["shown"] for _ in range(2)]
            asked = [body for body in host.requests_to("decide") if "shown" in body["questions"]]
            kept = json.loads((deck / "look.json").read_text(encoding="utf-8"))
        self.assertEqual((shown, len(asked), kept["shown"]), (["loop", "loop"], 1, "loop"))
        self.assertEqual(asked[0]["state"]["request"], ["로비 화면에 종일 돌릴 두 장"])


if __name__ == "__main__":
    unittest.main()
