import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from host_fixture import FakeHost, HostAnswer
from judge_fixture import asked_tables, judged_texts, judging
from task_context_fixture import environment_with_context, write_task_context

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
OFFICE_ENTRY = SCRIPTS_PATH / "office"
sys.path.insert(0, str(SCRIPTS_PATH))

from delivery import claim_kinds  # noqa: E402
from delivery.claim_kinds import Claim, Sources, judge  # noqa: E402
from host import script_host  # noqa: E402

GIVEN = "10월 20일 새 사무실로 이전합니다."
REQUEST = f"사무실 이전 안내문 만들어 줘. {GIVEN}"
INVENTED = "이전 기간에는 전화 응대가 어렵습니다."
WRONG_DAY = "이전일은 10월 21일입니다."
COMPANY = {"name": "주식회사 예시", "representative": "최견본", "representativeTitle": "대표이사"}
HEADER = "Raised once. Any of these may be wrong; the file is delivered either way."


def notice(*sentences: str, **values) -> dict:
    return {"language": "ko", "recipient": "고객 여러분", "title": "사무실 이전 안내", "sections": [{"heading": "이전 안내", "blocks": [{"type": "paragraph", "text": " ".join(sentences)}]}]} | values


def claim(text: str) -> Claim:
    return Claim(path=text, text=text)


class OfficeTask(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.work_with()

    def work_with(self, **facts) -> None:
        self.context_path = write_task_context(self.directory, {"requester": {"name": "이샘플", "email": "sample@example.com"}, "today": "2026-10-04", "company": {"ko": COMPANY}, "request": [REQUEST]} | facts)

    def office(self, *words: str) -> dict:
        completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), *words], capture_output=True, text=True, cwd=self.directory, env=environment_with_context(self.context_path))
        return json.loads(completed.stdout)

    def write(self, name: str, content: object) -> str:
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        (self.directory / name).write_text(text, encoding="utf-8")
        return name

    def doubts(self, result: dict) -> list[str]:
        self.assertEqual(result["status"], "ok", result)
        return (result["details"] or {}).get("doubts") or []

    def notes(self, name: str) -> list[str]:
        self.assertEqual(self.office("delivery-check", name)["status"], "ok")
        return json.loads((self.directory / f"{name}.meta.json").read_text(encoding="utf-8"))["notes"]

    def merge(self, document: dict) -> dict:
        return self.office("merge", "intl/letter", self.write("notice.json", document), "notice.pdf")

    def write_by_script(self, name: str, *paragraphs: str) -> None:
        from docx import Document

        document = Document()
        for paragraph in paragraphs:
            document.add_paragraph(paragraph)
        document.save(self.directory / name)


