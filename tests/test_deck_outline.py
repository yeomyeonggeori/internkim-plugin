import copy
import json
from pathlib import Path
import tempfile
import unittest

from compose_generated_decks import REPEATED_BY_CHANCE
from generated_outlines import OutlineWriter

from deck.compose.forms import CHART_LABELS, CHART_SERIES, FORMS, TABLE_COLUMNS, TABLE_ROWS, TEXT_LIMITS  # noqa: E402
from deck.compose.outline import OUTLINE_ISSUE_KINDS, checked_outline, count_issues, read_outline  # noqa: E402
from deck.deck_guide import OUTLINE_LINES, form_lines  # noqa: E402


COVER = {"title": "The mill reopens in spring", "lead": "What it costs and who runs it", "meta": "Trust meeting, 4 May"}
CHART = {"shows": "change", "unit": "t", "labels": ["May", "June", "July"], "series": [{"name": "Flour", "values": [4, 6, 9]}], "highlight": "July", "reading": "Milling doubles by July."}
TABLE = {"columns": ["Item", "Cost"], "rows": [["Roof", "£900"], ["Stones", "£400"]], "total": ["All", "£1,300"], "mark": "Roof"}
POINTS = [{"head": "The roof is sound", "text": "A surveyor signed it off in March."}, {"head": "The stones are dressed", "text": "They grind for a year before the next dressing."}]
FIGURES = [{"value": "9 t", "label": "flour in July"}, {"value": "£1,300", "label": "spent on repairs"}]

REFUSED = {
    "PAGE_HAS_TWO_BODIES": {"points": POINTS, "figures": FIGURES},
    "FORM_COUNT": {"points": POINTS[:1]},
    "TEXT_TOO_LONG": {"points": [POINTS[0] | {"text": "The roof keeps the rain out. " * 8}, POINTS[1]]},
    "FIGURE_INVALID": {"figures": [{"value": "Riverside", "label": "where it stands"}, FIGURES[0]]},
    "TABLE_INVALID": {"table": TABLE | {"choice": "Item"}},
    "CHART_INVALID": {"chart": CHART | {"series": [{"name": "Flour", "values": [4, 6]}]}},
    "CHART_WITHOUT_READING": {"chart": {name: value for name, value in CHART.items() if name != "reading"}},
    "DRAWING_INVALID": {"drawing": {"links": [["Weir", "Weir"]]}},
    "SAID_TWICE": {"points": POINTS, "lead": "The page"},
    "PHOTO_NOT_LISTED": {"points": POINTS, "photo": "/photos/mill.jpg"},
    "PHOTO_NOT_PLACED": {"table": TABLE, "photo": "/photos/listed.jpg"},
    "SPACE_NOT_PLACED": {"table": TABLE, "space": "QR code"},
    "PLACEHOLDER_LEFT": {"points": [POINTS[0], POINTS[1] | {"text": "TBD by the trust."}]},
}
ACCEPTED = {
    "a figure with a text beside one without": {"figures": [FIGURES[0] | {"text": "Bread for the village school all year."}, FIGURES[1]]},
    "steps of which one has no date yet": {"steps": [{"when": "Monday", "head": "Open the weir"}, {"when": "Friday", "head": "Set the stones"}, {"head": "Bag the flour"}]},
    "a point without a text beside others": {"points": [*POINTS, {"head": "Tea is free"}]},
    "a space beside asks": {"asks": [{"head": "Send the form by Friday"}], "space": "QR code"},
    "steps without a time": {"steps": [{"head": "Open the weir"}, {"head": "Set the stones"}, {"head": "Bag the flour"}]},
    "a recommended column": {"table": {"columns": ["Point", "Water", "Motor"], "rows": [["Noise", "Low", "High"], ["Cost", "£900", "£400"]], "choice": "Water"}},
    "points without texts": {"points": [{"head": "Flour"}, {"head": "Bread"}]},
    "one figure": {"figures": FIGURES[:1]},
    "a value that also stands in its text": {"figures": [{"value": "9 t", "label": "flour in July", "text": "9 t is a year's bread for the village school."}]},
    "steps of one name": {"steps": [{"when": day, "head": "Milling"} for day in ("Monday", "Tuesday", "Friday")]},
    "a table of recurring cells": {"table": {"columns": ["Item", "2025", "2026"], "rows": [["Roof", "0", "0"], ["Stones", "0", "0"]]}},
    "a chart": {"chart": CHART},
    "a table": {"table": TABLE},
    "links": {"drawing": {"links": [["Weir", "Wheel"], ["Wheel", "Stones"]], "accent": "Wheel"}},
    "places": {"drawing": {"positions": [{"label": "Weir", "at": 0}, {"label": "Mill", "at": "1.4"}], "unit": "km"}},
    "words alone": {"lead": "The trust votes on Friday."},
    "a photo beside points": {"points": POINTS, "photo": "/photos/listed.jpg"},
}


