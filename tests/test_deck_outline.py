from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest

from host_fixture import FakeHost
from staged_deck_fixture import look_text
from task_context_fixture import CONTEXT_VARIABLE, write_context_at

from deck.check_deck import check_outline  # noqa: E402
from deck.draft_claims import outline_claims  # noqa: E402
from deck.outline import Outline, OutlineFigure, OutlinePage, outline_issues, outline_page, read_outline  # noqa: E402
from deck.planned_drawing import OutlineDrawing, Position  # noqa: E402


def page(title: str, page_type: str, brief: tuple[str, ...] = ("a fact from the request",), photos: tuple[str, ...] = (), arrangement: str = "one figure leads, its context stands beside it") -> OutlinePage:
    return OutlinePage(title, page_type, brief, photos, arrangement, asks=() if page_type == "closing" else None)


def outline(*pages: OutlinePage, core_hook: str = "Margins fell 40% while volume grew") -> Outline:
    return Outline(core_hook, pages)


def codes(issues) -> list[tuple[str, str | None]]:
    return [(issue.kind.code, issue.location) for issue in issues]


class OutlineContentTest(unittest.TestCase):
    def test_a_complete_outline_passes(self):
        self.assertEqual(outline_issues(outline(page("Cover", "cover"), page("Point", "content"), page("Close", "closing")), set(), 3), [])

    def test_an_unknown_type_or_a_missing_brief_or_core_hook_is_refused(self):
        issues = outline_issues(outline(page("Cover", "cover"), page("Point", "slide", brief=()), core_hook=""), set(), None)
        self.assertEqual(sorted(codes(issues)), sorted([("OUTLINE_INCOMPLETE", "outline"), ("OUTLINE_INCOMPLETE", "outline page 2"), ("OUTLINE_INCOMPLETE", "outline page 2")]))

    def test_every_page_says_how_it_stands(self):
        issues = outline_issues(outline(page("Cover", "cover"), page("Point", "content", arrangement="")), set(), None)
        self.assertEqual(codes(issues), [("OUTLINE_INCOMPLETE", "outline page 2")])

    def test_a_drawing_says_what_it_shows_and_takes_one_form(self):
        stops = (Position("Port", "0"), Position("Lighthouse", "12.5"))
        for drawing, is_sound in {
            OutlineDrawing("A seat", labels=("Backrest", "Knee")): True,
            OutlineDrawing("The way aboard", links=(("Arrive", "Ticket"), ("Ticket", "Board")), accent="Ticket"): True,
            OutlineDrawing("The crossing", positions=stops, unit="km"): True,
            OutlineDrawing("A seat", labels=("Seat",)): False,
            OutlineDrawing("", labels=("Backrest", "Knee")): False,
            OutlineDrawing("The way aboard", labels=("Arrive", "Board"), links=(("Arrive", "Board"),)): False,
            OutlineDrawing("The way aboard", links=(("Arrive", "Arrive"), ("Arrive", "Board"))): False,
            OutlineDrawing("The way aboard", links=(("Arrive", "Board"),), accent="Ticket"): False,
            OutlineDrawing("The crossing", positions=(*stops, Position("Far isle", "far"))): False,
        }.items():
            with self.subTest(drawing=drawing):
                entry = OutlinePage("Point", "content", ("a fact",), (), "a drawing leads", drawing=drawing)
                self.assertEqual(codes(outline_issues(outline(page("Cover", "cover"), entry), set(), None)), [] if is_sound else [("OUTLINE_INCOMPLETE", "outline page 2")])
                self.assertEqual(outline_page(entry.to_json()).drawing, drawing)

    def test_the_closing_page_says_what_it_asks_for(self):
        closing = page("Approve the pilot", "closing")
        for asks, found in ((None, 1), ((), 0), (("Budget of 6 million", "One depot from May"), 0), (("One", "Two", "Three", "Four"), 1), (("Approve the pilot",), 1), (("Approve the two-depot pilot", "Hire one planner"), 1)):
            self.assertEqual(len(outline_issues(outline(page("Cover", "cover"), page("Point", "content"), replace(closing, asks=asks)), set(), None)), found, asks)

    def test_a_share_or_a_price_in_the_title_is_one_of_the_figures(self):
        waiting = OutlineFigure("Waiting", "17", "분")
        for title, figures, found in (("64%가 30분에 몰립니다", (waiting,), 1), ("64%가 30분에 몰립니다", (waiting, OutlineFigure("몰림", "64", "%")), 0), ("5,250 euros to spare", (waiting,), 1), ("480만 원이면 됩니다", (waiting,), 1), ("30분 동안 줄이 깁니다", (waiting,), 0), ("64%가 몰립니다", (), 0)):
            entry = OutlinePage(title, "content", ("a fact",), (), "one figure leads", figures)
            self.assertEqual(len(outline_issues(outline(page("Cover", "cover"), entry), set(), None)), found, title)

    def test_the_lead_figure_is_the_one_the_title_states(self):
        first, third = OutlineFigure("Q1", "412", "만 원", lead=True), OutlineFigure("Q3", "531", "만 원")
        entry = OutlinePage("3분기 매출은 531만 원입니다", "data", ("a fact",), (), "a chart", (first, third))
        self.assertEqual(codes(outline_issues(outline(page("Cover", "cover"), entry), set(), None)), [("FIGURE_INVALID", "outline page 2")])
        self.assertIs(OutlinePage(entry.title, "data", entry.brief, (), "a chart", (replace(first, lead=False), third)).lead, third)

    def test_placeholder_copy_is_refused(self):
        issues = outline_issues(outline(page("Cover", "cover"), page("Growth", "content", brief=("revenue grew XX% TBD",))), set(), None)
        self.assertIn(("PLACEHOLDER_LEFT", "outline page 2"), codes(issues))

    def test_a_photo_the_guide_does_not_list_is_refused(self):
        issues = outline_issues(outline(page("Cover", "cover", photos=("/photos/a.jpg",)), page("Point", "content", photos=("/photos/b.jpg",))), {"/photos/a.jpg"}, None)
        self.assertEqual(codes(issues), [("PHOTO_NOT_LISTED", "outline page 2")])

    def test_the_requested_page_count_is_enforced(self):
        self.assertIn(("SLIDE_COUNT_MISMATCH", "outline"), codes(outline_issues(outline(page("Cover", "cover"), page("Close", "closing")), set(), 5)))

    def test_every_figure_has_a_label_and_one_number_read_with_its_unit(self):
        entry = outline_page({"title": "Results", "type": "data", "brief": ["Pilot results"], "figures": [
            {"label": "Farms", "value": "64 farms"},
            {"label": "Yield", "value": "between 17 and 20%"},
            {"label": "", "value": "11%"},
            {"label": "Farms", "value": "70 farms"},
            {"label": "Grant", "value": "60000 pounds"},
            {"label": "Budget", "value": "2억 4,000만 원"},
            {"label": "Founded", "value": "1998년"},
            {"label": "Stops", "value": "1150 stops"},
            {"label": "Opens", "value": "05:30"},
            {"label": "Ticket", "value": "about 12 euros a head"},
            {"label": "Angle", "value": "90°"},
            {"label": "Rent", "value": "-$2,400.50 a year"},
            {"label": "Riders", "value": "38", "unit": "riders"},
        ]})
        messages = [issue.message for issue in outline_issues(outline(page("Cover", "cover"), entry), set(), None) if issue.kind.code == "FIGURE_INVALID"]
        self.assertEqual(len(messages), 6, messages)
        self.assertEqual([figure.phrase for figure in entry.figures if figure.label in ("Ticket", "Budget", "Angle", "Opens")], ["2억 4,000만 원", "05:30", "about €12 a head", "90°"])
        rent = next(figure for figure in entry.figures if figure.label == "Rent")
        self.assertEqual((rent.number, rent.unit), (-2400.5, "$ a year"))
        for expected in ('"pounds" is written "£" for money or "lb" for weight', '"60000" has no thousands separator', '"between 17 and 20%" is not one number', "no label", '"Farms" twice', "unit given apart"):
            self.assertTrue(any(expected in message for message in messages), (expected, messages))

    def test_figures_are_judged_as_shown_with_their_unit(self):
        self.assertEqual(OutlineFigure("Planning time", "10", "minutes", qualifier="under").shown(), "Planning time under 10 minutes")
        entry = OutlinePage("Results", "data", ("Pilot results",), (), figures=(OutlineFigure("도입 농가", "64", "곳"), OutlineFigure("Q1 2026", "3,100", "paying cafés")))
        sent = [claim for claim in outline_claims(outline(entry)) if claim["at"].endswith("figure")]
        self.assertEqual([claim["text"] for claim in sent], ["도입 농가 64곳", "Q1 2026 3,100 paying cafés"])
        self.assertEqual(sent[0]["path"], "outline.pages[0].figures[0]")
        self.assertEqual(outline_page(entry.to_json()), entry)

    def test_a_deck_that_opens_without_a_cover_is_a_warning(self):
        issues = outline_issues(outline(page("Point", "content"), page("Point", "content"), page("Close", "content")), set(), None)
        self.assertEqual({issue.kind.severity for issue in issues}, {"warning"})


