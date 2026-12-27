import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from drawn_pdf_fixture import FULL_BLEED, OFF_THE_BOTTOM, OFF_THE_RIGHT, ON_THE_PAGE, OVER_ANOTHER, write_pdf
from host_fixture import FakeHost, HostAnswer
from PIL import Image
from task_context_fixture import environment_with_context, write_task_context

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
OFFICE_ENTRY = SCRIPTS_PATH / "office"
sys.path.insert(0, str(SCRIPTS_PATH))

from delivery.page_gate import DEFECT_REFUSALS_MAXIMUM, LOOKS_MAXIMUM  # noqa: E402
from delivery.page_findings import CORRECTION, KINDS, WORSE, quoted_at  # noqa: E402
from pdf.covered_text import covered_texts  # noqa: E402
from pdf.off_page import off_page_objects  # noqa: E402
from pdf.place import Place  # noqa: E402

SURE = 0.95
AT_THE_FIRST_LINE = {"left": 0.1, "right": 0.4, "top": 0.46, "bottom": 0.51}
TITLE, SMALL_TITLE = "BT /F1 30 Tf 40 340 Td (Heat sheet) Tj ET ", "BT /F1 10 Tf 40 340 Td (Heat sheet) Tj ET "


def scoring(kinds_by_page: dict[str, dict[str, float]] | None = None):
    def answer(body: dict) -> dict:
        scores = (kinds_by_page or {}).get(str(body["state"].get("page", "")), {}) if body.get("images") else {}
        return {"answers": {name: answer_to(question, scores.get(name, 0.01)) for name, question in body["questions"].items()}}
    return answer


def answer_to(question: dict, probability: float) -> dict:
    return {"type": "box", "box": AT_THE_FIRST_LINE} if question["type"] == "box" else {"type": question["type"], "noul": probability}


def pictures_named(body: dict) -> list[str]:
    return [image["name"] for image in body.get("images") or ()]


class DeliveredPagesTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.work_with()

    def work_with(self, *attachments: str) -> None:
        listed = [{"name": name, "path": str(self.directory / name)} for name in attachments]
        self.context_path = write_task_context(self.directory, {"requester": {"name": "이샘플"}, "today": "2026-10-04", "request": ["벽에 붙일 안내문"], "attachments": listed})

    def deliver(self, name: str = "notice.pdf") -> dict:
        completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "delivery-check", name], capture_output=True, text=True, cwd=self.directory, env=environment_with_context(self.context_path))
        self.assertEqual(json.loads(completed.stdout)["status"], "ok", completed.stdout + completed.stderr)
        return json.loads((self.directory / f"{name}.meta.json").read_text(encoding="utf-8"))

    def write(self, *pages: str, name: str = "notice.pdf") -> None:
        write_pdf(self.directory / name, *pages)

    def looks(self, host: FakeHost) -> list[str]:
        return sorted(body["state"]["page"] for body in host.requests_to("decide") if pictures_named(body) == ["page"])

    def test_text_past_the_edge_is_refused_with_its_page_before_any_model_looks(self):
        self.write(ON_THE_PAGE, OFF_THE_BOTTOM)
        with FakeHost(decide=scoring()) as host:
            told = self.deliver()
        self.assertIn('page 2: the text "last line" runs', told["refusal"])
        self.assertIn("past the bottom edge", told["refusal"])
        self.assertEqual([Path(picture).stem for picture in told["pictures"]], ["page-002-shown"])
        self.assertEqual(self.looks(host), [])

    def test_a_file_that_is_never_corrected_goes_out_and_the_reply_says_what_is_wrong(self):
        with FakeHost(decide=scoring()):
            for number in range(DEFECT_REFUSALS_MAXIMUM):
                self.write(OFF_THE_BOTTOM, *[ON_THE_PAGE] * number)
                self.assertIn("refusal", self.deliver())
            told = self.deliver()
        self.assertNotIn("refusal", told)
        self.assertIn("still cannot be read", told["notes"][-1])

    def test_only_the_doubted_page_is_shown_and_the_same_file_then_goes_out(self):
        self.write(ON_THE_PAGE, ON_THE_PAGE.replace("first", "second"))
        with FakeHost(decide=scoring({"2 of 2": {"broken_word": SURE}})) as host:
            told, again = self.deliver(), self.deliver()
        self.assertIn(f"page 2: {KINDS['broken_word']['name']}: \"second line\"", told["refusal"])
        self.assertNotIn(str(SURE), told["refusal"])
        self.assertNotIn("page 1:", told["refusal"])
        self.assertEqual(len(told["pictures"]), 1)
        self.assertNotIn("refusal", again)
        self.assertEqual(self.looks(host), ["1 of 2", "2 of 2"])

    def test_the_place_is_outlined_on_the_picture_and_left_alone_in_the_file(self):
        self.write(ON_THE_PAGE)
        with FakeHost(decide=scoring({"1 of 1": {"cramped": SURE}})):
            told = self.deliver()
        with Image.open(told["pictures"][0]) as picture:
            colors = [color for _, color in picture.convert("RGB").getcolors(1 << 24)]
        self.assertTrue(any(red > 150 and green < 90 and blue < 90 for red, green, blue in colors))
        self.assertIn("is not in the file", told["refusal"])

    def test_the_second_look_says_what_is_settled_and_what_is_still_there(self):
        kinds = {"1 of 1": {"cramped": SURE, "broken_word": SURE}}
        with FakeHost(decide=lambda body: scoring(kinds)(body)):
            self.write(ON_THE_PAGE)
            self.deliver()
            kinds["1 of 1"] = {"cramped": SURE}
            self.write(ON_THE_PAGE.replace("first", "other"))
            told = self.deliver()["refusal"]
        self.assertIn(f"still {KINDS['cramped']['name']}", told)
        self.assertIn(f"settled page 1: {KINDS['broken_word']['name']}", told)

    def test_a_correction_that_makes_the_title_smaller_than_its_text_is_told(self):
        kinds = {"1 of 1": {"cramped": SURE}}
        with FakeHost(decide=lambda body: scoring(kinds)(body)):
            self.write(TITLE + ON_THE_PAGE)
            self.deliver()
            kinds.clear()
            self.write(SMALL_TITLE + ON_THE_PAGE)
            told = self.deliver()["refusal"]
        self.assertIn('"first line" is now set larger than "Heat sheet", which it was not before', told)

    def test_a_page_that_looks_worse_after_its_correction_is_told(self):
        kinds = {"1 of 1": {"cramped": SURE}}
        with FakeHost(decide=lambda body: scoring(kinds)(body)) as host:
            self.write(ON_THE_PAGE)
            self.deliver()
            kinds["1 of 1"] = {WORSE: SURE}
            self.write(ON_THE_PAGE.replace("first", "other"))
            told = self.deliver()["refusal"]
        self.assertIn(CORRECTION["name"], told)
        self.assertEqual([pictures_named(body) for body in host.requests_to("decide") if WORSE in body["questions"]], [["before", "after"]])

    def test_a_correction_that_settles_everything_goes_out(self):
        kinds = {"1 of 1": {"cramped": SURE}}
        with FakeHost(decide=lambda body: scoring(kinds)(body)):
            self.write(ON_THE_PAGE)
            self.deliver()
            kinds.clear()
            self.write(ON_THE_PAGE.replace("first", "other"))
            self.assertNotIn("refusal", self.deliver())

    def test_a_corrected_page_is_looked_at_again_and_the_looks_end(self):
        with FakeHost(decide=scoring({"1 of 1": {"cramped": SURE}})):
            told = []
            for number in range(LOOKS_MAXIMUM + 1):
                self.write(ON_THE_PAGE.replace("first", f"number {number}"))
                told.append("refusal" in self.deliver())
        self.assertEqual(told, [True] * LOOKS_MAXIMUM + [False])

    def test_a_file_sent_on_as_received_is_not_judged(self):
        self.write(OFF_THE_BOTTOM, name="received.pdf")
        shutil.copyfile(self.directory / "received.pdf", self.directory / "notice.pdf")
        self.work_with("received.pdf")
        with FakeHost(decide=scoring({"1 of 1": {"cramped": SURE}})) as host:
            self.assertNotIn("refusal", self.deliver())
        self.assertEqual(self.looks(host), [])

    def test_what_the_received_file_showed_is_not_raised_in_its_edited_copy(self):
        self.write(OFF_THE_BOTTOM, name="received.pdf")
        self.work_with("received.pdf")
        self.write(OFF_THE_BOTTOM, ON_THE_PAGE.replace("first", "added"))
        with FakeHost(decide=scoring({"1 of 2": {"cramped": SURE}})) as host:
            self.assertNotIn("refusal", self.deliver())
        self.assertEqual(self.looks(host), ["2 of 2"])

    def test_a_kind_the_received_file_shows_too_is_its_own_look(self):
        self.write(ON_THE_PAGE, name="received.pdf")
        self.work_with("received.pdf")
        self.write(ON_THE_PAGE.replace("first", "added"), ON_THE_PAGE.replace("first", "second"))
        with FakeHost(decide=scoring({"1 of 1": {"stranded": SURE}, "2 of 2": {"stranded": SURE, "cramped": SURE}})):
            told = self.deliver()
        self.assertIn(KINDS["cramped"]["name"], told["refusal"])
        self.assertNotIn(KINDS["stranded"]["name"], told["refusal"])

    def test_a_page_already_shown_is_not_asked_about_again_under_another_name(self):
        self.write(ON_THE_PAGE)
        shutil.copyfile(self.directory / "notice.pdf", self.directory / "renamed.pdf")
        with FakeHost(decide=scoring({"1 of 1": {"cramped": SURE}})):
            self.assertIn("refusal", self.deliver())
            self.assertNotIn("refusal", self.deliver("renamed.pdf"))

    def test_a_model_that_reads_no_picture_holds_nothing_and_the_file_is_still_measured(self):
        for status in (501, 502):
            def no_images(body: dict) -> dict:
                if body.get("images"):
                    raise HostAnswer(status, "no picture was read")
                return scoring()(body)

            with self.subTest(status=status), FakeHost(decide=no_images):
                self.write(ON_THE_PAGE)
                self.assertNotIn("refusal", self.deliver())
                self.write(OFF_THE_BOTTOM)
                self.assertIn("refusal", self.deliver())


