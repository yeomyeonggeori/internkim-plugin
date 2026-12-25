import json
from pathlib import Path
import sys
import unittest

from host_fixture import FakeHost

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from delivery.claim_kinds import AttachmentText, Claim, Sources  # noqa: E402
from delivery.data_tables import parsed_table  # noqa: E402
from delivery.figure_check import CONTRADICTED, UNSETTLED, VERIFIED, check_figures  # noqa: E402
from delivery.settled_claims import settled  # noqa: E402

VISITS = "clinic,day,visits,missed\nNorth,2026-03-02,40,4\nNorth,2026-03-09,60,2\nSouth,2026-03-02,\"1,000\",10\nSouth,2026-04-06,500,25\n"
SOURCES = Sources(attachments=(AttachmentText("visits.csv", VISITS, (parsed_table("visits.csv", VISITS),)),))
VISITS_SUM = {"aggregate": "sum", "column": "visits", "dividedByAggregate": "none", "dividedByColumn": ""}
MISSED_RATE = {"aggregate": "sum", "column": "missed", "dividedByAggregate": "sum", "dividedByColumn": "visits"}


def test_on(column: str, comparison: str, value: str) -> dict:
    return {"column": column, "comparison": comparison, "value": value}


def figure(stated: str, measure: dict = VISITS_SUM, filters: tuple = (), relation: str = "asMeasured", base: tuple = (), multiplier: float = 1) -> dict:
    return {"stated": stated, "multiplier": multiplier, "table": "visits.csv", "measure": measure, "filters": list(filters), "relation": relation, "baseFilters": list(base)}


def described(*answers: dict):
    remaining = list(answers)

    def answer(body: dict) -> dict:
        units = remaining.pop(0) if len(remaining) > 1 else remaining[0]
        return {"answer": {"units": [{"key": key, "figures": [], "rankings": []} | unit for key, unit in units.items()]}, "usage": {"costUSD": 0.001}}
    return answer


def status_of(unit: dict, text: str = "1 visit") -> str:
    claim = Claim(path="a", text=text)
    with FakeHost(generate=described({"unit0": unit})):
        return check_figures(SOURCES, [claim]).status(claim)


class FigureCheckTest(unittest.TestCase):
    def test_a_figure_is_right_when_the_rows_give_it_at_the_precision_it_is_stated(self):
        march = (test_on("day", "atLeast", "2026-03-01"), test_on("day", "atMost", "2026-03-31"))
        north = (test_on("clinic", "equals", "north"),)
        for unit in (
            figure("1,600"),
            figure("1.6", multiplier=1000),
            figure("1,100", filters=march),
            figure("6.0", MISSED_RATE, north),
            figure("6.3", filters=north, relation="shareOfBase"),
            figure("54.5", filters=(test_on("day", "above", "2026-03-31"),), relation="changeFromBase", base=march),
        ):
            with self.subTest(stated=unit["stated"]):
                self.assertEqual(status_of({"figures": [unit]}), VERIFIED)

    def test_a_figure_the_rows_do_not_give_is_contradicted_only_after_a_second_look(self):
        claim = Claim(path="a", text="North had 1,500 visits")
        wrong, right = {"unit0": {"figures": [figure("1,500")]}}, {"unit0": {"figures": [figure("1,500", filters=(test_on("clinic", "equals", "South"),))]}}
        with FakeHost(generate=described(wrong, wrong)) as host:
            self.assertEqual(check_figures(SOURCES, [claim]).status(claim), CONTRADICTED)
            self.assertIn("1600", host.requests_to("generate")[1]["prompt"])
        with FakeHost(generate=described(wrong, right)):
            self.assertEqual(check_figures(SOURCES, [claim]).status(claim), VERIFIED)

    def test_the_highest_group_is_calculated(self):
        ranking = {"table": "visits.csv", "groupColumn": "clinic", "place": "highest", "measure": VISITS_SUM, "filters": []}
        self.assertEqual(status_of({"rankings": [ranking | {"member": "South"}]}), VERIFIED)
        self.assertEqual(status_of({"rankings": [ranking | {"member": "North"}]}), CONTRADICTED)

    def test_a_calculation_the_table_cannot_do_settles_nothing(self):
        self.assertEqual(status_of({"figures": [figure("7", VISITS_SUM | {"column": "nurses"})]}), UNSETTLED)
        self.assertEqual(status_of({}), UNSETTLED)

    def test_calculated_figures_overrule_a_doubt_and_leave_the_rest_of_the_sentence_to_the_judge(self):
        kept, invented = Claim(path="a", text="1,600 visits"), Claim(path="b", text="1,600 visits after the merger")

        def judge_answer(body: dict) -> dict:
            answers = {}
            for name, unit in body["state"]["claims"].items():
                is_claim = "figures" not in unit or "merger" in unit["text"]
                answers[name] = {"choice": "claim" if is_claim else "source", "probabilities": {"claim": 0.9} if is_claim else {"source": 1.0}}
            return {"answers": answers}

        def generate_answer(body: dict) -> dict:
            if "checks" in json.dumps(body["schema"]):
                return {"answer": {"checks": []}}
            return described({"unit0": {"figures": [figure("1,600")]}, "unit1": {"figures": [figure("1,600")]}})(body)

        with FakeHost(decide=judge_answer, generate=generate_answer):
            judgment, _ = settled(SOURCES, [kept, invented])
        self.assertEqual({verdict.claim.path: verdict.treatment for verdict in judgment.verdicts}, {"a": "", "b": "blank"})


if __name__ == "__main__":
    unittest.main()
