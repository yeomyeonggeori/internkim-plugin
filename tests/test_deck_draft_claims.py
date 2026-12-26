import json
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import run_office, write_deck
from render_fixture import can_render
from host_fixture import FakeHost  # noqa: E402
from task_context_fixture import environment_with_context, write_context_at  # noqa: E402

INVENTED = "Churn fell to 1.2 percent after the pilot."
PAGES = [{"title": "The sample pilot", "lead": "What one season showed"}, {"title": "The pilot held its plan", "points": [{"head": "Every region closed above plan", "text": INVENTED}, {"head": "Costs fell while volume grew", "text": "One route now serves two depots."}]}]
JUDGED = {"path": "pages[1].points[0].text#0", "at": "slide 2 point > Every region closed above plan", "text": INVENTED}


def judging_invented(body: dict) -> dict:
    claims = body["state"].get("claims") or {}
    answers = {key: answer_for(claims.get(key), question) for key, question in body["questions"].items()}
    return {"answers": answers, "modelName": "jev", "usage": {"costUSD": 0.001}}


def answer_for(claim: dict | None, question: dict) -> dict:
    kind = ("claim" if claim["text"] == INVENTED else "source") if claim else next(iter(question["criteria"]))
    return {"type": "choice", "choice": kind, "probabilities": {kind: 0.9}}


def claims_asked(host: FakeHost) -> list[dict]:
    return [request for request in host.requests_to("decide") if "claims" in request["state"]]


@unittest.skipUnless(can_render(), "the renderer is not available")
class DraftClaimsTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name)
        write_deck(self.path, PAGES)
        self.addCleanup(self.directory.cleanup)
        self.context = write_context_at(self.path / "task" / "task-context.json", {"today": "2026-10-04", "request": ["Make a deck about the sample"]})
        self.state = self.context.parent / "office"

    def codes(self, envelope: dict) -> list[str]:
        return [issue["code"] for issue in envelope["issues"]]

    def check(self, environment: dict | None = None) -> dict:
        return run_office(["check", "outline.json"], self.path, environment or environment_with_context(self.context))

    def test_a_check_judges_the_decks_claims_against_the_request_once_per_draft(self):
        with FakeHost(decide=judging_invented) as host:
            first = self.check()
            self.check()
        asked = claims_asked(host)
        self.assertEqual(len(asked), 1)
        texts = [claim["text"] for claim in asked[0]["state"]["claims"].values()]
        self.assertIn(INVENTED, texts)
        self.assertIn("What one season showed", texts)
        self.assertEqual(asked[0]["state"]["request"], "Make a deck about the sample")
        self.assertIn("UNSUPPORTED_CLAIM", self.codes(first))

    def test_a_host_without_a_script_host_judges_nothing(self):
        envelope = self.check()
        self.assertNotIn("UNSUPPORTED_CLAIM", self.codes(envelope))
        self.assertFalse((self.state / "draft-claims.json").exists())

    def test_a_unit_judged_unsupported_is_refused_once_with_its_text(self):
        with FakeHost(decide=judging_invented):
            first = self.check()
            again = self.check()
        refusal = next(issue for issue in first["issues"] if issue["code"] == "UNSUPPORTED_CLAIM")
        self.assertEqual(refusal["severity"], "error")
        self.assertEqual(refusal["location"], "page 2")
        self.assertIn(INVENTED, refusal["message"])
        self.assertNotIn("UNSUPPORTED_CLAIM", self.codes(again))
        self.assertTrue((self.state / "draft-claims-reported.json").exists())

    def test_an_unchanged_statement_is_not_judged_again_and_a_restated_one_is(self):
        with FakeHost(decide=judging_invented) as host:
            self.check()
            restated = [PAGES[0], {**PAGES[1], "points": [{**PAGES[1]["points"][0], "text": "The plan held in all five regions."}, PAGES[1]["points"][1]]}]
            write_deck(self.path, restated)
            envelope = self.check()
        asked = [claim["text"] for claim in claims_asked(host)[1]["state"]["claims"].values()]
        self.assertEqual(asked, ["The plan held in all five regions."])
        self.assertNotIn("UNSUPPORTED_CLAIM", self.codes(envelope))

    def test_a_build_refuses_only_what_the_last_check_judged_and_asks_nothing_new(self):
        self.keep_judged()
        with FakeHost(decide=judging_invented) as host:
            envelope = run_office(["create", "build/deck.pdf", "."], self.path, environment_with_context(self.context))
        self.assertIn("UNSUPPORTED_CLAIM", self.codes(envelope))
        self.assertEqual(host.requests, [])

    def test_a_remake_that_blanks_values_is_not_refused_for_the_claims_it_is_blanking(self):
        self.keep_judged()
        with FakeHost(decide=judging_invented):
            envelope = run_office(["create", "build/deck.pdf", ".", "--blank", JUDGED["path"]], self.path, environment_with_context(self.context))
        self.assertNotIn("UNSUPPORTED_CLAIM", self.codes(envelope))

    def keep_judged(self) -> None:
        self.state.mkdir(parents=True)
        (self.state / "draft-claims.json").write_text(json.dumps({"statements": [], "unsupported": [JUDGED]}), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
