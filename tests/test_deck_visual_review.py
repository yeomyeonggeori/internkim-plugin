import json
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import COVER, POINTS, TABLE, build_deck, outline_pages, write_deck
from host_fixture import FakeHost
from render_fixture import can_render
from task_context_fixture import environment_with_context, write_context_at


def clean_answers(body: dict) -> dict:
    claims = body["state"].get("claims") or {}
    choices = {name: "source" if name in claims else "none" for name in body["questions"]}
    return {"answers": {name: {"type": "choice", "choice": choice, "probabilities": {choice: 1.0}} for name, choice in choices.items()}, "modelName": "fake", "usage": {"costUSD": 0.0}}


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class VisualReviewManifestTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = write_deck(Path(temporary.name), (COVER, POINTS, TABLE))
        self.context = write_context_at(self.directory / "task" / "task-context.json", {"requester": {"name": "이샘플", "email": "sample@example.com"}, "today": "2026-10-04"})

    def snapshot(self) -> dict:
        return json.loads((self.directory / "build" / "deck.pptx.source.json").read_text(encoding="utf-8"))

    def test_a_build_without_a_script_host_writes_no_visual_review(self):
        envelope = build_deck(self.directory, environment=environment_with_context(self.context))
        self.assertIn(envelope["status"], ("ok", "warning"), envelope["summary"])
        self.assertNotIn("visualReview", envelope["details"])
        self.assertNotIn("visualReview", self.snapshot())
        self.assertFalse((self.directory / "build" / "review" / "visual-review.json").exists())

    def test_each_slide_of_the_visual_review_carries_its_outline_entry_and_its_picture(self):
        with FakeHost(decide=clean_answers):
            envelope = build_deck(self.directory, environment=environment_with_context(self.context))
        review = json.loads(Path(self.snapshot()["visualReview"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["details"]["visualReview"]["outcome"], "clean", envelope["details"]["visualReview"])
        self.assertEqual([json.loads(slide["page"]) for slide in review["slides"]], outline_pages(self.directory))
        self.assertTrue(all(Path(slide["image"]).is_file() for slide in review["slides"]))
        self.assertEqual(Path(review["source"]).name, "outline.json")


if __name__ == "__main__":
    unittest.main()
