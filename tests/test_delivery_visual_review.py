from __future__ import annotations

import base64
from dataclasses import replace
import io
import json
import math
from pathlib import Path
import random
import sys
import tempfile
import threading
import unittest

from host_fixture import FakeHost, HostAnswer

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from PIL import Image  # noqa: E402

from delivery import visual_review  # noqa: E402
from delivery.office_deck import OfficeDeck, RebuildError  # noqa: E402
from delivery.review_images import MAXIMUM_IMAGE_BYTES, fit_image  # noqa: E402
from delivery.review_manifest import Manifest, ManifestError, Question, Slide, parse_manifest  # noqa: E402
from delivery.visual_review import MAXIMUM_REFUSAL_CHARACTERS, ReviewLoop, is_improved, rejection_reason, run_review  # noqa: E402

CLEAN_OPTION = "none"
OPTIONS = {CLEAN_OPTION: "clean", "cramped": "packed densely", "unreadable_chart": "chart squashed"}
EVERYTHING_ALLOWED = math.inf


def page(text: str, **fields: object) -> str:
    return json.dumps({"title": "Title", "points": [{"head": "Head", "text": text}]} | fields, ensure_ascii=False)


def sample_manifest(rounds: int, *pages: str, pattern_thresholds: dict | None = None) -> Manifest:
    slides = tuple(Slide(number=index, page=text, state={"theme": "corporate"}) for index, text in enumerate(pages, start=1))
    return Manifest(Question("Which defect?", OPTIONS, CLEAN_OPTION), 0.3, pattern_thresholds or {}, rounds, "Repair the slide.", "", slides)


class FakeDeck:
    def __init__(self, manifest: Manifest):
        self.lock = threading.Lock()
        self.renders: dict[str, bytes] = {}
        self.versions = 0
        self.rebuilds: list[dict] = []
        self.failure = ""
        self.refuses = lambda replacement: False
        self.current = self.rendered(manifest)

    def rendered(self, manifest: Manifest) -> Manifest:
        self.versions += 1
        slides = tuple(replace(slide, image=f"{slide.number}#{self.versions}") for slide in manifest.slides)
        self.renders |= {slide.image: slide.page.encode("utf-8") for slide in slides}
        return replace(manifest, slides=slides)

    def manifest(self) -> Manifest:
        return self.current

    def image(self, path: str) -> bytes:
        return self.renders[path]

    def rebuild(self, replacements: dict[int, str]) -> Manifest:
        with self.lock:
            if self.failure or any(self.refuses(replacement) for replacement in replacements.values()):
                raise RebuildError(self.failure or "the build refused it")
            self.rebuilds.append(dict(replacements))
            slides = tuple(replace(slide, page=replacements.get(slide.number, slide.page)) for slide in self.current.slides)
            self.current = self.rendered(replace(self.current, slides=slides))
            return self.current

    def page_of(self, number: int) -> str:
        return self.current.slides[number - 1].page


def image_text(body: dict) -> str:
    return base64.b64decode(body["images"][0]["data"]).decode("utf-8", errors="replace")


def decider(answer):
    def decide(body: dict) -> dict:
        return {"answers": {"visual_defect": {"type": "choice", "probabilities": answer(image_text(body))}}, "usage": {"costUSD": 0.5}}
    return decide


def bad_is_unreadable(content: str) -> dict:
    return {CLEAN_OPTION: 0.6, "unreadable_chart": 0.35, "cramped": 0.05} if "BAD" in content else {CLEAN_OPTION: 0.95, "cramped": 0.05}


def almost_unreadable(content: str) -> dict:
    return {CLEAN_OPTION: 0.65, "unreadable_chart": 0.27, "cramped": 0.08}


def fixer(rewrite, change: str = "shortened"):
    def generate(body: dict) -> dict:
        return {"answer": {"page": rewrite(json.loads(body["prompt"])["page"]), "change": change}, "usage": {"costUSD": 0.0}}
    return generate


def without_bad(original: str) -> str:
    return original.replace(" BAD", "")


def run_loop(deck: FakeDeck, answer=bad_is_unreadable, rewrite=without_bad, deadline: float = EVERYTHING_ALLOWED) -> tuple[dict, FakeHost, ReviewLoop]:
    with FakeHost(decide=decider(answer), generate=fixer(rewrite)) as host:
        loop = ReviewLoop(deck)
        loop.run(deadline)
    return loop.report(), host, loop


def payload_of(body: dict) -> dict:
    return json.loads(body["prompt"])


