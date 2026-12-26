import json
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import run_office, write_deck
from host_fixture import FakeHost
from judge_fixture import judged_texts, judging
from render_fixture import can_render
from task_context_fixture import environment_with_context, write_context_at

INVENTED = "Churn fell to 1.2 percent after the pilot."
RESTATED = "The plan held in all five regions."


def pages(statement: str) -> list[dict]:
    points = [{"head": "Every region closed above plan", "text": statement}, {"head": "Costs fell while volume grew", "text": "One route now serves two depots."}]
    return [{"title": "The sample pilot", "lead": "What one season showed"}, {"title": "The pilot held its plan", "points": points}]


@unittest.skipUnless(can_render(), "the renderer is not available")
class DraftDoubtsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        write_deck(self.path, pages(INVENTED))
        self.context = write_context_at(self.path / "task" / "task-context.json", {"today": "2026-10-04", "request": ["Make a deck about the sample"]})

    def office(self, *words: str) -> dict:
        return run_office(list(words), self.path, environment_with_context(self.context))

    def test_a_draft_is_doubted_once_and_never_refused_for_it(self):
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            first, again = self.office("check", "outline.json"), self.office("check", "outline.json")
        self.assertIn("What one season showed", judged_texts(host))
        self.assertEqual(judged_texts(host).count(INVENTED), 1)
        self.assertEqual(first["status"], "ok", first)
        self.assertIn(f'slide 2 point > Every region closed above plan: "{INVENTED}". I do not find this', first["details"]["doubts"][1])
        self.assertNotIn("doubts", again["details"])

    def test_only_a_restated_sentence_is_judged_again(self):
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.office("check", "outline.json")
            before = len(judged_texts(host))
            write_deck(self.path, pages(RESTATED))
            self.assertNotIn("doubts", self.office("check", "outline.json")["details"])
        self.assertEqual(judged_texts(host)[before:], [RESTATED])

    def test_a_deck_built_with_a_standing_doubt_is_delivered_and_the_reply_asks_about_it(self):
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.office("check", "outline.json")
            before = len(judged_texts(host))
            built = self.office("create", "build/deck.pptx", ".")
            self.assertEqual(self.office("delivery-check", "build/deck.pdf")["status"], "ok")
        self.assertEqual((built["status"], "doubts" in built["details"], len(judged_texts(host))), ("ok", False, before))
        notes = json.loads((self.path / "build" / "deck.pdf.meta.json").read_text(encoding="utf-8"))["notes"]
        self.assertTrue(any(INVENTED in note for note in notes), notes)

    def test_nothing_is_doubted_without_a_host(self):
        self.assertNotIn("doubts", self.office("check", "outline.json")["details"])


if __name__ == "__main__":
    unittest.main()
