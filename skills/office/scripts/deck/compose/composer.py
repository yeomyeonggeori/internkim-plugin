from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from core.office_result import ERROR, Issue, IssueKind
from deck.company_template.template import Template
from deck.compose.arrangements import SETTINGS, arrangements_for, chart_kinds
from deck.compose.choice import Candidate, chosen_candidates
from deck.compose.forms import Chart, Outline, Page, Table
from deck.compose.measure import Box, MeasuredPage, deck_document, measured_pages
from deck.compose.named_things import recurring_tones, tone_places, with_one_name_each
from deck.compose.number_writing import can_follow_each_number
from deck.compose.outline import page_place
from deck.compose.sections import AS_TABLE, DeckFrame, Setting, section_markup
from deck.compose.written import with_each_thing_said_once, with_numbers_written_once
from deck.deck_look import DeckLook
from look.palette import can_fill_a_page
from look.variables import RULED


PAGE_TOO_FULL = IssueKind("PAGE_TOO_FULL", ERROR, "a page does not fit, even in its most compact setting", "shorten the text the message names until it takes fewer lines, or move a part to a page of its own")
COLLISION_LEFT = IssueKind("COLLISION_LEFT", ERROR, "two parts of a composed page run into each other", "shorten the text the message names, and report the page")
COMPOSER_ISSUE_KINDS = (PAGE_TOO_FULL, COLLISION_LEFT)
KIND_PLACES = 2
PARTS_OF = {"table": "rows", "chart": "labels", "drawing": "parts"}
MOST_ROOM, KEPT_CLEAR = 30, 8
ROWS_OF_PARTS = ("rows", "stacked", "names", "figure-rows", "step-rows", "step-stacked", "asks", "ask-rows")
FILLING = ("chart-beside", "chart-over", "drawing", "cover", "statement")


@dataclass(frozen=True)
class ComposedDeck:
    outline: Outline
    choices: tuple[Candidate, ...]
    sections: tuple[str, ...]
    measured: tuple[MeasuredPage, ...]
    template: Template | None = None

    @property
    def template_pages(self) -> list[tuple[str, Page]]:
        return [(self.template.page_name(choice.setting.arrangement, page.holds_more_than_words), page) for page, choice in zip(self.outline.pages, self.choices)] if self.template else []

    @property
    def html(self) -> str:
        return deck_document(list(self.sections), self.outline.title)


def settled_outline(outline: Outline) -> Outline:
    return with_each_thing_said_once(with_numbers_written_once(with_one_name_each(outline)))


def page_settings(page: Page, is_cover: bool) -> Iterator[tuple[int, Setting]]:
    for place, arrangement in enumerate(arrangements_for(page, is_cover)):
        for size in SETTINGS:
            for drawn_place, (kind, labels_carry_unit) in enumerate(chart_drawings(page.body)):
                drawn_as = arrangement.replace("chart-beside", "table-beside").replace("chart-over", "table-full") if kind == AS_TABLE else arrangement
                yield place + KIND_PLACES * drawn_place, Setting(drawn_as, size, kind, labels_carry_unit)


def chart_drawings(body: object) -> list[tuple[str, bool]]:
    if not isinstance(body, Chart):
        return [("", True)]
    units = ((True, False) if can_follow_each_number(body.unit) else (False,)) if body.unit else (True,)
    return [*((kind, carries) for kind in chart_kinds(body) for carries in units), (AS_TABLE, True)]


def stretch_of(page: Page, arrangement: str, is_ruled: bool, foot_line: float) -> float:
    return foot_line if arrangement in FILLING else 2 * MOST_ROOM * row_count(page, arrangement, is_ruled)


def page_candidates(outline: Outline, frame: DeckFrame, look: DeckLook, directory: Path) -> list[list[Candidate]]:
    planned = [(number, place, setting) for number, page in enumerate(outline.pages, start=1) for place, setting in page_settings(page, number == 1)]
    sections = [section_markup(outline.pages[number - 1], number, replace(setting, is_measured=True), frame) for number, _, setting in planned]
    options: list[list[Candidate]] = [[] for _ in outline.pages]
    for (number, place, setting), measured in zip(planned, measured_pages(sections, look, directory), strict=True):
        options[number - 1].append(Candidate(setting, place, measured, stretch_of(outline.pages[number - 1], setting.arrangement, frame.grouping == RULED, look.frame.foot_line)))
    return options


def fitting_candidates(candidates: list[Candidate]) -> list[Candidate]:
    fitting = [candidate for candidate in candidates if candidate.fits]
    return [candidate for candidate in fitting if candidate.setting.chart_kind != AS_TABLE] or fitting