class SlideReviewTest(unittest.TestCase):
    def test_a_defect_at_its_threshold_flags_a_slide_even_when_clean_is_likelier(self):
        report, _, loop = run_loop(FakeDeck(sample_manifest(0, page("one BAD"), page("fine"))))
        self.assertEqual(report["leftovers"], [{"number": 1, "findings": ["unreadable_chart"]}])
        self.assertEqual((loop.cost, loop.calls), (1.0, 2))

    def test_a_pattern_threshold_holds_for_its_own_pattern_alone(self):
        for thresholds, expected in (({"unreadable_chart": 0.2}, ["unreadable_chart"]), ({"cramped": 0.05}, ["cramped"])):
            report, _, _ = run_loop(FakeDeck(sample_manifest(0, page("near"), pattern_thresholds=thresholds)), almost_unreadable)
            self.assertEqual([finding["kind"] for finding in report["slides"][0]["findings"]], expected)

    def test_a_measured_defect_flags_a_slide_the_reviewer_called_clean(self):
        manifest = sample_manifest(0, page("fine"))
        measured = replace(manifest, slides=(replace(manifest.slides[0], measured=({"code": "CONTENT_OVERFLOW", "message": "overflows"},)),))
        self.assertEqual(run_loop(FakeDeck(measured))[0]["leftovers"], [{"number": 1, "measured": ["CONTENT_OVERFLOW"]}])

    def test_the_request_carries_the_image_the_facts_and_the_question_as_written(self):
        _, host, _ = run_loop(FakeDeck(sample_manifest(0, page("fine"))))
        request, = host.requests_to("decide")
        self.assertEqual(request["questions"], {"visual_defect": {"type": "choice", "instructions": "Which defect?", "criteria": OPTIONS}})
        self.assertEqual((image_text(request), request["state"]["theme"], request["images"][0]["mediaType"]), (page("fine"), "corporate", "image/png"))


class FixLoopTest(unittest.TestCase):
    def test_the_fixer_sees_the_facts_the_findings_the_page_and_its_image(self):
        _, host, _ = run_loop(FakeDeck(sample_manifest(1, page("one BAD"))))
        request, = host.requests_to("generate")
        payload = payload_of(request)
        self.assertEqual((request["system"], len(request["images"])), ("Repair the slide.", 1))
        self.assertEqual((payload["facts"]["theme"], payload["page"], payload["reviewerFindings"][0]["meaning"]), ("corporate", page("one BAD"), "chart squashed"))

    def test_only_the_page_that_changed_is_reviewed_again(self):
        report, host, _ = run_loop(FakeDeck(sample_manifest(3, page("fine one"), page("two BAD"), page("fine three"))))
        self.assertEqual((len(host.requests_to("decide")), len(host.requests_to("generate"))), (4, 1))
        self.assertEqual((report["leftovers"], report["fixed"], report["textChanged"], report["roundsUsed"]), ([], [{"number": 2, "change": "shortened"}], [2], 1))

    def test_a_fix_that_does_not_help_is_put_back_and_not_tried_again(self):
        original = page("one BAD two")
        deck = FakeDeck(sample_manifest(3, original))
        report, host, _ = run_loop(deck, rewrite=lambda text: text.replace(" two", ""))
        self.assertEqual((len(host.requests_to("generate")), len(deck.rebuilds), deck.page_of(1)), (1, 2, original))
        self.assertEqual((report["givenUp"], report["fixed"], report["textChanged"]), ([1], [], []))

    def test_fixing_stops_at_the_last_round_and_at_the_deadline(self):
        def less_each_time(content: str) -> dict:
            return {CLEAN_OPTION: 0.5, "cramped": 0.4 + 0.01 * content.count("+")}

        for deadline, rounds in ((EVERYTHING_ALLOWED, 2), (-math.inf, 0)):
            deck = FakeDeck(sample_manifest(2, page("start ++++")))
            report, host, _ = run_loop(deck, less_each_time, lambda text: text.replace("+", "", 1), deadline)
            self.assertEqual((report["roundsUsed"], len(host.requests_to("generate"))), (rounds, rounds))
            self.assertEqual([leftover["number"] for leftover in report["leftovers"]], [1])

    def test_a_refused_rewrite_is_tried_again_with_the_refusal_cut_to_a_length_that_reads(self):
        deck = FakeDeck(sample_manifest(2, page("one BAD")))
        deck.failure = "office failed on slide 1 " + "x" * 5000
        report, host, _ = run_loop(deck)
        first, second = map(payload_of, host.requests_to("generate"))
        self.assertNotIn("refusedLastTime", first)
        self.assertTrue(second["refusedLastTime"].startswith("office failed on slide 1"))
        self.assertLessEqual(len(second["refusedLastTime"]), MAXIMUM_REFUSAL_CHARACTERS)
        self.assertEqual(report["givenUp"], [])

    def test_one_refused_rewrite_does_not_cost_the_others(self):
        deck = FakeDeck(sample_manifest(1, page("one BAD"), page("two BAD"), page("three BAD")))
        deck.refuses = lambda replacement: "two" in replacement
        report, _, _ = run_loop(deck)
        self.assertEqual([fixed["number"] for fixed in report["fixed"]], [1, 3])
        self.assertEqual(([leftover["number"] for leftover in report["leftovers"]], deck.page_of(2)), ([2], page("two BAD")))

    def test_a_fix_that_clears_a_measured_defect_stays_when_the_reviewer_sees_it_no_worse(self):
        def assessed(probability: float, *measured: dict) -> visual_review.Assessment:
            return visual_review.Assessment({"cramped": probability}, [{"kind": "cramped", "probability": probability}], measured)

        before = assessed(0.6, {"code": "CONTENT_OVERFLOW"})
        self.assertTrue(is_improved(before, assessed(0.6)))
        self.assertFalse(is_improved(before, assessed(0.7)))


