import json
from pathlib import Path
import re
import tempfile
import unittest

from staged_deck_fixture import SCRIPTS_PATH, look_text, write_staged_deck

from deck.check_deck import DeckRequest, check_staged_deck  # noqa: E402
from deck.deck_look import STYLE_NAMES, look_limits, look_rules, read_deck_look  # noqa: E402
from look.charts import SERIES_TONES  # noqa: E402
from look.plain import plain_look  # noqa: E402


LOOK_STYLESHEET = SCRIPTS_PATH.parent / "assets" / "deck-kit" / "look.css"
BUILD_CLASSES = {"unit", "qualifier"}


class DeckLookTest(unittest.TestCase):
    def test_the_classes_the_guide_names_are_the_ones_the_stylesheet_draws(self):
        drawn = set(re.findall(r"\.([a-z][a-z-]*)", re.sub(r"\{[^}]*\}", "", LOOK_STYLESHEET.read_text(encoding="utf-8"))))
        self.assertEqual({name for name in drawn - BUILD_CLASSES if not name.startswith("kit-")}, set(STYLE_NAMES))

    def test_a_chart_takes_its_series_from_the_order_the_look_gives(self):
        kit = (LOOK_STYLESHEET.parent / "deck-kit.js").read_text(encoding="utf-8")
        places = json.loads(re.search(r"seriesInks = (\[[\d, ]+\])", kit).group(1))
        self.assertEqual([1, *places], list(range(1, len(SERIES_TONES) + 1)))
        rules = "".join(look_rules(plain_look()))
        self.assertEqual(rules.count(f"--series-{len(SERIES_TONES)}:"), 3)

    def test_the_sizes_a_page_may_use_are_the_looks_and_grow_with_its_contrast(self):
        with tempfile.TemporaryDirectory() as directory:
            sizes = {}
            for contrast in ("quiet", "loud"):
                Path(directory, "look.json").write_text(look_text({"contrast": contrast}), encoding="utf-8")
                look, issues = read_deck_look(Path(directory))
                self.assertEqual(issues, [])
                sizes[contrast] = look_limits(look)["lookSizes"]
        self.assertEqual(sizes["quiet"]["body"], sizes["loud"]["body"])
        self.assertGreater(sizes["loud"]["figure"], sizes["quiet"]["figure"])

    def test_a_deck_without_a_look_or_with_one_that_does_not_read_stops_before_any_page(self):
        for change, code in ((None, "LOOK_MISSING"), ({"contrast": "very"}, "INVALID_VALUE")):
            with self.subTest(code), tempfile.TemporaryDirectory() as directory:
                deck = write_staged_deck(Path(directory), ["<h1>Cover</h1>", "<h2>Point</h2><p>One line.</p>"])
                Path(deck, "look.json").unlink() if change is None else Path(deck, "look.json").write_text(look_text(change), encoding="utf-8")
                result = check_staged_deck(DeckRequest(deck)).result
                self.assertEqual({issue.kind.code for issue in result.issues}, {code, "STAGE_NOT_READY"}, result.summary)


if __name__ == "__main__":
    unittest.main()
