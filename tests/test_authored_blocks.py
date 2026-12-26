from pathlib import Path
import tempfile
import unittest

from doc_fixture import run_office, write_json
from core.office_result import OfficeFailure
from doc.blocks.composition import composed
from doc.blocks.markdown import parse_markdown
from doc.checks.authored import require_sound


SECTIONS = "\n\n## Need\n\nThe roof leaks.\n\n## Work\n\nNew gutters.\n\n## Time\n\nTwo weeks.\n"


def found_in(markdown: str) -> list[str]:
    try:
        issues = require_sound(composed(parse_markdown(markdown)))
    except OfficeFailure as failure:
        issues = failure.issues
    return [issue.kind.code for issue in issues]


class AuthoredBlocksTest(unittest.TestCase):
    def test_a_column_nobody_fills_is_refused_unless_it_is_there_to_write_in(self):
        header = "| Part | Price | Remarks |\n|---|---|---|\n"
        cases = {
            "| Gutter | 40 | |\n| Joint | 6 | |\n": ["TABLE_COLUMN_EMPTY"],
            "| Gutter | 40 | ___ |\n| Joint | 6 | |\n": [],
            "| Gutter | 40 | copper |\n| Joint | 6 | |\n": [],
            "": [],
        }
        for rows, codes in cases.items():
            with self.subTest(rows):
                self.assertEqual(found_in(header + rows), codes)

    def test_a_section_that_says_the_title_block_again_is_refused(self):
        opening = "# Roof repair\n\nTwo gutters need replacing.\n\n**Client:** Sample Hall\n**Period:** May 2027\n\n```figures\nCost | $3,400\n```\n\n"
        cases = {
            "## Summary\n\n**Client:** Sample Hall\n**Total cost:** $3,400\n": ["FACT_REPEATED"],
            "## Summary\n\n| Field | Detail |\n|---|---|\n| Client | Sample Hall |\n| Period | May 2027 |\n": ["FACT_REPEATED"],
            "## Cost\n\n**Labour:** $2,000\n**Cost:** $3,400\n": [],
            "## People\n\n**For:** Sample Hall\n**When:** May 2027\n": ["VALUE_REPEATED"],
            "## People\n\n**Paid by:** Sample Hall\n**Built by:** Sample Hall\n": [],
            "## Cost\n\nThe work costs $3,400 for Sample Hall in May 2027.\n": [],
            "## Cost\n\n```figures\nLabour | $2,000\n```\n": ["FIGURES_BELOW_A_HEADING"],
        }
        for section, codes in cases.items():
            with self.subTest(section):
                self.assertEqual(found_in(opening + section), codes)

    def test_a_list_of_the_large_figures_right_below_them_is_refused_and_a_later_table_may_hold_them(self):
        opening = "# Roof repair\n\nTwo gutters need replacing.\n\n```figures\nCost | $3,400\nLeaks | 12\n```\n\n"
        table = "## Numbers\n\n| Item | Detail |\n|---|---|\n| Cost | $3,400 |\n| Leaks | 12 (two rooms) |\n"
        self.assertEqual(found_in(opening + table), ["FACT_REPEATED"])
        self.assertEqual(found_in(f"{opening}## Need\n\nThe roof leaks.\n\n{table}"), [])

    def test_a_title_block_gives_each_fact_once(self):
        cases = {
            "**Cost:** $3,400\n\n```figures\nTotal | $3,400\n```": ["FACT_REPEATED"],
            "**Client:** Sample Hall\n**Site:** Yard\n**Client:** Sample Hall": ["FACT_REPEATED"],
            "**Written by:** Jordan Example\n**Approved by:** Jordan Example\n\n```figures\nCost | $3,400\n```": [],
            "Two gutters cost $3,400, due 9 May.\n\n```figures\nCost | $3,400\nDue | 9 May\n```": ["FACT_REPEATED"],
            "Two gutters cost $3,400, due 9 May.\n\n**Cost:** $3,400 with tax\n**Due:** 9 May\n**Client:** Sample Hall": ["FACT_REPEATED"],
            "Two gutters cost $3,400.\n\n```figures\nCost | $3,400\nLeaks | 12\n```": [],
            "Two gutters cost $13,400 and took 90 days.\n\n```figures\nCost | $3,400\nDays | 9\n```": [],
        }
        for block, codes in cases.items():
            with self.subTest(block):
                self.assertEqual(found_in(f"# Roof repair\n\n{block}\n\n## Work\n\nNew gutters.\n"), codes)

    def test_a_document_of_several_sections_says_first_what_it_comes_to(self):
        self.assertEqual(found_in(f"# Roof repair\n\n**Client:** Sample Hall{SECTIONS}"), ["OPENING_WITHOUT_LEAD"])
        self.assertEqual(found_in(f"# Roof repair\n\nClient: Sample Hall\nPeriod: May 2027{SECTIONS}"), ["OPENING_WITHOUT_LEAD"])
        self.assertEqual(found_in(f"# Roof repair\n\nReplace two gutters for $3,400.{SECTIONS}"), [])
        self.assertEqual(found_in(f"# Roof repair\n\nWhat we ask: two new gutters.{SECTIONS}"), [])
        self.assertEqual(found_in("# Roof repair\n\n## Need\n\nThe roof leaks.\n"), [])

    def test_nothing_is_written_while_a_refusal_stands_and_an_edit_is_held_to_the_same_rule(self):
        with tempfile.TemporaryDirectory() as directory:
            table = "| Part | Remarks |\n|---|---|\n| Gutter | |\n"
            (Path(directory) / "a.md").write_text(table, encoding="utf-8")
            self.assertEqual([issue["code"] for issue in run_office(["create", "a.docx", "a.md"], directory)["issues"]], ["TABLE_COLUMN_EMPTY"])
            self.assertFalse((Path(directory) / "a.docx").exists())
            (Path(directory) / "a.md").write_text("# Roof\n\nTwo gutters leak.\n", encoding="utf-8")
            run_office(["create", "a.docx", "a.md"], directory)
            write_json(Path(directory) / "operations.json", [{"op": "insert_markdown", "at": "end", "markdown": table}])
            self.assertEqual([issue["code"] for issue in run_office(["apply", "a.docx", "operations.json"], directory)["issues"]], ["TABLE_COLUMN_EMPTY"])


if __name__ == "__main__":
    unittest.main()