class MadeFileTest(OfficeTask):
    def test_an_unsupported_statement_is_raised_once_and_stays_in_the_file_and_the_reply_asks_about_it(self):
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            first, second = self.merge(notice(GIVEN, INVENTED)), self.merge(notice(GIVEN, INVENTED))
            asked = len(judged_texts(host))
            notes = self.notes("notice.pdf")
            self.assertEqual(len(judged_texts(host)), asked)
        header, doubt = self.doubts(first)
        self.assertEqual(header, HEADER)
        self.assertIn(f'"{INVENTED}". I do not find this in the request or the attachments.', doubt)
        self.assertEqual(self.doubts(second), [])
        self.assertEqual(len(notes), 1)
        self.assertIn("the reply says I added this myself and asks whether it should stay", notes[0])
        self.assertIn(INVENTED, notes[0])
        self.assertIn(INVENTED, json.dumps(self.office("read", "notice.pdf")["details"], ensure_ascii=False))

    def test_a_statement_that_differs_from_a_source_is_raised_with_both_values(self):
        with FakeHost(decide=judging({WRONG_DAY: "mistake"}, named={WRONG_DAY: GIVEN})):
            raised, notes = self.doubts(self.merge(notice(WRONG_DAY))), self.notes("notice.pdf")
        self.assertIn(f'the file says "{WRONG_DAY}"; the request gives "{GIVEN}". Correct it, or keep yours if it is the value meant.', raised[1])
        self.assertIn("the reply names both values and asks which is right", notes[0])
        self.assertIn(GIVEN, notes[0])

    def test_the_line_a_statement_differs_from_is_found_in_a_long_attachment(self):
        self.work_with(request=["안내문 만들어 줘."], attachments=[{"name": "notes.txt", "text": "\n".join([*(f"{room}호는 비어 있습니다." for room in range(300)), GIVEN])}])
        with FakeHost(decide=judging({WRONG_DAY: "mistake"}, named={WRONG_DAY: GIVEN})):
            self.assertIn(f'notes.txt gives "{GIVEN}"', self.doubts(self.merge(notice(WRONG_DAY)))[1])

    def test_a_difference_whose_source_value_nobody_can_name_is_raised_as_unsupported(self):
        with FakeHost(decide=judging({WRONG_DAY: "mistake"})):
            self.assertIn("I do not find this", self.doubts(self.merge(notice(WRONG_DAY)))[1])

    def test_at_most_five_are_raised_the_contradiction_first_and_the_rest_only_counted(self):
        invented = [f"{place}층에는 라운지가 있습니다." for place in range(2, 9)]
        kinds = dict.fromkeys(invented, "claim") | {WRONG_DAY: "mistake"}
        with FakeHost(decide=judging(kinds, named={WRONG_DAY: GIVEN})):
            result = self.merge(notice(*invented, WRONG_DAY))
            again, notes = self.merge(notice(*invented, WRONG_DAY, "9층은 비어 있습니다.")), self.notes("notice.pdf")
        self.assertEqual(len(self.doubts(result)), 1 + 5)
        self.assertIn(WRONG_DAY, self.doubts(result)[1])
        self.assertEqual(result["details"]["doubtsNotRaised"], 3)
        self.assertEqual(self.doubts(again), [])
        self.assertEqual(sum(note.count("라운지") for note in notes), 4)

    def test_a_statement_taken_out_no_longer_stands_and_only_the_new_one_is_judged(self):
        restated = "이전 당일에도 정상 영업합니다."
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.merge(notice(GIVEN, INVENTED))
            before = judged_texts(host)
            self.merge(notice(GIVEN, restated))
            self.assertEqual(self.notes("notice.pdf"), [])
        self.assertEqual(judged_texts(host)[len(before):], [restated])

    def test_a_statement_both_questions_of_the_second_look_clear_is_not_raised(self):
        with FakeHost(decide=judging({INVENTED: "claim"}, cleared=(INVENTED,))):
            self.assertEqual(self.doubts(self.merge(notice(INVENTED))), [])

    def test_nothing_is_asked_or_said_when_an_attachment_cannot_be_read(self):
        self.work_with(attachments=[{"name": "plan.hwp", "path": str(self.directory / "plan.hwp"), "text": ""}])
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            raised, notes = self.doubts(self.merge(notice(INVENTED))), self.notes("notice.pdf")
        self.assertEqual((raised, notes, judged_texts(host)), ([], [], []))

    def test_a_judge_that_fails_costs_nothing_and_delivery_asks_again(self):
        def refuse(_: dict) -> dict:
            raise HostAnswer(502, "the model is busy")

        with FakeHost(decide=refuse):
            self.assertEqual(self.doubts(self.merge(notice(INVENTED))), [])
        with FakeHost(decide=judging({INVENTED: "claim"})):
            self.assertIn(INVENTED, self.notes("notice.pdf")[0])

    def test_a_file_made_off_any_host_gets_no_doubt_and_no_notes(self):
        self.assertEqual(self.doubts(self.merge(notice(INVENTED))), [])
        self.assertFalse((self.directory / "notice.pdf.meta.json").exists())