def too_full(page: Page, number: int, candidates: list[Candidate]) -> Issue:
    tightest = min(candidates, key=lambda candidate: (candidate.faults, candidate.overflow))
    too_wide = (*tightest.measured.broken_words, *tightest.measured.spilled_texts)
    if too_wide:
        reason = f'"{too_wide[0]}" is wider than its place'
    elif tightest.measured.collisions:
        reason = '"{}" runs into "{}"'.format(*tightest.measured.collisions[0])
    elif tightest.overflow > 0:
        reason = f"its most compact setting ends {round(tightest.overflow)} px under the page's last line, about {round(100 * tightest.overflow / tightest.measured.bottom)}% too much"
    else:
        reason = "a value is wider than its place"
    return PAGE_TOO_FULL.issue(f'page {number} "{page.title}" does not fit: {reason}{what_can_go(page, tightest.measured.tallest_text)}', page_place(number))


def what_can_go(page: Page, tallest: Box | None) -> str:
    if tallest is not None and tallest.lines > 1:
        return f'; "{tallest.text}" stands on {tallest.lines} lines'
    if not page.form:
        return "; its title and its lead share the page"
    return f"; every text stands on one line already, so one of its {PARTS_OF.get(page.form, page.form)} has to go to another page"


def row_count(page: Page, arrangement: str, is_ruled: bool) -> int:
    if arrangement in ROWS_OF_PARTS:
        return len(page.body)
    if arrangement == "grid":
        rows = -(-len(page.body) // (3 if len(page.body) >= 5 else 2))
        return rows - 1 if is_ruled else rows
    if isinstance(page.body, Chart):
        return len(page.body.labels) if arrangement.startswith("table") else 0
    return len(page.body.every_row) if isinstance(page.body, Table) else 0


def with_room(page: Page, candidate: Candidate, is_ruled: bool) -> Setting:
    rows = row_count(page, candidate.setting.arrangement, is_ruled)
    slack = -candidate.overflow - KEPT_CLEAR
    room = min(MOST_ROOM, int(slack / (2 * rows))) if rows and slack > 0 else 0
    return replace(candidate.setting, room=room)


def collisions_left(page: Page, number: int, measured: MeasuredPage) -> list[Issue]:
    issues = [COLLISION_LEFT.issue(f'page {number} "{page.title}": "{first}" runs into "{second}"', page_place(number)) for first, second in measured.collisions]
    if measured.overflow > KEPT_CLEAR:
        issues.append(COLLISION_LEFT.issue(f'page {number} "{page.title}" runs {round(measured.overflow)} px under its last line', page_place(number)))
    return issues


def deck_frame(outline: Outline, look: DeckLook) -> DeckFrame:
    return DeckFrame(outline.title, look.seeds.grouping, tone_places(outline), recurring_tones(outline), can_fill_a_page(look.screen), look.template)


def overfull_pages(outline: Outline, look: DeckLook, directory: Path, refused: set[str | None]) -> list[Issue]:
    kept = [(number, page) for number, page in enumerate(outline.pages, start=1) if page_place(number) not in refused]
    if not kept:
        return []
    settled = settled_outline(Outline(tuple(page for _, page in kept)))
    options = page_candidates(settled, deck_frame(settled, look), look, directory)
    return [too_full(page, number, candidates) for (number, page), candidates in zip(kept, options) if not any(candidate.fits for candidate in candidates)]


def composed_deck(outline: Outline, look: DeckLook, directory: Path) -> tuple[ComposedDeck | None, list[Issue]]:
    settled = settled_outline(outline)
    frame = deck_frame(settled, look)
    options = page_candidates(settled, frame, look, directory)
    overfull = [too_full(page, number, candidates) for number, (page, candidates) in enumerate(zip(settled.pages, options), start=1) if not any(candidate.fits for candidate in candidates)]
    if overfull:
        return None, overfull
    fitting = [fitting_candidates(candidates) for candidates in options]
    choices = chosen_candidates(fitting)
    sections = [section_markup(page, number, with_room(page, choice, frame.grouping == RULED), frame) for number, (page, choice) in enumerate(zip(settled.pages, choices), start=1)]
    measured = measured_pages(sections, look, directory)
    issues = [issue for number, (page, held) in enumerate(zip(settled.pages, measured), start=1) for issue in collisions_left(page, number, held)]
    return ComposedDeck(settled, tuple(choices), tuple(sections), tuple(measured), look.template), issues
