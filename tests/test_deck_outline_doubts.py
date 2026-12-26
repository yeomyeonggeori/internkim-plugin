from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import CHART, COVER, POINTS, run_office, write_deck
from host_fixture import FakeHost  # noqa: E402
from render_fixture import can_render
from task_context_fixture import environment_with_context, write_context_at  # noqa: E402

from deck.compose.forms import outline_of  # noqa: E402
from deck.outline_doubts import AGAINST_ITS_CHART, ANNOUNCED, AT_A_PICTURE, IN_THE_TITLE, UNDER_THE_TITLE, page_doubts  # noqa: E402


WRONG_READING = "네 분기 내내 줄었습니다."
SAID_AGAIN = "노선은 지역별로 나누었습니다."
CONTRADICTED = {**CHART, "chart": {**CHART["chart"], "reading": WRONG_READING}}
REPEATED = {**POINTS, "points": [POINTS["points"][0], {**POINTS["points"][1], "text": SAID_AGAIN}, POINTS["points"][2]]}


def judging(body: dict) -> dict:
    said = body["state"].get("said") or {}
    return {"answers": {key: answer_for(said.get(key), question) for key, question in body["questions"].items()}, "modelName": "jev", "usage": {"costUSD": 0.001}}


def answer_for(shown: dict | None, question: dict) -> dict:
    refused = {WRONG_READING: "contradicts", SAID_AGAIN: "repeats"}
    choice = "silent" if "gaps" in (shown or {}) else refused.get((shown or {}).get("sentence") or (shown or {}).get("text") or "") or next(iter(question["criteria"]))
    return {"type": "choice", "choice": choice, "probabilities": {choice: 0.9}}


class PageDoubtTest(unittest.TestCase):
    def test_every_sentence_about_a_chart_is_shown_with_the_values_it_must_agree_with(self):
        page = outline_of({"pages": [{**CONTRADICTED, "lead": "한 해를 봅니다. 분기로 나눕니다."}]}).pages[0]
        doubts = [doubt for doubt in page_doubts(page, 2) if doubt.question is AGAINST_ITS_CHART]
        self.assertEqual([doubt.shown["sentence"] for doubt in doubts], [CHART["title"], "한 해를 봅니다.", "분기로 나눕니다.", WRONG_READING])
        facts = next(iter(doubts[0].shown["chart"]["series"].values()))
        self.assertEqual((facts["highest"], facts["lowest"], facts["total"], facts["changeFromOneToTheNext"]["3분기 to 4분기"]), ("4분기", "1분기", 6350, 360))
        self.assertIn("4분기 1980", doubts[-1].issue.message)

    def test_a_lead_and_a_caveat_are_shown_sentence_by_sentence_with_what_stands_over_them(self):
        page = outline_of({"pages": [{**POINTS, "lead": "하루 빨라졌습니다. 밤 분류 덕분입니다.", "caveat": "하루가 줄었습니다."}]}).pages[0]
        shown = [doubt.shown for doubt in page_doubts(page, 2) if doubt.question is UNDER_THE_TITLE]
        self.assertEqual(shown, [
            {"title": POINTS["title"], "head": "하루 빨라졌습니다."},
            {"title": POINTS["title"], "head": "밤 분류 덕분입니다."},
            {"title": f"{POINTS['title']} 하루 빨라졌습니다. 밤 분류 덕분입니다.", "head": "하루가 줄었습니다."},
        ])

    def test_a_bare_point_and_a_bare_figure_are_shown_with_the_title(self):
        pages = outline_of({"pages": [
            {"title": "회비는 3만 원입니다", "points": [{"head": "필름 두 롤"}, {"head": "회비", "text": "현장에서 냅니다."}]},
            {"title": "회비는 3만 원입니다", "figures": [{"value": "3만 원", "label": "회비"}]},
        ]}).pages
        shown = [[doubt.shown["head"] for doubt in page_doubts(page, 2) if doubt.question is IN_THE_TITLE] for page in pages]
        self.assertEqual(shown, [["필름 두 롤"], ["3만 원 회비"]])

    def test_the_parts_of_a_page_are_counted_beside_its_title_and_lead(self):
        page = outline_of({"pages": [POINTS]}).pages[0]
        shown = [doubt.shown for doubt in page_doubts(page, 2) if doubt.question is ANNOUNCED]
        self.assertEqual(shown, [{"title": POINTS["title"], "lead": "", "parts": [point["head"] for point in POINTS["points"]], "shown": 3}])

    def test_only_a_page_of_words_alone_is_asked_whether_it_points_at_a_picture(self):
        pages = outline_of({"pages": [CHART, POINTS, {**POINTS, "photo": "/photos/listed.jpg"}]}).pages
        self.assertEqual([any(doubt.question is AT_A_PICTURE for doubt in page_doubts(page, 2)) for page in pages], [False, True, False])

    def test_a_text_is_shown_with_its_title_and_head_and_a_bare_head_raises_no_doubt(self):
        page = outline_of({"pages": [{"title": "할 일", "steps": [{"when": "3월", "head": "의결"}, {"when": "4월", "head": "이전", "text": "토요일에 옮깁니다."}]}]}).pages[0]
        self.assertEqual([doubt.shown for doubt in page_doubts(page, 2) if "text" in doubt.shown], [{"title": "할 일", "head": "4월 이전", "text": "토요일에 옮깁니다."}])