class AnsweringHost:
    def __init__(self, flagged: tuple[str, ...] = ()):
        self.flagged = flagged

    def decide(self, body: dict) -> dict:
        claims = body["state"].get("claims") or {}
        answers = {name: self.claim_answer(claim) for name, claim in claims.items()}
        return {"answers": answers, "modelName": "jev", "usage": {"costUSD": 0.001}}

    def claim_answer(self, claim: dict) -> dict:
        kind = "claim" if claim["text"] in self.flagged else "source"
        return {"type": "choice", "choice": kind, "probabilities": {kind: 0.9}}


OUTLINE = {"core_hook": "Delivery got faster and repeat orders rose", "pages": [
    {"title": "Faster delivery", "type": "cover", "brief": ["Third quarter review"], "photos": [], "arrangement": "one line leads and the rest stands under it"},
    {"title": "Repeat orders rose", "type": "content", "brief": ["Repeat orders rose 12 percent", "A rival cut prices"], "photos": [], "arrangement": "one line leads and the rest stands under it"},
    {"title": "Approve the budget", "type": "closing", "asks": [], "brief": ["Budget of 6 million"], "photos": [], "arrangement": "one line leads and the rest stands under it"},
]}


class OutlineStageTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        (self.directory / "look.json").write_text(look_text(), encoding="utf-8")
        (self.directory / "outline.json").write_text(json.dumps(OUTLINE), encoding="utf-8")
        context = write_context_at(self.directory / "task" / "task-context.json", {"today": "2026-10-05", "request": ["Third quarter review: delivery faster, repeat orders up 12 percent"]})
        previous = os.environ.get(CONTEXT_VARIABLE)
        os.environ[CONTEXT_VARIABLE] = str(context)
        self.addCleanup(lambda: os.environ.pop(CONTEXT_VARIABLE, None) if previous is None else os.environ.__setitem__(CONTEXT_VARIABLE, previous))

    def check(self, host: AnsweringHost):
        with FakeHost(decide=host.decide) as fake:
            result = check_outline(self.directory / "outline.json", None)
        return result, [request for request in fake.requests_to("decide") if "claims" in request["state"]]

    def test_an_outline_that_passes_is_left_as_it_was_written_and_opens_the_first_page(self):
        ready, asked = self.check(AnsweringHost())
        self.assertEqual(ready.status, "ok", ready.summary)
        self.assertEqual(json.loads((self.directory / "outline.json").read_text(encoding="utf-8")), OUTLINE)
        self.assertIn("one line leads and the rest stands under it", ready.summary)
        self.assertEqual(len(asked), 1)

    def test_a_statement_the_judge_flags_is_refused_once_before_any_page_exists(self):
        refused, asked = self.check(AnsweringHost(flagged=("A rival cut prices",)))
        self.assertEqual([(issue.kind.code, issue.location) for issue in refused.issues], [("UNSUPPORTED_CLAIM", "outline page 2")])
        sent = list(asked[0]["state"]["claims"].values())
        self.assertIn({"at": "outline page 2 brief", "text": "A rival cut prices"}, sent)
        self.assertEqual(len(asked), 1)
        self.assertNotEqual(self.check(AnsweringHost(flagged=("A rival cut prices",)))[0].status, "error")


if __name__ == "__main__":
    unittest.main()
