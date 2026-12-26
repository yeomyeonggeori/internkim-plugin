from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from core.office_result import ERROR, Issue, IssueKind
from deck.company_template.template import Template
from deck.compose.arrangements import SETTINGS, arrangements_for, chart_kinds
from deck.compose.choice import Candidate, chosen_candidates
from deck.compose.forms import Chart, Outline, Page, Table
from deck.compose.long_tables import continued_table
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
READ_FROM_AFAR = "; this deck is read from far away, so nothing on it is small and a page holds few words"
KIND_PLACES = 2
PARTS_OF = {"table": "rows", "chart": "labels", "drawing": "parts"}
MOST_ROOM, KEPT_CLEAR = 30, 8
ROWS_OF_PARTS = ("rows", "stacked", "names", "figure-rows", "step-rows", "step-stacked", "asks", "ask-rows")
FILLING = ("chart-beside", "chart-over", "drawing", "cover", "statement")
Measure = Callable[[list[str]], list[MeasuredPage]]


@dataclass(frozen=True)
class Slide:
    page_number: int
    page: Page
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class PlacedOutline:
    look: DeckLook
    directory: Path
    slides: tuple[Slide, ...] = ()
    overfull: tuple[Issue, ...] = ()

    @property
    def slides_of_each_page(self) -> dict[int, int]:
        return dict(Counter(slide.page_number for slide in self.slides))


@dataclass(frozen=True)
class ComposedDeck:
    outline: Outline
    page_numbers: tuple[int, ...]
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


def page_candidates(outline: Outline, frame: DeckFrame, measure: Measure) -> list[list[Candidate]]:
    planned = [(number, place, setting) for number, page in enumerate(outline.pages, start=1) for place, setting in page_settings(page, number == 1)]
    sections = [section_markup(outline.pages[number - 1], number, replace(setting, is_measured=True), frame) for number, _, setting in planned]
    options: list[list[Candidate]] = [[] for _ in outline.pages]
    for (number, place, setting), measured in zip(planned, measure(sections), strict=True):
        options[number - 1].append(Candidate(setting, place, measured, stretch_of(outline.pages[number - 1], setting.arrangement, frame.grouping == RULED, measured.frame.foot_line)))
    return options


def fitting_candidates(candidates: list[Candidate]) -> list[Candidate]:
    fitting = [candidate for candidate in candidates if candidate.fits]
    return [candidate for candidate in fitting if candidate.setting.chart_kind != AS_TABLE] or fitting


def too_full(page: Page, number: int, candidates: list[Candidate], is_read_from_afar: bool) -> Issue:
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
    return PAGE_TOO_FULL.issue(f'page {number} "{page.title}" does not fit: {reason}{what_can_go(page, tightest.measured.tallest_text)}{READ_FROM_AFAR if is_read_from_afar else ""}', page_place(number))


def what_can_go(page: Page, tallest: Box | None) -> str:
    if tallest is not None and tallest.lines > 1:
        return f'; "{tallest.text}" stands on {tallest.lines} lines'
    if not page.form:
        return "; its title and its lead share the page"
    return f"; every text stands on one line already, so one of its {PARTS_OF.get(page.form, page.form)} has to go to another page"


def row_count(page: Page, arrangement: str, is_ruled: bool) -> int:
    if arrangement in ROWS_OF_PARTS:
        return len(page.body)
    if arrangement == "name-grid":
        return -(-len(page.body) // 2)
    if arrangement == "grid":
        rows = -(-len(page.body) // (3 if len(page.body) >= 5 else 2))
        return rows - 1 if is_ruled else rows
    if isinstance(page.body, Chart):
        return len(page.body.labels) if arrangement.startswith("table") else 0
    return len(page.body.shown_places) if isinstance(page.body, Table) else 0


def room_left(page: Page, candidate: Candidate, is_ruled: bool) -> int:
    rows = row_count(page, candidate.setting.arrangement, is_ruled)
    slack = -candidate.overflow - KEPT_CLEAR
    return min(MOST_ROOM, int(slack / (2 * rows))) if rows and slack > 0 else 0


def collisions_left(page: Page, number: int, measured: MeasuredPage) -> list[Issue]:
    issues = [COLLISION_LEFT.issue(f'page {number} "{page.title}": "{first}" runs into "{second}"', page_place(number)) for first, second in measured.collisions]
    if measured.overflow > KEPT_CLEAR:
        issues.append(COLLISION_LEFT.issue(f'page {number} "{page.title}" runs {round(measured.overflow)} px under its last line', page_place(number)))
    return issues


def deck_frame(outline: Outline, look: DeckLook) -> DeckFrame:
    return DeckFrame(outline.title, look.seeds.grouping, tone_places(outline), recurring_tones(outline), can_fill_a_page(look.screen), look.template, not look.is_read_from_afar)


def placed_outline(outline: Outline, look: DeckLook, directory: Path, refused: frozenset[int] = frozenset()) -> PlacedOutline:
    numbers = [number for number in range(1, len(outline.pages) + 1) if number not in refused]
    if not numbers:
        return PlacedOutline(look, directory)
    settled = settled_outline(Outline(tuple(outline.pages[number - 1] for number in numbers)))
    frame, measure = deck_frame(settled, look), partial(measured_pages, look=look, directory=directory)
    slides, overfull = [], []
    for number, page, candidates in zip(numbers, settled.pages, page_candidates(settled, frame, measure), strict=True):
        placed = page_slides(page, number, candidates, frame, measure)
        slides += placed
        overfull += [] if placed else [too_full(page, number, candidates, look.is_read_from_afar)]
    return PlacedOutline(look, directory, tuple(slides), tuple(overfull))


def page_slides(page: Page, number: int, candidates: list[Candidate], frame: DeckFrame, measure: Measure) -> list[Slide]:
    fitting = fitting_candidates(candidates)
    if fitting:
        return [Slide(number, page, tuple(fitting))]
    parts = continued_table(page, number, candidates, frame, measure) if isinstance(page.body, Table) else []
    return [Slide(number, part, (candidate,)) for part, candidate in parts]


def shared_rooms(slides: tuple[Slide, ...], choices: list[Candidate], is_ruled: bool) -> dict[int, int]:
    rooms: dict[int, int] = {}
    for slide, choice in zip(slides, choices, strict=True):
        room = room_left(slide.page, choice, is_ruled)
        rooms[slide.page_number] = min(room, rooms.get(slide.page_number, room))
    return rooms


def composed_deck(placed: PlacedOutline) -> tuple[ComposedDeck, list[Issue]]:
    slides = placed.slides
    shown = Outline(tuple(slide.page for slide in slides))
    frame = deck_frame(shown, placed.look)
    choices = chosen_candidates([list(slide.candidates) for slide in slides])
    rooms = shared_rooms(slides, choices, frame.grouping == RULED)
    sections = [section_markup(slide.page, number, replace(choice.setting, room=rooms[slide.page_number]), frame) for number, (slide, choice) in enumerate(zip(slides, choices), start=1)]
    measured = measured_pages(sections, placed.look, placed.directory)
    issues = [issue for slide, held in zip(slides, measured, strict=True) for issue in collisions_left(slide.page, slide.page_number, held)]
    return ComposedDeck(shown, tuple(slide.page_number for slide in slides), tuple(choices), tuple(sections), tuple(measured), placed.look.template), issues