@unittest.skipUnless(can_render(), "the renderer is not available")
class OutlineDoubtTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        write_deck(self.path, (COVER, REPEATED, CONTRADICTED))
        self.environment = environment_with_context(write_context_at(self.path / "task" / "task-context.json", {"today": "2026-10-04", "request": ["배송 결과 발표자료"]}))

    def refusals(self, arguments: list[str]) -> dict[str, str]:
        issues = run_office(arguments, self.path, environment_with_context(self.path / "task" / "task-context.json"))["issues"]
        return {issue["code"]: issue["location"] for issue in issues if issue["code"] in ("CHART_CONTRADICTED", "SAID_TWICE")}

    def test_a_contradicted_chart_and_a_repeated_head_are_refused_once(self):
        with FakeHost(decide=judging) as host:
            first = self.refusals(["check", "outline.json"])
            again = self.refusals(["check", "outline.json"])
        self.assertEqual((first, again), ({"CHART_CONTRADICTED": "page 3", "SAID_TWICE": "page 2"}, {}))
        self.assertEqual(sum("said" in asked["state"] for asked in host.requests_to("decide")), 1)

    def test_a_value_the_data_lacks_has_to_be_named_on_a_page_and_is_asked_about_once(self):
        table = {"name": "counts.csv", "text": "월,지역,건수\n1월,서울,1240\n2월,서울,\n3월,부산,1510\n4월,부산,980\n"}
        write_context_at(self.path / "task" / "task-context.json", {"request": ["배송 결과 발표자료"], "attachments": [table, {"name": "whole.csv", "text": "월,건수\n1월,3\n2월,4\n"}]})
        with FakeHost(decide=judging):
            environment = environment_with_context(self.path / "task" / "task-context.json")
            told = [[issue["message"] for issue in run_office(["check", "outline.json"], self.path, environment)["issues"] if issue["code"] == "GAP_UNSAID"] for _ in range(2)]
        self.assertEqual(([len(messages) for messages in told]), [1, 0])
        self.assertIn("counts.csv has no 건수 in 1 of its 4 rows: 2월, 서울", told[0][0])

    def test_changed_values_are_asked_about_again(self):
        with FakeHost(decide=judging) as host:
            self.refusals(["check", "outline.json"])
            chart = CONTRADICTED["chart"]
            write_deck(self.path, (COVER, REPEATED, {**CONTRADICTED, "chart": {**chart, "series": [{"values": [1980, 1620, 1510, 1240]}]}}))
            self.refusals(["check", "outline.json"])
        asked = [request["state"]["said"] for request in host.requests_to("decide") if "said" in request["state"]]
        self.assertEqual([said["sentence"] for said in asked[1].values()], [CHART["title"], WRONG_READING])

    def test_without_a_host_nothing_is_refused(self):
        self.assertEqual(self.refusals(["check", "outline.json"]), {})


if __name__ == "__main__":
    unittest.main()
