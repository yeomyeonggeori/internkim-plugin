# Adapted from GenOffice packages/pipelines/src/slides/outline.ts (Apache-2.0, Copyright 2026 Mainfunc, Inc.); see NOTICE.
from __future__ import annotations

from dataclasses import dataclass
import json
import pathlib
import re

from core.figure_phrase import NUMBER, figure_phrase
from core.office_result import ERROR, WARNING, Issue, IssueKind
from core.text_checks import PLACEHOLDER_LEFT, PLACEHOLDER_PATTERN
from charts.numbers import chart_number
from deck.chart_data import with_unit
from deck.planned_drawing import OutlineDrawing, drawing_problems, listed, outline_drawing, text_of, texts_of, written_number
from deck.wording import said_share
from powerpoint.definitions import SLIDE_COUNT_MISMATCH


SIGNED_CURRENCY = re.compile(r"(?P<sign>[-+−±]?)\s*(?P<currency>\D*?)\s*(?P<digits>\d.*)")
APART_FIELDS = ("unit", "qualifier")
UNGROUPED_PATTERN = re.compile(r"(?<![\d.,:])\d{4,}")
YEAR_DIGITS = 4
YEARS = range(1900, 2101)
PAGE_TYPES = ("cover", "content", "data", "closing")
BODY_TYPES = ("content", "data")
ASKS_ATTRIBUTE = "data-asks"
ASKS_MAXIMUM = 3
SAID_BY_THE_ASKS_SHARE = 0.5
SIGNS_OF_UNITS = {"dollar": "$", "dollars": "$", "euro": "€", "euros": "€", "yen": "¥", "percent": "%", "degree": "°", "degrees": "°"}
AMBIGUOUS_UNITS = {"pound", "pounds"}
MEASURED_NUMBER_PATTERN = re.compile(rf"[$€£¥₩]\s?\d(?:[\d,.]*\d)?|\d(?:[\d,.]*\d)?\s?(?:[%‰°]|[조억만천백]*\s?원|(?:{'|'.join((*SIGNS_OF_UNITS, *sorted(AMBIGUOUS_UNITS)))})\b)", re.IGNORECASE)

OUTLINE_INVALID = IssueKind("OUTLINE_INVALID", ERROR, "outline.json is not the outline shape", 'write {"core_hook": "...", "pages": [{"title": "...", "type": "cover", "brief": ["..."], "arrangement": "..."}]} as office guide design shows')
OUTLINE_INCOMPLETE = IssueKind("OUTLINE_INCOMPLETE", ERROR, "the outline lacks a value every deck needs", "add the value the message names")
PHOTO_NOT_LISTED = IssueKind("PHOTO_NOT_LISTED", ERROR, "an outline page plans a photo that is not one of the images office guide design lists", "use a path office guide design lists, or plan the page without a photo")
FIGURE_INVALID = IssueKind("FIGURE_INVALID", ERROR, "an outline figure lacks its label or one number with its unit as its value", 'write each figure as {"label": "what it measures", "value": "about $61,000"}, the value as it is read: one number, its unit and the word that qualifies it; a figure of a chart with several series names it in "series"')
OUTLINE_ORDER = IssueKind("OUTLINE_ORDER", WARNING, "the first page is not a cover or the last page is not a closing page", "open with a cover and end with the decision or next step, unless the request asks otherwise")
OUTLINE_ISSUE_KINDS = (OUTLINE_INVALID, OUTLINE_INCOMPLETE, FIGURE_INVALID, PHOTO_NOT_LISTED, OUTLINE_ORDER)


@dataclass(frozen=True)
class OutlineFigure:
    label: str
    value: str
    unit: str = ""
    series: str = ""
    qualifier: str = ""
    lead: bool = False
    apart: tuple[str, ...] = ()

    @property
    def number(self) -> float | None:
        return chart_number(self.value)

    @property
    def amount(self) -> str:
        return with_unit(self.value, self.unit)

    @property
    def phrase(self) -> str:
        return " ".join(part for part in (self.qualifier, self.amount) if part)

    def shown(self) -> str:
        return " ".join(part for part in (self.label, self.series, self.phrase) if part)

    def to_json(self) -> dict:
        return {"label": self.label, "value": self.phrase} | ({"series": self.series} if self.series else {}) | ({"lead": True} if self.lead else {})


