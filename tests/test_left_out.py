import json
from pathlib import Path
import tempfile
import unittest

from doc_fixture import RUNTIME_CONTEXT_FILE, run_office
from host_fixture import FakeHost, HostAnswer
from judge_fixture import judging
from task_context_fixture import write_context_at


NOTES = "Survey, 14 May\nThe pump costs 1,280.\nThe pressure drops 0.4 bar a week.\nJordan Example keeps the key."
WRITTEN = "# Boiler room\n\nThe survey of 14 May finds a pump to replace, for 1,280.\n"


class LeftOutTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        (self.directory / "report.md").write_text(WRITTEN, encoding="utf-8")
        write_context_at(self.directory / RUNTIME_CONTEXT_FILE, {"request": ["Write the report in English."], "attachments": [{"name": "notes.txt", "text": NOTES}, {"name": "readings.csv", "text": "day,bar\n1,2.1\n2,2.0\n"}]})

    def made(self, kinds: dict[str, str]):
        judged = judging()

        def decide(body: dict) -> dict:
            if "file" not in body["state"]:
                return judged(body)
            return {"answers": {name: {"choice": (kind := kinds.get(body["state"]["lines"][name], "held")), "probabilities": {kind: 0.9}} for name in body["questions"]}}

        with FakeHost(decide=decide) as host:
            envelope = run_office(["create", "report.docx", "report.md"], self.directory)
        return envelope["details"].get("leftOut"), [body for body in host.requests_to("decide") if "file" in body["state"]]

    def test_the_writer_is_told_once_which_facts_of_the_source_the_file_does_not_give(self):
        kinds = {"Write the report in English.": "noFact", "The pressure drops 0.4 bar a week.": "leftOut"}
        told, asked = self.made(kinds)
        self.assertEqual(told["facts"], ["The pressure drops 0.4 bar a week."])
        self.assertNotIn("day,bar", json.dumps(asked))
        self.assertIn("The survey of 14 May", asked[0]["state"]["file"]["text"])
        self.assertEqual(self.made(kinds), (None, []))

    def test_nothing_is_said_of_a_file_that_takes_little_from_its_source(self):
        told, asked = self.made(dict.fromkeys(["The pump costs 1,280.", "The pressure drops 0.4 bar a week.", "Jordan Example keeps the key."], "leftOut"))
        self.assertEqual((told, len(asked)), (None, 1))

    def test_a_host_that_cannot_answer_leaves_the_file_as_it_is(self):
        def refuse(_: dict) -> dict:
            raise HostAnswer(502, "no answer")

        with FakeHost(decide=refuse):
            envelope = run_office(["create", "report.docx", "report.md"], self.directory)
        self.assertEqual((envelope["status"], "leftOut" in envelope["details"]), ("ok", False))


if __name__ == "__main__":
    unittest.main()
