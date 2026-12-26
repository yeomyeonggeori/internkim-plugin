from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
import json

from charts.numbers import chart_number
from core.office_result import ERROR, Issue, IssueKind
from deck.compose.forms import Chart, Figure, Item, Outline, Page
from deck.compose.outline import SAID_TWICE, named_parts, refusal
from deck.compose.written import HEADS_THAT_MAY_GO, adds_a_word, texts_in
from deck.deck_decisions import read_state, write_state
from delivery.attachment_text import attachment_tables
from delivery.data_gaps import gaps_in
from host import script_host
from host.task_context import Attachment, load_task_context
from schemas.claims import sentences


CHART_CONTRADICTED = IssueKind("CHART_CONTRADICTED", ERROR, "a page says of its chart what the chart's own values do not show", "correct the sentence, or the values where they are the ones that are wrong")
PICTURE_MISSING = IssueKind("PICTURE_MISSING", ERROR, "a page points at a picture it does not hold", "say in words what the picture would show, or leave the sentence out")
COUNT_DIFFERS = IssueKind("COUNT_DIFFERS", ERROR, "a title or a lead announces a number of things and the page shows another number of them", "show each thing it counts as a part of its own, or correct the number")
GAP_UNSAID = IssueKind("GAP_UNSAID", ERROR, "the deck works figures out from data that lacks values, and does not say so", "say in the caveat of a page whose figure it touches which rows the figure leaves out, and leave the same rows out on every page")
HEADS_ON_THEIR_OWN = (*HEADS_THAT_MAY_GO, "figures")
DOUBT_ISSUE_KINDS = (CHART_CONTRADICTED, PICTURE_MISSING, COUNT_DIFFERS, GAP_UNSAID)
SHOWS_SOMETHING = ("chart", "drawing", "table")
ASKED_FILE = "outline-doubts.json"
QUESTIONS_PER_CALL = 60
ABOUT = "said holds sentences of one presentation. A chart holds the values as they are drawn; a title stands over the page, a head is the name of a point on it, and its text is what stands under the head."


@dataclass(frozen=True)
class Question:
    wording: str
    answers: dict[str, str]
    refused: str
    refused_from: float


AGAINST_ITS_CHART = Question(
    "Compare said.{key}.sentence with the values of said.{key}.chart. Do the values show what it says, or otherwise? Choose contradicts only when you can name the values that show otherwise. Do not judge wording, tone, or whether it is a good sentence.",
    {
        "agrees": "the values show it, or allow it when it is read loosely: rounded, about, nearly, clearly",
        "elsewhere": "it speaks of something these values do not hold: a cause, a consequence, a plan, another period or another subject",
        "contradicts": "the values show otherwise: another direction, another highest or lowest, another order, another size of the change, or another count of rises and falls",
    },
    "contradicts",
    0.5,
)
BEYOND_ITS_HEAD = Question(
    "A reader has read said.{key}.title, the title of the page, and said.{key}.head. Does said.{key}.text tell this reader anything new?",
    {
        "adds": "it adds something: a detail, a number, a time, a place, a condition, a way of doing it, a reason, a comparison or a consequence that neither the title nor the head holds",
        "repeats": "it says again as a sentence what the title and the head hold already, and this reader learns nothing from it",
    },
    "repeats",
    0.85,
)


IN_THE_TITLE = Question(
    "A reader has read said.{key}.title, the title of a page. The next thing on the page is said.{key}.head, with nothing under it. Does said.{key}.head tell this reader anything new?",
    {
        "adds": "it adds something the title does not hold: another fact, a name, a number, a condition, an act to do, or a more exact form of what the title says roughly",
        "repeats": "it says the title again, whole or in part, in the same or other words, and this reader learns nothing from it",
    },
    "repeats",
    0.95,
)
UNDER_THE_TITLE = replace(IN_THE_TITLE, refused_from=0.88)
AT_A_PICTURE = Question(
    "said.{key}.texts are the texts of a page that shows words alone: no photo, no diagram, no map, no chart. Do they send the reader to a picture on this page or in this presentation, as something to look at?",
    {
        "none": "no: they may speak of pictures, photos or maps as a subject, as something people make, bring, bought or will see elsewhere",
        "missing": "yes: they tell the reader to look at, compare or read off a photo, a diagram, a map or a chart, or explain how one is drawn, as if it stood here",
    },
    "missing",
    0.5,
)