class TableTest(OfficeTask):
    def workbook(self, name: str, rows: list[list]) -> dict:
        return {"name": name, "columns": [{"name": "날짜"}, {"name": "담당"}, {"name": "횟수", "type": "quantity"}], "rows": [[*row, 20] for row in rows]}

    def create(self, *tables: dict) -> dict:
        view = {"title": "보기", "table": tables[0]["name"], "rows": ["담당"], "measures": ["횟수"]}
        return self.office("create", "book.xlsx", self.write("book.workbook.json", {"kind": "workbook", "title": "사무실 이전", "tables": list(tables), "views": [view]}))

    def test_the_cells_of_a_worked_out_table_are_never_judged_and_those_of_a_record_are(self):
        with FakeHost(decide=judging({"가온팀": "claim", "나래팀": "claim"}, tables={"당번표": "worked", "연락처": "record"})) as host:
            result = self.create(self.workbook("당번표", [["월", "가온팀"]]), self.workbook("연락처", [["화", "나래팀"]]))
        self.assertEqual(sorted(asked_tables(host)), ["당번표", "연락처"])
        self.assertNotIn("가온팀", judged_texts(host))
        self.assertIn('연락처 > 화 > 담당: "나래팀"', self.doubts(result)[1])

    def test_a_table_past_the_twelfth_is_neither_asked_about_nor_judged(self):
        with FakeHost(decide=judging()) as host:
            self.create(*[self.workbook(f"표{place}", [["월", f"담당{place}"]]) for place in range(14)])
        self.assertEqual(len(asked_tables(host)), 12)
        self.assertNotIn("담당13", judged_texts(host))

    def test_the_notes_name_six_blanks_and_count_the_rest_by_sheet(self):
        with FakeHost(decide=judging()):
            self.create(self.workbook("당번표", [[f"{day}일", None if day <= 10 else "가온팀"] for day in range(1, 21)]))
            note = self.notes("book.xlsx")[0]
        self.assertIn("6일 담당, and 4 more (4 in 당번표)", note)
        self.assertNotIn("7일 담당", note)


class EditedAndConvertedFileTest(OfficeTask):
    def test_only_what_an_edit_wrote_is_judged_in_the_persons_own_file(self):
        own = "우리 팀은 3층을 씁니다."
        self.write_by_script("memo.docx", own)
        self.write("edit.json", [{"op": "insert_paragraph", "at": "end", "text": INVENTED}])
        with FakeHost(decide=judging({INVENTED: "claim", own: "claim"})) as host:
            result, notes = self.office("apply", "memo.docx", "edit.json"), self.notes("memo.docx")
        self.assertEqual(judged_texts(host), [INVENTED])
        self.assertEqual(len(self.doubts(result)), 2)
        self.assertNotIn(own, notes[0])

    def test_the_old_text_of_the_file_being_changed_contradicts_nothing(self):
        old, new = "이전일은 2026. 10. 19.(월)입니다.", "이전일은 2026. 10. 20.(화)입니다."
        self.write_by_script("inbox.docx", old)
        self.work_with(attachments=[{"name": "inbox.docx", "path": str(self.directory / "inbox.docx"), "text": old}])
        (self.directory / "memo.docx").write_bytes((self.directory / "inbox.docx").read_bytes())
        self.write("edit.json", [{"op": "replace_text", "find": old, "replace": new}])
        with FakeHost(decide=judging({new: "mistake"}, named={new: old})) as host:
            result = self.office("apply", "memo.docx", "edit.json")
        self.assertEqual(judged_texts(host), [new])
        self.assertIn("edited", host.requests_to("decide")[0]["state"]["attachments"][0])
        self.assertIn("I do not find this", self.doubts(result)[1])

    def test_a_converted_file_takes_the_standing_doubts_of_the_file_it_was_made_from(self):
        self.write("memo.md", f"# 이전 안내\n\n{GIVEN} {INVENTED}\n")
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.assertEqual(len(self.doubts(self.office("create", "memo.docx", "memo.md"))), 2)
            asked = judged_texts(host)
            self.assertEqual(self.doubts(self.office("convert", "memo.docx", "memo.pdf")), [])
            self.assertIn(INVENTED, self.notes("memo.pdf")[0])
        self.assertEqual(judged_texts(host), asked)

    def test_a_file_a_script_wrote_is_judged_at_delivery_and_left_as_it_is(self):
        self.write_by_script("memo.docx", GIVEN, INVENTED)
        before = (self.directory / "memo.docx").read_bytes()
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.assertIn(INVENTED, self.notes("memo.docx")[0])
        self.assertEqual(judged_texts(host), [INVENTED])
        self.assertEqual((self.directory / "memo.docx").read_bytes(), before)

    def test_a_pdf_no_command_made_is_never_judged_by_its_text_layer(self):
        self.write("memo.md", f"# 이전 안내\n\n{INVENTED}\n")
        self.office("create", "memo.pdf", "memo.md")
        (self.directory / "memo.pdf").rename(self.directory / "other.pdf")
        with FakeHost(decide=judging({INVENTED: "claim"})) as host:
            self.assertEqual(self.notes("other.pdf"), [])
        self.assertEqual(judged_texts(host), [])