@dataclass(frozen=True)
class OutlinePage:
    title: str
    type: str
    brief: tuple[str, ...]
    photos: tuple[str, ...]
    arrangement: str = ""
    figures: tuple[OutlineFigure, ...] = ()
    drawing: OutlineDrawing | None = None
    asks: tuple[str, ...] | None = None

    @property
    def lead(self) -> OutlineFigure | None:
        if self.asks:
            return None
        marked = [figure for figure in self.figures if figure.lead]
        titled = marked or figures_in_title(self)
        return titled[0] if len(titled) == 1 else self.figures[0] if len(self.figures) == 1 else None

    def texts(self) -> tuple[str, ...]:
        drawn = self.drawing.texts() if self.drawing else ()
        return (self.title, *(self.asks or ()), *self.brief, *(text for figure in self.figures for text in (figure.shown(), figure.amount, figure.value)), *drawn)

    def figure(self, series: str, label: str) -> OutlineFigure | None:
        return next((figure for figure in self.figures if (figure.series, figure.label) == (series, label)), None)

    def to_json(self) -> dict:
        return {"title": self.title, "type": self.type, "brief": list(self.brief), "figures": [figure.to_json() for figure in self.figures], "photos": list(self.photos), "arrangement": self.arrangement} | ({"drawing": self.drawing.to_json()} if self.drawing else {}) | ({"asks": list(self.asks)} if self.asks is not None else {})


@dataclass(frozen=True)
class Outline:
    core_hook: str
    pages: tuple[OutlinePage, ...]

    def to_json(self) -> dict:
        return {"core_hook": self.core_hook, "pages": [page.to_json() for page in self.pages]}


def page_location(index: int) -> str:
    return f"outline page {index + 1}"