ANNOUNCED = Question(
    "said.{key}.title and said.{key}.lead stand over a page, said.{key}.parts are the parts shown under it, and said.{key}.shown is how many they are. Does the title or the lead announce how many of these parts there are, and is that number said.{key}.shown?",
    {
        "silent": "neither announces a number of parts: they have no number, or their number counts or measures something else, such as people, money, days, a share, a year, or things of which the parts are only some",
        "agrees": "one of them announces how many parts follow, and that many are shown",
        "differs": "one of them announces how many parts follow, such as five rules or three reasons, and another number of them is shown",
    },
    "differs",
    0.5,
)

LEFT_UNSAID = Question(
    "said.{key}.gaps tell which values are missing in the data this presentation was made from, and said.{key}.texts are all its texts. Does a text give a number worked out from a column with missing values, and does a text say that some are missing?",
    {
        "unused": "no text gives a number that was counted, summed, averaged or divided from a column named in the gaps; a target, a plan or a mention of what is measured is no such number",
        "said": "a text says, in any wording, that a value or a record is missing, that something was left out of a figure, or how many of the records a figure covers",
        "silent": "a text gives a number worked out from a column named in the gaps, or per unit of it, and no text says that anything is missing or left out",
    },
    "silent",
    0.6,
)


@dataclass(frozen=True)
class Doubt:
    shown: dict
    question: Question
    issue: Issue
    asked_once_as: str = ""

    @property
    def mark(self) -> str:
        return self.asked_once_as or json.dumps(self.shown, ensure_ascii=False, sort_keys=True)


def outline_doubt_issues(outline: Outline, may_ask: bool) -> list[Issue]:
    if not may_ask or not script_host.is_present():
        return []
    asked = set((read_state(ASKED_FILE) or {}).get("asked") or ())
    doubts = [doubt for number, page in enumerate(outline.pages, start=1) for doubt in page_doubts(page, number) if doubt.mark not in asked]
    unasked = unasked_attachments(asked)
    doubts += [doubt for attachment in unasked for doubt in gap_doubts(outline, attachment)]
    batches = [doubts[start:start + QUESTIONS_PER_CALL] for start in range(0, len(doubts), QUESTIONS_PER_CALL)]
    try:
        refused = [issue for batch in batches for issue in refused_issues(batch)]
    except (script_host.HostFailure, script_host.HostUnavailable):
        return []
    if doubts or unasked:
        write_state(ASKED_FILE, {"asked": sorted(asked | {doubt.mark for doubt in doubts} | set(map(gap_mark, unasked)))})
    return refused


def refused_issues(doubts: list[Doubt]) -> list[Issue]:
    keyed = {f"sentence{place}": doubt for place, doubt in enumerate(doubts)}
    state = {"about": ABOUT, "said": {key: doubt.shown for key, doubt in keyed.items()}}
    questions = {key: script_host.choice_question(doubt.question.wording.format(key=key), doubt.question.answers) for key, doubt in keyed.items()}
    answers = script_host.decide(state, questions).get("answers") or {}
    return [doubt.issue for key, doubt in keyed.items() if is_refused(answers.get(key), doubt.question)]


def is_refused(answer: object, question: Question) -> bool:
    probabilities = answer.get("probabilities") if isinstance(answer, dict) else None
    return float((probabilities or {}).get(question.refused) or 0) >= question.refused_from


def page_doubts(page: Page, number: int) -> Iterator[Doubt]:
    yield from repeated_lead(page, number)
    if isinstance(page.body, Chart):
        yield from chart_doubts(page, page.body, number)
    for form, parts in named_parts(page):
        yield from count_doubts(page, parts, number)
        yield from text_doubts(page, parts, number)
        yield from repeated_heads(page, form, parts, number)
    if page.form not in SHOWS_SOMETHING and not page.photo:
        yield from picture_doubts(page, number)


def chart_doubts(page: Page, chart: Chart, number: int) -> Iterator[Doubt]:
    facts = chart_facts(chart)
    for sentence in (page.title, *sentences(page.lead), *sentences(chart.reading)):
        problem = f'says "{sentence}", and the values of its chart show otherwise: {drawn_values(chart)}'
        yield Doubt({"sentence": sentence, "chart": facts}, AGAINST_ITS_CHART, refusal(CHART_CONTRADICTED, number, page.title, problem))


def text_doubts(page: Page, parts: tuple[Item | Figure, ...], number: int) -> Iterator[Doubt]:
    for part in parts:
        head, advice = head_of(part)
        if part.text:
            yield Doubt({"title": page.title, "head": head, "text": part.text}, BEYOND_ITS_HEAD, refusal(SAID_TWICE, number, page.title, f'says under "{head}" only what that or the title says already: "{part.text}"', advice))