class RepairTest(unittest.TestCase):
    TABLE = {"columns": ["Hall", "Seats"], "rows": [["North", "620"], ["South", "1,180"]], "reading": "North holds half. It is enough."}
    ORIGINAL = page("It opens at nine. Bring a coat.", lead="For the board", table=TABLE)

    def rejected(self, **changes: object) -> bool:
        rewritten = {name: value for name, value in (json.loads(self.ORIGINAL) | changes).items() if value is not None}
        return rejection_reason(self.ORIGINAL, json.dumps(rewritten)) != ""

    def test_a_repair_may_take_words_out(self):
        self.assertFalse(self.rejected(lead=None))
        self.assertFalse(self.rejected(points=[{"head": "Head", "text": "It opens at nine."}]))
        self.assertFalse(self.rejected(points=[{"head": "Head"}]))
        self.assertFalse(self.rejected(table=self.TABLE | {"reading": "North holds half."}))

    def test_a_repair_may_not_add_reword_or_move_words_or_change_what_the_page_shows(self):
        for changes in (
            {}, {"title": "Titl"}, {"caveat": "New"}, {"lead": "For a board"}, {"points": [{"head": "Head", "text": "Bring a coat. It opens at nine."}]},
            {"table": self.TABLE | {"rows": [["North", "620"]]}}, {"chart": {"shows": "change"}}, {"points": None, "steps": [{"head": "Head"}]},
        ):
            with self.subTest(changes=changes):
                self.assertTrue(self.rejected(**changes))
        self.assertTrue(rejection_reason(self.ORIGINAL, "not JSON"))


class ManifestTest(unittest.TestCase):
    VALID = {"question": {"instructions": "q", "options": {"none": "clean", "cramped": "c"}, "cleanOption": "none"}, "threshold": 0.3, "rounds": 3, "fixer": {"instructions": "f"}, "source": "/a", "slides": [{"number": 1, "image": "/a.png", "state": {}, "page": "{}", "measured": []}]}

    def test_a_manifest_is_read_and_a_broken_one_refused(self):
        self.assertEqual(parse_manifest(json.dumps(self.VALID)).slides[0].page, "{}")
        for changes in ({"question": self.VALID["question"] | {"cleanOption": "other"}}, {"threshold": 1}, {"threshold": 0}, {"rounds": -1}, {"patternThresholds": {"unknown": 0.2}}, {"patternThresholds": {"cramped": 2}}):
            with self.subTest(changes=changes), self.assertRaises(ManifestError):
                parse_manifest(json.dumps(self.VALID | changes))
        with self.assertRaises(ManifestError):
            parse_manifest("{")


class ImageTest(unittest.TestCase):
    def encoded(self, picture: Image.Image) -> bytes:
        buffer = io.BytesIO()
        picture.save(buffer, format="PNG")
        return buffer.getvalue()

    def test_an_image_within_the_budget_is_sent_untouched(self):
        original = self.encoded(Image.new("RGB", (1600, 900), (255, 255, 255)))
        fitted = fit_image(original)
        self.assertEqual((fitted.data, fitted.media_type), (original, "image/png"))

    def test_an_image_over_the_budget_is_shrunk_in_its_proportions(self):
        noise = random.Random(1).randbytes(1600 * 900 * 3)
        fitted = fit_image(self.encoded(Image.frombytes("RGB", (1600, 900), noise)))
        self.assertLessEqual(len(fitted.data), MAXIMUM_IMAGE_BYTES)
        with Image.open(io.BytesIO(fitted.data)) as picture:
            self.assertLessEqual(abs(picture.width * 9 - picture.height * 16), 16)

    def test_bytes_that_are_no_image_are_refused_when_too_large_to_send(self):
        with self.assertRaises(ValueError):
            fit_image(b"x" * (MAXIMUM_IMAGE_BYTES + 1))