def codes(page: dict) -> list[str]:
    _, issues = checked_outline({"pages": [COVER, {"title": "The page"} | page]}, {"/photos/listed.jpg"})
    return [issue.kind.code for issue in issues]


def read(document: object) -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory, "outline.json")
        path.write_text(json.dumps(document), encoding="utf-8")
        found, issues = read_outline(path)
        assert (found is None) == bool(issues)
        return [issue.kind.code for issue in issues]


class OutlineTest(unittest.TestCase):
    def test_each_refusal_has_a_page_that_earns_it_alone(self):
        for code, page in REFUSED.items():
            with self.subTest(code):
                self.assertEqual(codes(page), [code])

    def test_every_refusal_the_guide_lists_is_covered(self):
        self.assertLessEqual({kind.code for kind in OUTLINE_ISSUE_KINDS} - {"OUTLINE_INVALID"}, set(REFUSED))

    def test_what_a_form_can_hold_is_accepted(self):
        for name, page in ACCEPTED.items():
            with self.subTest(name):
                self.assertEqual(codes(page), [])

    def test_any_outline_within_the_limits_is_accepted(self):
        for seed in range(40):
            with self.subTest(seed):
                document = OutlineWriter(seed).outline()
                self.assertEqual(read(document), [])
                _, issues = checked_outline(document, set())
                self.assertEqual([issue.message for issue in issues if issue.kind.code not in REPEATED_BY_CHANCE], [])

    def test_a_row_of_another_length_is_refused(self):
        self.assertEqual(codes({"table": TABLE | {"rows": [["Roof", "£900"], ["Stones"]]}}), ["TABLE_INVALID"])

    def test_a_table_whose_row_names_have_no_head_gets_an_empty_one(self):
        table = {"columns": ["Water", "Motor"], "rows": [["Noise", "Low", "High"], ["Cost", "£900", "£400"]], "choice": "Water"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "outline.json")
            path.write_text(json.dumps({"pages": [COVER, {"title": "Water costs more", "table": table}]}), encoding="utf-8")
            document, _ = read_outline(path)
        self.assertEqual(document["pages"][1]["table"]["columns"], ["", "Water", "Motor"])
        self.assertEqual(checked_outline(document, set())[1], [])

    def test_a_refused_choice_says_what_a_choice_is(self):
        _, issues = checked_outline({"pages": [COVER, {"title": "The page"} | REFUSED["TABLE_INVALID"]]}, set())
        self.assertIn("choice is the column the deck recommends, one of Cost", issues[0].message)

    def test_a_document_of_another_shape_names_the_field(self):
        self.assertEqual(read({"pages": []}), ["MISSING_FIELD"])
        self.assertEqual(read({"pages": [COVER | {"brief": ["a line"]}]}), ["UNKNOWN_FIELD"])
        self.assertEqual(read({"pages": [COVER, {"title": "Costs", "chart": copy.deepcopy(CHART) | {"shows": "pie"}}]}), ["INVALID_VALUE"])

    def test_the_page_count_the_person_asked_for_is_held(self):
        outline, _ = checked_outline({"pages": [COVER]}, set())
        self.assertEqual([issue.kind.code for issue in count_issues(outline, {1: 1}, 3)], ["SLIDE_COUNT_MISMATCH"])
        self.assertEqual(count_issues(outline, {1: 1}, 1), [])

    def test_the_guide_prints_the_limits_the_check_holds(self):
        guide = "\n".join([*OUTLINE_LINES, *form_lines()])
        for name in ("title", "head", "text", "label", "cell", "reading"):
            self.assertRegex(guide, rf"\b{TEXT_LIMITS[name].latin}\b.*\b{TEXT_LIMITS[name].korean}\b")
        for count in (*(form.count for form in FORMS.values() if form.count), TABLE_COLUMNS, TABLE_ROWS, CHART_LABELS, CHART_SERIES):
            self.assertIn(str(count), guide)


if __name__ == "__main__":
    unittest.main()
