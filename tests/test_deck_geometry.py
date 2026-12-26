import json
from pathlib import Path
import sys
import tempfile
import unittest

from png_fixture import write_png

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from deck.review.deck_review import review_deck  # noqa: E402


FIXTURE_SOURCE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>Fixture</title></head><body>
<section><h2>이 슬라이드는 깔끔하게 들어갑니다</h2><p>짧은 본문입니다.</p><aside class="notes">노트 하나</aside></section>
<section><h2>이 슬라이드는 그림이 늘어났습니다</h2><img src="photo.png"><aside class="notes">노트 둘</aside></section>
</body></html>
"""
MEASURED_SLIDES = [
    {"index": 1, "height": 900, "distortedImages": []},
    {"index": 2, "height": 900, "distortedImages": [{"selector": "img", "text": "", "renderedRatio": 4.0, "naturalRatio": 1.0}]},
]


class GeometryReviewTest(unittest.TestCase):
    def test_measured_findings_are_reported_on_their_own_slide_only(self):
        with tempfile.TemporaryDirectory() as directory:
            deck_path = Path(directory)
            (deck_path / "slides.html").write_text(FIXTURE_SOURCE, encoding="utf-8")
            review_path = deck_path / "review"
            review_path.mkdir()
            for number in (1, 2):
                write_png(review_path / f"deck.{number:03d}.png", 32, 18, [[(255, 255, 255, 255)] * 32 for _ in range(18)])
            (review_path / "geometry.json").write_text(json.dumps({"viewport": {"width": 1600, "height": 900}, "slides": MEASURED_SLIDES}), encoding="utf-8")
            result = review_deck(deck_path / "slides.html", "deck", review_path)
        located = {(issue.kind.code, issue.location) for issue in result.issues}
        self.assertIn(("IMAGE_DISTORTED", "slide 2"), located)
        self.assertNotIn(("IMAGE_DISTORTED", "slide 1"), located)


if __name__ == "__main__":
    unittest.main()
