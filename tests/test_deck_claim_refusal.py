import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from composed_deck_fixture import OFFICE_ENTRY, build_deck, outline_pages, write_deck
from host_fixture import FakeHost
from render_fixture import can_render
from task_context_fixture import environment_with_context, write_context_at

INVENTED = "Open the Incheon depot"
REQUEST = "Make a deck on the third quarter: Q3 revenue 128M against a plan of 140M, regions Seoul 52M, Busan 41M, Daegu 35M; in the fourth quarter we move peak routes to night shifts, review cost per parcel with the board and publish the new route map."
HOLLOW = "Every team pulled together like never before."
INVENTED_PLAN = "Hire 40 drivers"
PLAN_VALUE = "152M"
PAGES = [
    {"title": "The third quarter closed at 128M", "lead": "Three regions, one quarter"},
    {"title": "Revenue stayed under its plan", "lead": HOLLOW, "figures": [{"value": PLAN_VALUE, "label": "planned revenue"}]},
    {"title": "Seoul led the regions", "table": {"columns": ["Region", "Revenue"], "rows": [["Seoul", "52M"], ["Busan", "41M"], ["Daegu", "35M"]]}},
    {"title": "What the fourth quarter holds", "points": [{"head": "Peak routes move to night shifts"}, {"head": "The board reviews cost per parcel"}, {"head": INVENTED}]},
]


def judging_invented(body: dict) -> dict:
    claims = body["state"].get("claims") or {}
    answers = {key: answer_for(claims.get(key), question) for key, question in body["questions"].items()}
    return {"answers": answers, "modelName": "jev", "usage": {"costUSD": 0.001}}


def answer_for(claim: dict | None, question: dict) -> dict:
    if claim is None:
        kind = next(iter(question["criteria"]))
    else:
        kind = "claim" if INVENTED in claim["text"] else "source"
    return {"type": "choice", "choice": kind, "probabilities": {kind: 0.9}}


@unittest.skipUnless(can_render(), "the renderer is not available")
class DeckClaimRefusalTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = write_deck(Path(self.temporary.name), PAGES)
        self.context = write_context_at(self.directory / "task" / "task-context.json", {"today": "2026-10-04", "request": [REQUEST]})
        envelope = build_deck(self.directory, extension="pptx", environment=environment_with_context(self.context))
        self.assertNotEqual(envelope["status"], "error", envelope["summary"])

    def deliver(self, name: str) -> dict:
        with FakeHost(decide=judging_invented):
            completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "delivery-check", f"build/{name}"], capture_output=True, text=True, cwd=self.directory, env=environment_with_context(self.context))
        return json.loads(completed.stdout)

    def metadata(self, name: str) -> dict:
        return json.loads((self.directory / "build" / f"{name}.meta.json").read_text(encoding="utf-8"))

    def heads(self) -> list[str]:
        return [point["head"] for point in outline_pages(self.directory)[3]["points"]]

    def outcome(self, envelope: dict) -> str:
        return envelope["details"]["claimCheck"][0]["outcome"]

    def test_an_unsupported_list_item_refuses_the_deck_and_leaves_the_page_for_the_model_to_rewrite(self):
        envelope = self.deliver("deck.pptx")
        self.assertEqual(self.outcome(envelope), "refused")
        self.assertIn(INVENTED, self.heads())
        metadata = self.metadata("deck.pptx")
        self.assertEqual(metadata["notes"], [])
        self.assertIn("deck.pptx was not delivered", metadata["refusal"])
        self.assertIn("slide 4", metadata["refusal"])
        self.assertIn(INVENTED, metadata["refusal"])

    def test_the_other_format_of_the_same_build_is_refused_too(self):
        self.deliver("deck.pptx")
        self.assertEqual(self.outcome(self.deliver("deck.pdf")), "refused")

    def test_a_deck_delivered_again_still_holding_the_statement_has_it_taken_out(self):
        self.deliver("deck.pptx")
        envelope = self.deliver("deck.pptx")
        self.assertEqual(self.outcome(envelope), "blanked")
        self.assertNotIn(INVENTED, self.heads())
        metadata = self.metadata("deck.pptx")
        self.assertNotIn("refusal", metadata)
        self.assertTrue(any("slide 4" in note for note in metadata["notes"]))

    def test_a_rebuilt_deck_still_holding_the_statement_has_it_taken_out(self):
        self.deliver("deck.pptx")
        self.assertNotEqual(build_deck(self.directory, extension="pptx", environment=environment_with_context(self.context))["status"], "error")
        self.assertEqual(self.outcome(self.deliver("deck.pptx")), "blanked")

    def test_a_presentation_delivered_apart_from_its_build_is_refused_too(self):
        carried = self.directory / "carried"
        carried.mkdir()
        shutil.copyfile(self.directory / "build" / "deck.pptx", carried / "deck.pptx")
        with FakeHost(decide=judging_invented):
            completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "delivery-check", "carried/deck.pptx"], capture_output=True, text=True, cwd=self.directory, env=environment_with_context(self.context))
        envelope = json.loads(completed.stdout)
        self.assertEqual(self.outcome(envelope), "refused")
        self.assertIn(INVENTED, json.loads((carried / "deck.pptx.meta.json").read_text(encoding="utf-8"))["refusal"])