def repeated_heads(page: Page, form: str, parts: tuple[Item | Figure, ...], number: int) -> Iterator[Doubt]:
    for part in parts:
        head, _ = head_of(part)
        if form in HEADS_ON_THEIR_OWN and not part.text and stays_on_the_page(part, page.title):
            problem = f'shows "{head}" with nothing under it, and the title says that already'
            yield Doubt({"title": page.title, "head": head}, IN_THE_TITLE, refusal(SAID_TWICE, number, page.title, problem, "let the title say what the facts of the page come to together, or write under this one what the title does not hold; keep every fact"))


def count_doubts(page: Page, parts: tuple[Item | Figure, ...], number: int) -> Iterator[Doubt]:
    if parts:
        shown = {"title": page.title, "lead": page.lead, "parts": [head_of(part)[0] for part in parts], "shown": len(parts)}
        yield Doubt(shown, ANNOUNCED, refusal(COUNT_DIFFERS, number, page.title, f"announces a number of things in its title or lead, and {len(parts)} are shown under it"))


def stays_on_the_page(part: Item | Figure, title: str) -> bool:
    return isinstance(part, Figure) or adds_a_word(part.head, title)


def repeated_lead(page: Page, number: int) -> Iterator[Doubt]:
    for sentence in sentences(page.lead):
        yield Doubt({"title": page.title, "head": sentence}, UNDER_THE_TITLE, refusal(SAID_TWICE, number, page.title, f'says in its lead only what the title says: "{sentence}"', "leave that sentence out, or give the lead what the title cannot hold"))
    for sentence in sentences(page.caveat):
        yield Doubt({"title": f"{page.title} {page.lead}".strip(), "head": sentence}, UNDER_THE_TITLE, refusal(SAID_TWICE, number, page.title, f'says in its caveat only what its title or its lead says: "{sentence}"', "leave the caveat out, or write the limit or the basis the page does not give yet"))


def unasked_attachments(asked: set[str]) -> list[Attachment]:
    context = load_task_context()
    return [attachment for attachment in context.attachments if attachment.is_current and gap_mark(attachment) not in asked] if context else []


def gap_mark(attachment: Attachment) -> str:
    return f"gaps in {attachment.name}"


def gap_doubts(outline: Outline, attachment: Attachment) -> Iterator[Doubt]:
    gaps = list(map(str, gaps_in(attachment_tables(attachment))))
    if gaps:
        texts = [text for page in outline.pages for text in texts_in(replace(page, notes="")) if text]
        issue = GAP_UNSAID.issue(f"{'; '.join(gaps)}. The deck works figures out from this data and no page says what became of these rows", "outline")
        yield Doubt({"gaps": gaps, "texts": texts}, LEFT_UNSAID, issue, gap_mark(attachment))


def picture_doubts(page: Page, number: int) -> Iterator[Doubt]:
    texts = [text for text in texts_in(replace(page, notes="", space="")) if text]
    yield Doubt({"texts": texts}, AT_A_PICTURE, refusal(PICTURE_MISSING, number, page.title, "sends the reader to a picture, and the page holds words alone"))


def head_of(part: Item | Figure) -> tuple[str, str]:
    if isinstance(part, Figure):
        return f"{part.value} {part.label}", "write what the number stands against or was worked out from, or leave the text out"
    return f"{part.when} {part.head}".strip(), "write what the request says beyond the title and the head, or what follows from it for this audience, or leave this text out"


def drawn_values(chart: Chart) -> str:
    lines = [", ".join(f"{label} {value}" for label, value in zip(chart.labels, series.values)) for series in chart.series]
    return "; ".join(f"{series.name}: {line}" if series.name else line for series, line in zip(chart.series, lines))


def chart_facts(chart: Chart) -> dict:
    return {"unit": chart.unit, "series": {series.name or f"series {place}": series_facts(chart, [chart_number(value) or 0 for value in series.values]) for place, series in enumerate(chart.series, start=1)}}


def series_facts(chart: Chart, values: list[float]) -> dict:
    ranked = sorted(zip(values, chart.labels), reverse=True)
    steps = {f"{label} to {following}": round(after - before, 4) for label, following, before, after in zip(chart.labels, chart.labels[1:], values, values[1:])}
    facts = {"values": dict(zip(chart.labels, values)), "highest": ranked[0][1], "lowest": ranked[-1][1], "total": round(sum(values), 4)}
    return facts | ({"changeFromOneToTheNext": steps} if chart.shows == "change" else {})
