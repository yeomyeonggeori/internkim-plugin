from pathlib import Path
import sys
import unittest

from host_fixture import FakeHost

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from delivery.claim_kinds import AttachmentText, Claim, Contradiction, Sources  # noqa: E402
from delivery.data_tables import parsed_table  # noqa: E402
from delivery.figure_check import CONTRADICTED, UNSETTLED, VERIFIED, check_figures  # noqa: E402
from delivery.settled_claims import settled  # noqa: E402
from delivery.units import Units  # noqa: E402

VISITS = "clinic,day,visits,missed\nNorth,2026-03-02,40,4\nNorth,2026-03-09,60,2\nSouth,2026-03-02,\"1,000\",10\nSouth,2026-04-06,500,25\n"
SOURCES = Sources(attachments=(AttachmentText("visits.csv", VISITS, (parsed_table("visits.csv", VISITS),)),))
VISITS_SUM = {"aggregate": "sum", "column": "visits", "dividedByAggregate": "none", "dividedByColumn": ""}
MISSED_RATE = {"aggregate": "sum", "column": "missed", "dividedByAggregate": "sum", "dividedByColumn": "visits"}
FALLS_TEXT = "ward,days,falls\nA,1000,3\nB,,5\nC,1000,1\n"
FALLS_SOURCES = Sources(attachments=(AttachmentText("falls.csv", FALLS_TEXT, (parsed_table("falls.csv", FALLS_TEXT),)),))
FALLS = {"aggregate": "sum", "column": "falls", "dividedByAggregate": "none", "dividedByColumn": ""}
FALLS_RATE = {"aggregate": "sum", "column": "falls", "dividedByAggregate": "sum", "dividedByColumn": "days"}


def test_on(column: str, comparison: str, value: str) -> dict:
    return {"column": column, "comparison": comparison, "value": value}


def figure(stated: str, measure: dict = VISITS_SUM, filters: tuple = (), relation: str = "asMeasured", base: tuple = (), multiplier: float = 1, rate_per: float = 1) -> dict:
    return {"stated": stated, "multiplier": multiplier, "ratePer": rate_per, "table": "visits.csv", "measure": measure, "filters": list(filters), "relation": relation, "baseFilters": list(base)}


def described(*answers: dict):
    remaining = list(answers)

    def answer(body: dict) -> dict:
        units = remaining.pop(0) if len(remaining) > 1 else remaining[0]
        return {"answer": {"units": [{"key": key, "figures": [], "rankings": []} | unit for key, unit in units.items()]}, "usage": {"costUSD": 0.001}}
    return answer


def status_in(sources: Sources, claim: Claim) -> str:
    found = check_figures(sources, [claim]).get(claim.path)
    return found.status if found else UNSETTLED