def judging(flagged: dict[str, str]):
    def decide(body: dict) -> dict:
        claims = body["state"].get("claims") or {}
        answers = {}
        for key, question in body["questions"].items():
            claim = claims.get(key)
            kind = next((kind for marker, kind in flagged.items() if claim and marker in claim["text"]), "source" if claim else next(iter(question["criteria"])))
            answers[key] = {"type": "choice", "choice": kind, "probabilities": {kind: 0.9}}
        return {"answers": answers, "modelName": "jev", "usage": {"costUSD": 0.001}}
    return decide


def rewriting_to_nothing(body: dict) -> dict:
    if "checks" in json.dumps(body.get("schema") or {}):
        return {"answer": {"checks": []}, "usage": {"costUSD": 0.0}}
    return {"answer": {"text": ""}, "usage": {"costUSD": 0.0}}


@unittest.skipUnless(can_render(), "the renderer is not available")
class DeckWithdrawalRefusalTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = write_deck(Path(self.temporary.name), PAGES)
        self.context = write_context_at(self.directory / "task" / "task-context.json", {"today": "2026-10-04", "request": [REQUEST]})
        self.build()

    def build(self) -> None:
        envelope = build_deck(self.directory, extension="pptx", environment=environment_with_context(self.context))
        self.assertNotEqual(envelope["status"], "error", envelope["summary"])

    def deliver(self, flagged: dict[str, str]) -> dict:
        with FakeHost(decide=judging(flagged), generate=rewriting_to_nothing):
            completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "delivery-check", "build/deck.pptx"], capture_output=True, text=True, cwd=self.directory, env=environment_with_context(self.context))
        return json.loads(completed.stdout)

    def metadata(self) -> dict:
        return json.loads((self.directory / "build" / "deck.pptx.meta.json").read_text(encoding="utf-8"))

    def titles(self) -> list[str]:
        return [page["title"] for page in outline_pages(self.directory)]

    def rewrite(self, old: str, new: str) -> None:
        path = self.directory / "outline.json"
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        self.build()

    def test_a_statement_the_check_would_take_out_whole_refuses_the_deck(self):
        envelope = self.deliver({HOLLOW: "hollow"})
        self.assertEqual(envelope["details"]["claimCheck"][0]["outcome"], "refused")
        self.assertEqual(outline_pages(self.directory)[1]["lead"], HOLLOW)
        self.assertIn(HOLLOW, self.metadata()["refusal"])

    def test_a_later_build_that_would_lose_a_slide_is_refused_again_and_says_which(self):
        self.deliver({INVENTED: "claim"})
        self.rewrite(INVENTED, INVENTED_PLAN)
        envelope = self.deliver({PLAN_VALUE: "claim", HOLLOW: "claim", INVENTED_PLAN: "claim"})
        self.assertEqual(envelope["details"]["claimCheck"][0]["outcome"], "refused")
        self.assertEqual(len(self.titles()), 4)
        self.assertIn("would lose that slide", self.metadata()["refusal"])

    def test_a_deck_that_keeps_losing_a_slide_is_refused_once_and_then_delivered_with_notes(self):
        self.assertEqual(self.deliver({PLAN_VALUE: "claim", HOLLOW: "claim"})["details"]["claimCheck"][0]["outcome"], "refused")
        self.rewrite("Daegu", "Daegu metro")
        envelope = self.deliver({PLAN_VALUE: "claim", HOLLOW: "claim"})
        self.assertEqual(envelope["details"]["claimCheck"][0]["outcome"], "blanked")
        self.assertEqual(self.titles(), [PAGES[0]["title"], PAGES[2]["title"], PAGES[3]["title"]])
        self.assertIn("the file has 3 slides", " ".join(self.metadata()["notes"]))

    def test_the_same_build_delivered_again_loses_the_slide_and_the_notes_count_what_remains(self):
        self.deliver({INVENTED: "claim"})
        self.rewrite(INVENTED, INVENTED_PLAN)
        self.deliver({PLAN_VALUE: "claim", HOLLOW: "claim", INVENTED_PLAN: "claim"})
        envelope = self.deliver({PLAN_VALUE: "claim", HOLLOW: "claim", INVENTED_PLAN: "claim"})
        self.assertEqual(envelope["details"]["claimCheck"][0]["outcome"], "blanked")
        self.assertEqual(self.titles(), [PAGES[0]["title"], PAGES[2]["title"], PAGES[3]["title"]])
        metadata = self.metadata()
        self.assertEqual(len(metadata["holds"]["slides"]), 3)
        notes = " ".join(metadata["notes"])
        self.assertIn("the file has 3 slides", notes)
        self.assertIn("slide 3 point", notes)
        self.assertNotIn("slide 4", notes)
        self.assertNotIn("slide 2 figure", notes)


if __name__ == "__main__":
    unittest.main()
