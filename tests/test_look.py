from dataclasses import replace
import json
from pathlib import Path
import random
import tempfile
import unittest

import doc_fixture  # noqa: F401
from core.css_color import contrast_ratio
from look.common_looks import common_look_issues, paper_issues
from look.derive import Look
from look.palette import filled_palette, inverse_palette, print_palette, screen_palette
from look.plain import plain_look
from look.seeds import contrast_problems, read_seeds, seeds_of


HARBOR = {
    "subject": "wet rope, enamel fish crates, harbor lamps before dawn", "signature": "landing weights stand in one ruled column",
    "paper": "#F2EFE6", "ink": "#152230", "accent": "#0B6E8A", "support": "#C77B1E",
    "display": "Paperlogy", "text": "Pretendard", "contrast": "firm", "corner": "square", "grouping": "rule", "density": "regular",
}
READ_ON = {
    "ink": ("paper", "surface", "tint", "support-tint"), "muted": ("paper", "surface"), "accent-text": ("paper", "surface", "tint"),
    "support-text": ("paper", "surface", "support-tint"), "negative": ("paper", "surface", "negative-tint"), "on-accent": ("accent",),
}


def random_seeds(generator):
    color = lambda: f"#{generator.randrange(1 << 24):06X}"
    return {**HARBOR, "paper": color(), "ink": color(), "accent": color(), "support": color()}


class PaletteTest(unittest.TestCase):
    def test_every_text_color_reads_on_every_ground_it_can_stand_on(self):
        generator, tried = random.Random(7), 0
        while tried < 400:
            seeds, problems = seeds_of(random_seeds(generator), "look.json")
            if problems:
                continue
            tried += 1
            screen = screen_palette(seeds)
            for palette in (screen, print_palette(seeds), inverse_palette(screen)):
                for ink, grounds in READ_ON.items():
                    for ground in grounds:
                        self.assertGreaterEqual(contrast_ratio(palette[ink], palette[ground]), 4.5, (ink, ground, palette, seeds))
            filled = filled_palette(screen)
            for ink in ("ink", "muted", "accent-text"):
                self.assertGreaterEqual(contrast_ratio(filled[ink], filled["paper"]), 4.5, (ink, filled))

    def test_a_dark_look_prints_as_its_paper_color_on_white(self):
        seeds, _ = seeds_of({**HARBOR, "paper": "#14172B", "ink": "#F1EFE6", "accent": "#F2A93B"}, "look.json")
        look = Look(seeds)
        self.assertTrue(look.is_dark)
        self.assertEqual((look.print["paper"], look.print["ink"]), ("FFFFFF", "14172B"))

    def test_the_theme_carries_the_palette_an_office_app_restyles(self):
        look = Look(seeds_of(HARBOR, "look.json")[0])
        theme = look.theme_colors(look.print)
        self.assertEqual((theme["lt1"], theme["dk1"], theme["accent1"], theme["accent2"]), ("FFFFFF", "152230", "0B6E8A", "C77B1E"))


class SeedsTest(unittest.TestCase):
    def problems(self, **changes):
        return " ".join(issue.message for issue in seeds_of({**HARBOR, **changes}, "look.json")[1])

    def test_a_look_that_cannot_be_read_or_built_is_refused(self):
        self.assertEqual(self.problems(), "")
        self.assertIn("ink on paper", self.problems(ink="#8A8F98"))
        self.assertIn("accent on paper", self.problems(accent="#EFE3C8"))
        self.assertIn("nearly the same color", self.problems(accent="#152231"))
        self.assertIn("Comic Sans", self.problems(display="Comic Sans"))
        self.assertIn("contrast", self.problems(contrast="shouting"))
        self.assertIn("paper", self.problems(paper="cream"))

    def test_a_vivid_paper_is_refused_and_a_look_of_every_file_is_named(self):
        harbor = seeds_of(HARBOR, "look.json")[0]
        for paper, codes in (("#F2EFE6", []), ("#F6D9A8", []), ("#17352E", []), ("#F6D743", ["PAPER_VIVID"]), ("#E4572E", ["PAPER_VIVID"])):
            self.assertEqual([issue.kind.code for issue in paper_issues(replace(harbor, paper=paper), "look.json")], codes, paper)
        self.assertEqual([issue.kind.code for issue in common_look_issues(replace(harbor, paper="#FFFFFF"), "look.json")], ["LOOK_COMMON"])

    def test_a_font_the_person_asked_for_is_known(self):
        self.assertEqual(seeds_of({**HARBOR, "display": "Sample Sans"}, "look.json", ("Sample Sans",))[1], [])

    def test_a_look_file_reads_back_as_it_was_written(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "look.json")
            path.write_text(json.dumps(HARBOR), encoding="utf-8")
            self.assertEqual(read_seeds(path)[0].to_json(), HARBOR)
            path.write_text("{", encoding="utf-8")
            self.assertIn("is not JSON", read_seeds(path)[1][0].message)

    def test_the_plain_look_reads_and_takes_a_brand_color(self):
        self.assertEqual(contrast_problems(plain_look().seeds, "plain"), [])
        self.assertEqual(plain_look("0B5FFF").seeds.accent, "0B5FFF")
        self.assertGreaterEqual(contrast_ratio(plain_look("FFE100").seeds.accent, "FFFFFF"), 3.0)


if __name__ == "__main__":
    unittest.main()