def status_of(unit: dict, text: str = "") -> str:
    claim = Claim(path="a", text=text or " and ".join([*(given["stated"] for given in unit.get("figures", ())), "visits were counted at every clinic."]))
    with FakeHost(generate=described({"unit0": unit})):
        return status_in(SOURCES, claim)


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

    def test_a_rate_is_right_at_the_base_it_is_stated_per(self):
        north, march = (test_on("clinic", "equals", "North"),), (test_on("day", "atMost", "2026-03-31"),)
        april = (test_on("day", "above", "2026-03-31"),)
        for text, unit in (
            ("41 of 1,600 visits: 25.6 per mille", figure("25.6", MISSED_RATE, rate_per=1000)),
            ("25.63 missed per 1,000 visits", figure("25.63", MISSED_RATE, rate_per=1000)),
            ("만 명당 256.3건을 놓쳤습니다", figure("256.3", MISSED_RATE, rate_per=10_000)),
            ("2,563 missed per 100,000 visits", figure("2,563", MISSED_RATE, rate_per=100_000)),
            ("0.6 thousand missed per 10,000 visits at North", figure("0.6", MISSED_RATE, north, multiplier=1000, rate_per=10_000)),
            ("April ran 35.5 per 1,000 above March", figure("35.5", MISSED_RATE, april, "differenceFromBase", march, rate_per=1000)),
            ("6.0% missed", figure("6.0", MISSED_RATE, north, rate_per=100)),
            ("up 3.5%p on March", figure("3.5", MISSED_RATE, april, "differenceFromBase", march, rate_per=100)),
        ):
            with self.subTest(text):
                self.assertEqual(status_of({"figures": [unit]}), VERIFIED)
        self.assertEqual(status_of({"figures": [figure("25.6", MISSED_RATE, rate_per=1000)]}, "25.6 missed per 1,000 visits"), VERIFIED)
        self.assertEqual(status_of({"figures": [figure("31.0", MISSED_RATE, rate_per=1000)]}), CONTRADICTED)
        self.assertEqual(status_of({"figures": [figure("0.0", MISSED_RATE, rate_per=1000)]}), CONTRADICTED)

    def test_a_change_in_percent_or_in_points_is_right_whatever_base_is_described(self):
        april, march = (test_on("day", "atLeast", "2026-04-01"),), (test_on("day", "atMost", "2026-03-31"),)
        cases = (
            ("4월 방문은 3월보다 54.5% 줄었습니다", "54.5", VISITS_SUM, "changeFromBase", VERIFIED),
            ("Visits changed by -54.5% in April", "-54.5", VISITS_SUM, "changeFromBase", VERIFIED),
            ("4월 방문은 3월보다 31.0% 줄었습니다", "31.0", VISITS_SUM, "changeFromBase", CONTRADICTED),
            ("놓친 비율은 3.5%p 올랐습니다", "3.5", MISSED_RATE, "differenceFromBase", VERIFIED),
            ("The missed share rose by 3.5 percentage points", "3.5", MISSED_RATE, "differenceFromBase", VERIFIED),
            ("The missed share rose by 2.1 percentage points", "2.1", MISSED_RATE, "differenceFromBase", CONTRADICTED),
        )
        for text, stated, measure, relation, status in cases:
            for rate_per in (1, 100):
                with self.subTest(text, rate_per=rate_per):
                    self.assertEqual(status_of({"figures": [figure(stated, measure, april, relation, march, rate_per=rate_per)]}, text), status)

    def test_a_rate_leaves_out_the_rows_that_lack_what_it_is_divided_by(self):
        for stated, status in (("2.0", VERIFIED), ("4.5", CONTRADICTED)):
            with self.subTest(stated):
                self.assertEqual(self.status_with_a_gap(figure(stated, FALLS_RATE, rate_per=1000), f"{stated} falls per 1,000 days"), status)

    def test_a_figure_without_the_rows_that_lack_a_value_is_not_contradicted_by_the_figure_with_them(self):
        highest = {"table": "falls.csv", "groupColumn": "ward", "member": "A", "place": "highest", "measure": FALLS, "filters": []}
        self.assertEqual(self.status_with_a_gap(figure("9", FALLS), "9 falls"), VERIFIED)
        self.assertEqual(self.status_with_a_gap(figure("4", FALLS), "4 falls"), UNSETTLED)
        self.assertEqual(self.status_with_a_gap(figure("4", FALLS, (test_on("days", "notEquals", ""),)), "4 falls, without ward B"), VERIFIED)
        self.assertEqual(self.status_with_a_gap(figure("6", FALLS), "6 falls"), CONTRADICTED)
        self.assertEqual(self.status_with_a_gap(highest, "Ward A had the most falls"), UNSETTLED)
        self.assertEqual(self.status_with_a_gap(highest | {"member": "C"}, "Ward C had the most falls"), CONTRADICTED)

    def status_with_a_gap(self, unit: dict, text: str) -> str:
        described_as = {"rankings" if "member" in unit else "figures": [unit | {"table": "falls.csv"}]}
        with FakeHost(generate=described({"unit0": described_as})) as host:
            status = status_in(FALLS_SOURCES, Claim(path="a", text=text))
            self.assertIn("falls.csv has no days in 1 of its 3 rows: B", host.requests_to("generate")[0]["prompt"])
        return status

    def test_a_calculation_ten_times_off_or_off_by_its_sign_alone_contradicts_nothing(self):
        described_wrongly = (
            figure("25.6", MISSED_RATE, multiplier=1000),
            figure("6.0", MISSED_RATE, (test_on("clinic", "equals", "North"),), multiplier=100),
            figure("1", VISITS_SUM),
            figure("40", filters=(test_on("clinic", "equals", "Nroth"),), relation="shareOfBase"),
        )
        for unit in described_wrongly:
            with self.subTest(stated=unit["stated"], multiplier=unit["multiplier"]):
                self.assertEqual(status_of({"figures": [unit]}), UNSETTLED)
        self.assertEqual(status_of({"figures": [figure("-1,600", multiplier=-1)]}), VERIFIED)

    def test_a_figure_the_rows_do_not_give_is_contradicted_only_after_a_second_look(self):
        claim = Claim(path="a", text="North had 1,500 visits")
        wrong, right = {"unit0": {"figures": [figure("1,500")]}}, {"unit0": {"figures": [figure("1,500", filters=(test_on("clinic", "equals", "South"),))]}}
        with FakeHost(generate=described(wrong, wrong)) as host:
            self.assertEqual(status_in(SOURCES, claim), CONTRADICTED)
            self.assertIn("the calculation gives 1,600", host.requests_to("generate")[1]["prompt"])
        with FakeHost(generate=described(wrong, right)):
            self.assertEqual(status_in(SOURCES, claim), VERIFIED)

    def test_two_looks_that_calculate_different_values_settle_nothing(self):
        claim = Claim(path="a", text="4 (13.8%)")
        first, second = ({"unit0": {"figures": [figure("4", filters=(test_on("clinic", "equals", name),))]}} for name in ("North", "South"))
        with FakeHost(generate=described(first, second)):
            self.assertEqual(status_in(SOURCES, claim), UNSETTLED)

    def test_only_what_both_looks_calculate_is_corrected(self):
        claim = Claim(path="a", text="North had 90 visits and 7 missed")
        visits, missed = figure("90", filters=(test_on("clinic", "equals", "North"),)), figure("7", VISITS_SUM)
        with FakeHost(generate=described({"unit0": {"figures": [visits]}}, {"unit0": {"figures": [visits, missed]}})):
            self.assertEqual("; ".join(check_figures(SOURCES, [claim])[claim.path].differences), "90 is stated but the calculation gives 100")

    def test_a_statement_is_verified_only_when_each_of_its_numbers_is_accounted_for(self):
        north = figure("100", filters=(test_on("clinic", "equals", "North"),))
        self.assertEqual(status_of({"figures": [north]}, "North had 100 visits"), VERIFIED)
        self.assertEqual(status_of({"figures": [north]}, "North had 100 visits, 2.5 a day more than South"), UNSETTLED)
        claim = Claim(path="a", text="North had 100 visits against a goal of 120.0")
        given = Sources(request=("Our goal was 120 visits.",), attachments=SOURCES.attachments)
        with FakeHost(generate=described({"unit0": {"figures": [north]}})):
            self.assertEqual(status_in(given, claim), VERIFIED)

    def test_a_date_that_selects_the_rows_is_accounted_for(self):
        april = figure("500", filters=(test_on("day", "atLeast", "2026-04-01"),))
        self.assertEqual(status_of({"figures": [april]}, "4월 이후 방문은 500건"), VERIFIED)
        self.assertEqual(status_of({"figures": [april]}, "9월 이후 방문은 500건"), UNSETTLED)

    def test_a_multiple_said_in_a_word_is_calculated_and_held_to_a_tenth(self):
        south, north, april = (test_on("clinic", "equals", "South"),), (test_on("clinic", "equals", "North"),), (test_on("day", "atLeast", "2026-04-01"),)
        march = (*south, test_on("day", "atMost", "2026-03-31"))
        cases = (
            ("South fell to half of March in April", "0.5", (*south, *april), march, VERIFIED),
            ("South had tripled the visits of the North clinic", "3", south, north, CONTRADICTED),
            ("South had fifteen times the visits of North", "15", south, north, VERIFIED),
            ("April doubled the visits of the first week", "2", april, (test_on("day", "equals", "2026-03-09"),), CONTRADICTED),
        )
        for text, stated, filters, base, status in cases:
            with self.subTest(text):
                self.assertEqual(status_of({"figures": [figure(stated, filters=filters, relation="timesBase", base=base)]}, text), status)
        claim = Claim(path="a", text="Visits doubled from the North clinic to the South one")
        with FakeHost(generate=described({"unit0": {"figures": [figure("2", filters=south, relation="timesBase", base=north)]}})):
            self.assertIn("the calculation gives 15.0 times", "; ".join(check_figures(SOURCES, [claim])[claim.path].differences))

    def test_the_highest_group_is_calculated(self):
        ranking = {"table": "visits.csv", "groupColumn": "clinic", "place": "highest", "measure": VISITS_SUM, "filters": []}
        self.assertEqual(status_of({"rankings": [ranking | {"member": "South"}]}), VERIFIED)
        self.assertEqual(status_of({"rankings": [ranking | {"member": "North"}]}), CONTRADICTED)

    def test_a_calculation_the_table_cannot_do_settles_nothing(self):
        self.assertEqual(status_of({"figures": [figure("7", VISITS_SUM | {"column": "nurses"})]}), UNSETTLED)
        self.assertEqual(status_of({}), UNSETTLED)

    def judged(self, claims: list[Claim], kind_of, described_units: dict):
        def decide(body: dict) -> dict:
            return {"answers": {name: {"choice": (kind := kind_of(unit)), "probabilities": {kind: 0.9}} for name, unit in body["state"].get("claims", {}).items()}}

        with FakeHost(decide=decide, generate=described(described_units)):
            return {verdict.claim.path: verdict for verdict in settled(SOURCES, Units(tuple(claims)), {}).verdicts}

    def test_calculated_figures_overrule_a_doubt_and_leave_the_rest_of_the_sentence_to_the_judge(self):
        claims = [Claim(path="a", text="1,600 visits"), Claim(path="b", text="1,600 visits after the merger")]
        verdicts = self.judged(claims, lambda unit: "claim" if "figures" not in unit or "merger" in unit["text"] else "source", {"unit0": {"figures": [figure("1,600")]}, "unit1": {"figures": [figure("1,600")]}})
        self.assertEqual({path: verdict.defect for path, verdict in verdicts.items()}, {"a": "", "b": "claim"})

    def test_a_figure_contradicted_twice_is_doubted_with_the_value_the_table_gives(self):
        verdicts = self.judged([Claim(path="a", text="1,900 visits")], lambda unit: "derived", {"unit0": {"figures": [figure("1,900")]}})
        self.assertEqual((verdicts["a"].defect, verdicts["a"].contradiction), ("mistake", Contradiction("1,600", "visits.csv")))


if __name__ == "__main__":
    unittest.main()
