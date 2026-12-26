import json
from pathlib import Path
import unittest


REVIEW_DEFINITION = json.loads((Path(__file__).resolve().parents[1] / "skills" / "office" / "assets" / "deck-kit" / "visual-review.json").read_text(encoding="utf-8"))
QUESTION, FIXER = REVIEW_DEFINITION["question"], REVIEW_DEFINITION["fixer"]["instructions"]
DEFECTS_A_RENDER_SHOWS = {"overlap", "cramped", "unreadable_chart", "poor_image_use"}


class JudgmentChoiceTest(unittest.TestCase):
    def test_a_slide_is_asked_only_about_defects_a_render_shows_plainly(self):
        self.assertEqual(set(QUESTION["options"]), {QUESTION["cleanOption"], *DEFECTS_A_RENDER_SHOWS})
        self.assertTrue(all(meaning.strip() for meaning in QUESTION["options"].values()))

    def test_the_question_pairs_each_check_with_a_rule_against_inventing(self):
        left_alone = QUESTION["instructions"].split("Do not invent defects")[1]
        for judgment in ("taste", "hierarchy", "balance", "composition", "one huge number"):
            self.assertIn(judgment, left_alone)
        self.assertIn("Choose none", left_alone)

    def test_a_pattern_threshold_names_a_defect_and_sits_between_zero_and_one(self):
        for pattern, threshold in REVIEW_DEFINITION["patternThresholds"].items():
            self.assertIn(pattern, DEFECTS_A_RENDER_SHOWS)
            self.assertTrue(0 < threshold < 1)

    def test_the_fixer_only_takes_words_out_and_knows_what_a_refusal_means(self):
        self.assertIn("Only take words out", FIXER)
        self.assertIn("refusedLastTime", FIXER)

    def test_the_review_allows_at_most_two_fix_rounds(self):
        self.assertEqual(REVIEW_DEFINITION["rounds"], 2)


if __name__ == "__main__":
    unittest.main()
