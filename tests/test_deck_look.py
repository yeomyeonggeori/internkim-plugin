import json
from pathlib import Path
import re
import tempfile
import unittest

from composed_deck_fixture import COVER, POINTS, look_text, read_look, write_deck

from deck.deck_look import as_deck_look  # noqa: E402
from deck.check_deck import DeckRequest, check_staged_deck  # noqa: E402
from deck.compose.styles import composer_styles  # noqa: E402
from deck.deck_kit import KIT_PATH  # noqa: E402
from look.charts import SERIES_TONES  # noqa: E402
from look.plain import plain_look  # noqa: E402
from render_fixture import can_render  # noqa: E402


SMALL_DECK = (COVER, POINTS)


class DeckLookTest(unittest.TestCase):
    def test_a_chart_takes_its_series_from_the_order_the_look_gives(self):
        kit = (KIT_PATH / "deck-kit.js").read_text(encoding="utf-8")
        declared = re.search(r"seriesInks = \[([\d, ]+)\]", kit).group(1)
        self.assertEqual([1, *json.loads(f"[{declared}]")], list(range(1, len(SERIES_TONES) + 1)))
        self.assertEqual(composer_styles(as_deck_look(plain_look())).count(f"--series-{len(SERIES_TONES)}:"), 3)

    def test_the_sizes_a_page_may_use_are_the_looks_and_grow_with_its_contrast(self):
        with tempfile.TemporaryDirectory() as directory:
            sizes = {contrast: read_look(write_deck(Path(directory) / contrast, SMALL_DECK, {"contrast": contrast})).slide_sizes for contrast in ("quiet", "loud")}
        self.assertEqual(sizes["quiet"].body, sizes["loud"].body)
        self.assertGreater(sizes["loud"].figure, sizes["quiet"].figure)

    def test_a_deck_with_a_look_that_does_not_read_stops_before_any_page(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(Path(directory), SMALL_DECK)
            (deck / "look.json").write_text(look_text({"contrast": "very"}), encoding="utf-8")
            result = check_staged_deck(DeckRequest(deck)).result
        self.assertEqual({issue.kind.code for issue in result.issues}, {"INVALID_VALUE"}, result.summary)

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_a_deck_without_a_look_and_without_a_host_takes_the_plain_look(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(Path(directory), SMALL_DECK)
            (deck / "look.json").unlink()
            result = check_staged_deck(DeckRequest(deck)).result
        self.assertNotEqual(result.status, "error", result.summary)
        self.assertEqual(result.details["look"]["source"], "plain")


if __name__ == "__main__":
    unittest.main()
