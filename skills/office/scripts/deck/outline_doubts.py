from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import json

from charts.numbers import chart_number
from core.office_result import ERROR, Issue, IssueKind
from deck.compose.forms import Chart, Figure, Item, Outline, Page
from deck.compose.outline import SAID_TWICE, named_parts, refusal
from deck.deck_decisions import read_state, write_state
from host import script_host
from schemas.claims import sentences


CHART_CONTRADICTED = IssueKind("CHART_CONTRADICTED", ERROR, "a page says of its chart what the chart's own values do not show", "correct the sentence, or the values where they are the ones that are wrong")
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


@dataclass(frozen=True)
class Doubt:
    shown: dict
    question: Question
    issue: Issue

    @property
    def mark(self) -> str:
        return json.dumps(self.shown, ensure_ascii=False, sort_keys=True)


def outline_doubt_issues(outline: Outline, may_ask: bool) -> list[Issue]:
    if not may_ask or not script_host.is_present():
        return []
    asked = set((read_state(ASKED_FILE) or {}).get("asked") or ())
    doubts = [doubt for number, page in enumerate(outline.pages, start=1) for doubt in page_doubts(page, number) if doubt.mark not in asked]
    batches = [doubts[start:start + QUESTIONS_PER_CALL] for start in range(0, len(doubts), QUESTIONS_PER_CALL)]
    try:
        refused = [issue for batch in batches for issue in refused_issues(batch)]
    except (script_host.HostFailure, script_host.HostUnavailable):
        return []
    if doubts:
        write_state(ASKED_FILE, {"asked": sorted(asked | {doubt.mark for doubt in doubts})})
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
    if isinstance(page.body, Chart):
        yield from chart_doubts(page, page.body, number)
    for _, parts in named_parts(page):
        yield from text_doubts(page, parts, number)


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


def head_of(part: Item | Figure) -> tuple[str, str]:
    if isinstance(part, Figure):
        return f"{part.value} {part.label}", "write what the number stands against or was worked out from, or leave the text out"
    return f"{part.when} {part.head}".strip(), "write what the request says beyond the title and the head, or what follows from it for this audience; where nothing does, leave out every text of the page, or join the page with another"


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