class QuotedPlaceTest(unittest.TestCase):
    def test_a_box_that_falls_just_beside_a_text_still_names_it_and_a_far_one_names_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.pdf"
            write_pdf(path, OFF_THE_BOTTOM)
            self.assertEqual(quoted_at(path, 1, Place(0.1, 0.51, 0.3, 0.53)), "first line")
            self.assertEqual(quoted_at(path, 1, Place(0.1, 0.7, 0.3, 0.72)), "")


class OffPageTest(unittest.TestCase):
    def past(self, page: str) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.pdf"
            write_pdf(path, page)
            return [found.told() for found in off_page_objects(path)]

    def test_a_rule_past_the_right_edge_is_found_and_a_filled_shape_that_bleeds_is_not(self):
        self.assertEqual(self.past(OFF_THE_RIGHT), ["a line runs 20 pt past the right edge"])
        self.assertEqual(self.past(FULL_BLEED), [])
        self.assertEqual(self.past(ON_THE_PAGE), [])

    def test_a_text_drawn_over_another_is_found_and_the_same_text_drawn_twice_is_not(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.pdf"
            write_pdf(path, OVER_ANOTHER, ON_THE_PAGE + " " + ON_THE_PAGE)
            self.assertEqual([found.told() for found in covered_texts(path)], ['the text "first line" is drawn over "footer"'])


if __name__ == "__main__":
    unittest.main()