STAND_IN_OFFICE = '''import json, pathlib, shutil, sys
directory = pathlib.Path(sys.argv[3])
with open(directory / "office-calls.txt", "a", encoding="utf-8") as record:
    record.write(" ".join(sys.argv[1:]) + "\\n")
manifest = json.loads((directory / "manifest.json").read_text())
manifest["slides"][1]["page"] = json.dumps(json.loads((directory / "outline.json").read_text())["pages"][1])
manifest["slides"][1]["image"] = str(directory / "render-3.png")
(directory / "manifest.json").write_text(json.dumps(manifest))
shutil.copyfile(directory / "snapshot.json", sys.argv[2] + ".source.json")
raise SystemExit(int((directory / "exit-code").read_text()))
'''


class OfficeDeckFixture:
    def __init__(self, root: Path, exit_code: int):
        self.directory, self.document, self.entry = root / "deck", root / "documents" / "deck.pptx", root / "office"
        for directory in (self.directory, self.document.parent):
            directory.mkdir()
        self.document.write_bytes(b"deck-bytes")
        self.outline = json.dumps({"pages": [json.loads(page("Cover")), json.loads(page("two BAD"))]})
        self.outline_path.write_text(self.outline, encoding="utf-8")
        for name, content in (("render-1.png", "COVER"), ("render-2.png", "BAD"), ("render-3.png", "GOOD")):
            (self.directory / name).write_text(content, encoding="utf-8")
        slides = [{"number": number, "image": str(self.directory / f"render-{number}.png"), "state": {}, "page": text, "measured": []} for number, text in enumerate((page("Cover"), page("two BAD")), start=1)]
        manifest = {"question": {"instructions": "Which defect?", "options": OPTIONS, "cleanOption": CLEAN_OPTION}, "threshold": 0.3, "rounds": 2, "fixer": {"instructions": "Repair the slide."}, "source": str(self.outline_path), "slides": slides}
        self.snapshot = {"command": "office create", "arguments": [str(self.document), str(self.directory)], "deck": str(self.directory), "visualReview": str(self.directory / "manifest.json")}
        (self.directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (self.directory / "snapshot.json").write_text(json.dumps(self.snapshot), encoding="utf-8")
        (self.directory / "exit-code").write_text(str(exit_code), encoding="utf-8")
        self.entry.write_text(STAND_IN_OFFICE, encoding="utf-8")

    @property
    def outline_path(self) -> Path:
        return self.directory / "outline.json"

    def calls(self) -> list[str]:
        path = self.directory / "office-calls.txt"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def review(self, decide=decider(bad_is_unreadable), generate=fixer(without_bad)) -> visual_review.VisualReview:
        with FakeHost(decide=decide, generate=generate):
            return run_review(OfficeDeck(self.document, self.snapshot, office_entry=self.entry), self.document.name, EVERYTHING_ALLOWED)


class OfficeDeckTest(unittest.TestCase):
    def fixture(self, exit_code: int = 0) -> OfficeDeckFixture:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return OfficeDeckFixture(Path(temporary.name), exit_code)

    def test_a_flagged_page_is_rewritten_in_the_outline_and_the_deck_rebuilt_with_its_recorded_command(self):
        fixture = self.fixture()
        review = fixture.review()
        self.assertEqual(json.loads(fixture.outline_path.read_text(encoding="utf-8"))["pages"], [json.loads(page("Cover")), json.loads(page("two"))])
        self.assertEqual(fixture.calls(), [f"create {fixture.document} {fixture.directory}"])
        self.assertEqual((review.outcome, review.rounds_used, review.fixed), ("fixed", 1, [{"number": 2, "change": "shortened"}]))

    def test_a_clean_deck_is_not_rebuilt(self):
        fixture = self.fixture()
        self.assertEqual(fixture.review(decide=decider(lambda content: {CLEAN_OPTION: 1.0})).outcome, "clean")
        self.assertEqual(fixture.calls(), [])

    def test_a_refused_rebuild_keeps_the_page_flagged_and_restores_the_outline(self):
        fixture = self.fixture(exit_code=1)
        self.assertEqual(fixture.review().outcome, "leftovers")
        self.assertEqual(fixture.outline_path.read_text(encoding="utf-8"), fixture.outline)

    def test_a_page_the_fixer_could_not_repair_is_a_leftover(self):
        def unavailable(body: dict) -> dict:
            raise HostAnswer(502, "language model unavailable")

        self.assertEqual(self.fixture().review(generate=unavailable).leftovers, [{"number": 2, "findings": ["unreadable_chart"]}])

    def test_a_host_without_an_image_model_reviews_nothing(self):
        fixture = self.fixture()
        self.assertEqual(fixture.review(decide=None).outcome, "unavailable")
        self.assertEqual(fixture.calls(), [])


if __name__ == "__main__":
    unittest.main()