def read_outline(path: pathlib.Path) -> tuple[Outline | None, list[Issue]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as reason:
        return None, [OUTLINE_INVALID.issue(f"{path.name} cannot be read as JSON: {reason}", path.name)]
    if not isinstance(document, dict) or not isinstance(document.get("pages"), list) or not document["pages"]:
        return None, [OUTLINE_INVALID.issue(f'{path.name} has no "pages" list', path.name)]
    return Outline(text_of(document.get("core_hook")), tuple(outline_page(entry) for entry in document["pages"])), []


def outline_page(entry: object) -> OutlinePage:
    fields = entry if isinstance(entry, dict) else {}
    figures = tuple(outline_figure(figure) for figure in listed(fields.get("figures")))
    asks = texts_of(fields["asks"]) if "asks" in fields else None
    return OutlinePage(text_of(fields.get("title")), text_of(fields.get("type")), texts_of(fields.get("brief")), texts_of(fields.get("photos")), text_of(fields.get("arrangement")), figures, outline_drawing(fields.get("drawing")), asks)


def signed_unit(unit: str) -> str:
    first, space, rest = unit.strip().partition(" ")
    return f"{SIGNS_OF_UNITS.get(first.casefold(), first)}{space}{rest}"


def outline_figure(entry: object) -> OutlineFigure:
    fields = entry if isinstance(entry, dict) else {}
    phrase = figure_phrase(written_number(fields.get("value")))
    value, currency = value_and_currency(phrase.number)
    apart = tuple(name for name in APART_FIELDS if fields.get(name))
    return OutlineFigure(text_of(fields.get("label")), value, signed_unit(f"{currency}{phrase.unit}"), text_of(fields.get("series")), phrase.qualifier, fields.get("lead") is True, apart)


def value_and_currency(number: str) -> tuple[str, str]:
    match = SIGNED_CURRENCY.fullmatch(number) if NUMBER.fullmatch(number) else None
    return (f"{match['sign']}{match['digits']}", match["currency"]) if match else (number, "")


def write_outline(path: pathlib.Path, outline: Outline) -> None:
    path.write_text(json.dumps(outline.to_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def outline_issues(outline: Outline, listed_photos: set[str], requested_page_count: int | None) -> list[Issue]:
    issues = [] if outline.core_hook else [OUTLINE_INCOMPLETE.issue('"core_hook" is missing: one sentence with tension, a number or a counter-intuitive contrast, from the request', "outline")]
    for index, page in enumerate(outline.pages):
        issues += page_issues(index, page, listed_photos)
    issues += placeholder_issues(outline)
    issues += count_issues(outline, requested_page_count)
    return issues + order_issues(outline)


def page_issues(index: int, page: OutlinePage, listed_photos: set[str]) -> list[Issue]:
    location = page_location(index)
    missing = [name for name, value in (("title", page.title), ("brief", page.brief), ("arrangement", page.arrangement)) if not value]
    issues = [OUTLINE_INCOMPLETE.issue(f'{location} has no "{name}"', location) for name in missing]
    if page.type not in PAGE_TYPES:
        issues.append(OUTLINE_INCOMPLETE.issue(f'{location} "type" is "{page.type}"; it is one of {", ".join(PAGE_TYPES)}', location))
    issues += drawing_issues(location, page) + ask_issues(location, page) + lead_issues(location, page) + figure_issues(location, page)
    unlisted = [photo for photo in page.photos if photo not in listed_photos]
    return issues + [PHOTO_NOT_LISTED.issue(f"{location} plans {photo}, which office guide design does not list", location) for photo in unlisted]


def drawing_issues(location: str, page: OutlinePage) -> list[Issue]:
    problems = drawing_problems(page.drawing) if page.drawing else []
    return [OUTLINE_INCOMPLETE.issue(f'{location} "drawing" {"; it ".join(problems)}', location)] if problems else []


def ask_issues(location: str, page: OutlinePage) -> list[Issue]:
    if page.type == "closing" and page.asks is None:
        return [OUTLINE_INCOMPLETE.issue(f'{location} has no "asks": the one to {ASKS_MAXIMUM} things the audience is asked to decide or do, one short line each, or [] when it is asked for nothing', location)]
    if len(page.asks or ()) > ASKS_MAXIMUM:
        return [OUTLINE_INCOMPLETE.issue(f'{location} asks for {len(page.asks)} things; at most {ASKS_MAXIMUM} can be the largest text of a page, and the rest goes into its brief', location)]
    if said_share(page.title, list(page.asks or ())) >= SAID_BY_THE_ASKS_SHARE:
        return [OUTLINE_INCOMPLETE.issue(f'{location} title "{page.title}" says what its asks say; the asks are read right under it, so let the title say why it is worth doing or what it changes', location)]
    return []


def figures_in_title(page: OutlinePage) -> list[OutlineFigure]:
    return [figure for figure in page.figures if figure.value and re.search(rf"(?<![\d.,]){re.escape(figure.value)}(?!\d|[.,]\d)", page.title)]


def lead_issues(location: str, page: OutlinePage) -> list[Issue]:
    marked, titled = [figure for figure in page.figures if figure.lead], figures_in_title(page)
    if len(marked) > 1:
        return [FIGURE_INVALID.issue(f'{location} marks {len(marked)} figures "lead"; one figure is the one its title is about', location)]
    if marked and titled and marked[0] not in titled:
        return [FIGURE_INVALID.issue(f'{location} leads with {marked[0].shown()}, but its title states {titled[0].amount}; the figure set large is the one the title is about', location)]
    measured = [match.group() for match in MEASURED_NUMBER_PATTERN.finditer(page.title)]
    if page.figures and measured and not titled:
        return [FIGURE_INVALID.issue(f'{location} states {measured[0]} in its title and none of its figures is that number: add it to the figures and lead with it, or give the page the title its figures prove', location)]
    return []


def is_ungrouped(figure: OutlineFigure) -> bool:
    whole = UNGROUPED_PATTERN.search(figure.value)
    return whole is not None and (len(whole.group()) > YEAR_DIGITS or bool(figure.unit) and int(whole.group()) not in YEARS)


def figure_issues(location: str, page: OutlinePage) -> list[Issue]:
    issues = []
    for figure in page.figures:
        is_ambiguous = figure.unit.partition(" ")[0].casefold() in AMBIGUOUS_UNITS
        problems = [problem for problem, is_missing in ((f'"{figure.unit}" is written "£" for money or "lb" for weight', is_ambiguous), ("no label", not figure.label), (f'value "{figure.value}" is not one number with its unit', not NUMBER.fullmatch(figure.value)), (f'{" and ".join(figure.apart)} given apart; the value holds the whole phrase', bool(figure.apart)), (f'value "{figure.value}" has no thousands separator, so the page would show it without one', is_ungrouped(figure))) if is_missing]
        if problems:
            issues.append(FIGURE_INVALID.issue(f"{location} figure {figure.label or figure.value or '?'}: {', '.join(problems)}", location))
    keys = [(figure.series, figure.label) for figure in page.figures]
    repeated = sorted({label for series, label in keys if keys.count((series, label)) > 1})
    return issues + [FIGURE_INVALID.issue(f'{location} names the figure "{label}" twice; give each figure its own label, or its series', location) for label in repeated]


def placeholder_issues(outline: Outline) -> list[Issue]:
    issues = []
    for index, page in enumerate(outline.pages):
        found = sorted({match for text in (page.title, *page.brief) for match in PLACEHOLDER_PATTERN.findall(text)})
        if found:
            issues.append(PLACEHOLDER_LEFT.issue(f"{page_location(index)} still holds {', '.join(found)}", page_location(index), suggestion="take every figure and name from the request or its attachments; leave out what they do not state"))
    return issues


def count_issues(outline: Outline, requested_page_count: int | None) -> list[Issue]:
    if requested_page_count is None or requested_page_count == len(outline.pages):
        return []
    return [SLIDE_COUNT_MISMATCH.issue(f"the outline has {len(outline.pages)} pages, but {requested_page_count} were requested", "outline")]


def order_issues(outline: Outline) -> list[Issue]:
    pages = outline.pages
    issues = [] if pages[0].type == "cover" else [OUTLINE_ORDER.issue("the first page is not a cover", page_location(0))]
    if len(pages) > 2 and pages[-1].type != "closing":
        issues.append(OUTLINE_ORDER.issue("the last page is not a closing page", page_location(len(pages) - 1)))
    return issues