class SourcesTest(OfficeTask):
    def test_values_copied_from_an_attached_workbook_are_not_asked_about(self):
        from openpyxl import Workbook

        workbook = Workbook()
        for row in (["품목", "단가"], ["브랜드 디자인", 4500000]):
            workbook.active.append(row)
        workbook.save(self.directory / "draft.xlsx")
        self.work_with(attachments=[{"name": "draft.xlsx", "path": str(self.directory / "draft.xlsx"), "text": ""}])
        self.write_by_script("memo.docx", "브랜드 디자인", "4500000")
        with FakeHost(decide=judging()) as host:
            self.notes("memo.docx")
        self.assertEqual(judged_texts(host), [])

    def test_the_judge_is_told_which_values_an_attached_table_lacks(self):
        self.work_with(attachments=[{"name": "falls.csv", "text": "병동,재원일수\n3병동,812\n5병동,\n6병동,640\n"}])
        with FakeHost(decide=judging({})) as host:
            self.merge(notice(GIVEN, "5병동은 재원일수가 없어 뺐습니다."))
        self.assertEqual(host.requests_to("decide")[0]["state"]["attachments"][0]["missing"], ["falls.csv has no 재원일수 in 1 of its 3 rows: 5병동"])

    def test_an_attached_deck_is_read_as_a_source(self):
        from pptx import Presentation

        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text = INVENTED
        deck.save(self.directory / "deck.pptx")
        self.work_with(attachments=[{"name": "deck.pptx", "path": str(self.directory / "deck.pptx"), "text": ""}])
        with FakeHost(decide=judging(dict.fromkeys([INVENTED, WRONG_DAY], "claim"))) as host:
            self.write_by_script("memo.docx", INVENTED, WRONG_DAY)
            notes = self.notes("memo.docx")
        self.assertEqual(judged_texts(host), [WRONG_DAY])
        self.assertNotIn(INVENTED, notes[0])

    def test_the_judge_reads_the_company_profile_the_task_recorded_or_asks_for_it(self):
        profile = self.write("company-profile.json", COMPANY | {"logoImage": "logo.png", "phone": ""})
        self.write_by_script("memo.docx", "발신: 주식회사 예시 총무팀")
        answer = {"result": {}, "files": [{"name": profile, "path": str(self.directory / profile)}]}
        for company in ({"ko": COMPANY}, {}):
            self.work_with(company=company)
            with self.subTest(company=company), FakeHost(decide=judging(), tools={"company_info_get": lambda body: answer}) as host:
                self.notes("memo.docx")
                self.assertEqual(host.requests_to("decide")[0]["state"]["runtimeFacts"]["company"]["ko"], COMPANY)
            for state in (self.context_path.parent / "office").glob("*.json"):
                state.unlink()


class JudgeTest(unittest.TestCase):
    def test_only_a_claim_at_or_above_the_threshold_is_doubted_as_its_strongest_kind(self):
        given = [{"source": 0.31, "claim": 0.69}, {"claim": 0.7, "source": 0.3}, {"source": 0.2, "claim": 0.35, "mistake": 0.45}]

        def answer(body: dict) -> dict:
            return {"answers": {name: {"choice": "source", "probabilities": probabilities} for name, probabilities in zip(body["questions"], given)}}

        with FakeHost(decide=answer):
            judgment = judge(Sources(), [claim(text) for text in "abc"])
        self.assertEqual([verdict.defect for verdict in judgment.verdicts], ["", "claim", "mistake"])

    def test_many_claims_are_split_into_bounded_calls(self):
        with FakeHost(decide=judging()) as host:
            judge(Sources(), [claim(f"unit {index}") for index in range(claim_kinds.CLAIMS_PER_CALL + 5)])
        self.assertEqual([len(body["questions"]) for body in host.requests_to("decide")], [claim_kinds.CLAIMS_PER_CALL, 5])

    def test_a_missing_answer_is_an_error(self):
        with FakeHost(decide=lambda body: {"answers": {}}), self.assertRaises(script_host.HostFailure):
            judge(Sources(), [claim("x")])

    def test_a_number_found_only_inside_a_longer_number_is_no_copy(self):
        sources = ["2026년 10월 7일까지 접수합니다."]
        self.assertEqual([claim_kinds.is_copied_from(text, sources) for text in ("7", "20", "2026")], [True, False, True])


if __name__ == "__main__":
    unittest.main()
