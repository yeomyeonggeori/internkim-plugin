from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import pathlib
import re

from charts.kinds import KIT_STACKED_CHARTS, is_round_kind, single_slice_problem
from charts.numbers import chart_number, split_chart_list
from core.office_result import ERROR, WARNING, Issue, IssueKind
from core.office_schema import closest_name, names_suggestion
from core.text_checks import PLACEHOLDER_LEFT, PLACEHOLDER_PATTERN
from deck.chart_data import axis_unit_texts, chart_series, series_axes
from deck.deck_claims import FIGURE_ATTRIBUTE
from deck.deck_kit import chart_types
from deck.deck_source import Element, find_all, normalized_text, visible_text
from deck.outline import OutlinePage
from deck.page_styles import STYLE_NOT_ARRANGEMENT, arrangement_issues
from deck.resource_inlining import resolve_resource_path
from deck.wording import words_of


DONUT_SLICE_MAXIMUM = 8
CONTENT_TAGS = {"img", "figure", "svg", "table"}
REPEATED_WORDS_MINIMUM = 4
CHART_VALUES_MINIMUM = 3
AXIS_START = 0.0
NUMBER_PATTERN = re.compile(r"\d[\d,.]*")
REPEATED_SHARE = 0.75
COMPARABLE_LENGTH_SHARE = 0.5

SLIDE_WITHOUT_CONTENT = IssueKind("SLIDE_WITHOUT_CONTENT", ERROR, "a page has no visible text, image or chart", "give the page the content its outline entry names")
CHART_DATA_INVALID = IssueKind("CHART_DATA_INVALID", ERROR, "a chart's data attributes do not parse or do not line up", "give data-labels and data-values (or data-series) the same number of plain numbers")
IMAGE_NOT_FOUND = IssueKind("IMAGE_NOT_FOUND", ERROR, "an image is remote or its file does not exist, so the page would show an empty box", "point src at an image office guide design lists, or remove the image")
FIGURE_NOT_IN_OUTLINE = IssueKind("FIGURE_NOT_IN_OUTLINE", ERROR, "a data-figure names no figure of the page's outline entry", "write the figure's place in the entry's figures, starting at 1, or add the figure to outline.json and check it again")
CHART_NOT_FROM_FIGURES = IssueKind("CHART_NOT_FROM_FIGURES", ERROR, "a chart plots a value that is not one of its page's outline figures, or not as the figure states it", "plot the page's outline figures: each data-labels entry is a figure's label, each value that figure's value, data-unit its unit, and a data-series name its series")
CHART_MIXED_UNITS = IssueKind("CHART_MIXED_UNITS", ERROR, "one chart axis plots figures whose units differ, so a count and a share read as one kind of number", "keep one unit per axis: chart the figures that share a unit and show the other apart, such as a KPI for the count beside a chart of the percentages")
PAGE_TITLE_UNBOUND = IssueKind("PAGE_TITLE_UNBOUND", ERROR, "the page does not hold exactly one element with data-title directly in its <section>, where the build writes and places its outline entry's title", "write the title as one empty element directly in the <section>, <h1 data-title></h1>; the build fills in the outline entry's title and sets it where every page has it")
PAGE_DIFFERS_FROM_OUTLINE = IssueKind("PAGE_DIFFERS_FROM_OUTLINE", WARNING, "the page does not show the photo its outline entry plans", "show the photo the entry plans, or take it out of the entry")
TEXT_REPEATED = IssueKind("TEXT_REPEATED", WARNING, "two texts of a page say the same thing in nearly the same words", "keep the one that stands better and drop the other, or let it say what the first does not: the change, the reason or what follows from it, from the outline entry")
CHART_REPEATED = IssueKind("CHART_REPEATED", ERROR, "the title, the text or a table states every value the chart or the measured drawing already writes on itself", "keep the one that shows the point better and take the other out; what stands beside a chart is what its values mean, such as a change, a share or a reason")
CHART_ADDS_NOTHING = IssueKind("CHART_ADDS_NOTHING", ERROR, "a chart of one or two values plots only what the page already states", "take the chart out and give the entry another arrangement: the two numbers beside each other, the one the title is about large, with what made the difference; or the steps, the table or the facts behind it")
PAGE_CHECK_ISSUE_KINDS = (SLIDE_WITHOUT_CONTENT, CHART_DATA_INVALID, CHART_NOT_FROM_FIGURES, CHART_MIXED_UNITS, PAGE_TITLE_UNBOUND, IMAGE_NOT_FOUND, FIGURE_NOT_IN_OUTLINE, CHART_REPEATED, CHART_ADDS_NOTHING, STYLE_NOT_ARRANGEMENT, PAGE_DIFFERS_FROM_OUTLINE, TEXT_REPEATED)


@dataclass(frozen=True)
class Page:
    number: int
    element: Element
    entry: OutlinePage

    @property
    def location(self) -> str:
        return f"page {self.number}"

    def text(self) -> str:
        return normalized_text(" ".join((visible_text(self.element), *(self.entry.asks or ()), *(self.entry.drawing.parts if self.entry.drawing else ()))))

    def images(self) -> list[Element]:
        return [image for image in find_all(self.element, "img") if "data-logo" not in image.attributes]

    def charts(self) -> list[Element]:
        return [figure for figure in find_all(self.element, "figure") if "data-chart" in figure.attributes]


def page_issues(page: Page, directory: pathlib.Path) -> list[Issue]:
    return (
        empty_page_issues(page)
        + chart_issues(page)
        + chart_figure_issues(page)
        + title_issues(page)
        + image_issues(page, directory)
        + placeholder_issues(page)
        + figure_binding_issues(page)
        + repeated_chart_issues(page)
        + arrangement_issues(page.element, page.location)
        + agreement_warnings(page)
        + repetition_warnings(page)
    )


def empty_page_issues(page: Page) -> list[Issue]:
    if page.text() or any(element.tag in CONTENT_TAGS for element in page.element.descendants()):
        return []
    return [SLIDE_WITHOUT_CONTENT.issue(f"{page.location} shows nothing", page.location)]


def chart_issues(page: Page) -> list[Issue]:
    issues = []
    for figure in page.charts():
        chart_type = figure.attributes["data-chart"].strip()
        if chart_type not in chart_types():
            issues.append(CHART_DATA_INVALID.issue(f'{page.location}: data-chart="{chart_type}" is not one of {", ".join(chart_types())}', page.location, suggestion=names_suggestion(chart_type, chart_types())))
            chart_type = closest_name(chart_type, chart_types()) or ""
        issues += [CHART_DATA_INVALID.issue(f"{page.location}: {problem}", page.location) for problem in chart_problems(chart_type, figure.attributes)]
    return issues


def chart_problems(chart_type: str, attributes: dict[str, str]) -> list[str]:
    labels = split_chart_list(attributes.get("data-labels", ""))
    if not labels:
        return ["data-labels is empty"]
    series = chart_series(attributes)
    if isinstance(series, str):
        return [series]
    problems = [series_problem(name or "data-values", values, len(labels)) for name, values in series]
    problems += shape_problems(chart_type, labels, series, attributes.get("data-highlight"))
    return [problem for problem in problems if problem]


def series_problem(name: str, values: list[str], label_count: int) -> str:
    not_numbers = [value for value in values if not is_number(value)]
    if not_numbers:
        return f"{name} holds {', '.join(not_numbers[:3])}, which are not plain numbers; put the unit in data-unit"
    if len(values) != label_count:
        return f"{name} has {len(values)} numbers for {label_count} labels{thousands_hint(values)}"
    return ""


def thousands_hint(values: list[str]) -> str:
    if not any(len(value) == 3 and value.isdigit() for value in values[1:]):
        return ""
    return '; if a comma groups thousands, separate the values with a comma and a space ("1,200, 1,350") or write them without the grouping comma ("1200, 1350")'


def shape_problems(chart_type: str, labels: list[str], series: list[tuple[str, list[str]]], highlight: str | None) -> list[str]:
    problems = []
    names = [name for name, _ in series if name]
    if highlight is not None and highlight.strip() not in (*labels, *names):
        problems.append(f'data-highlight="{highlight}" is not one of the labels or series')
    if chart_type == "combo" and len(series) < 2:
        problems.append("a combo chart takes data-series with the column series first and the line series last")
    if chart_type == "scatter" and len(series) != 2:
        problems.append('a scatter chart takes exactly two series in data-series: the horizontal axis first, then the vertical, such as "Revenue: 12, 30; Margin: 8, 11"')
    if chart_type in KIT_STACKED_CHARTS and any(value < 0 for _, values in series for value in numbers_in(values)):
        problems.append(f"a {chart_type} chart stacks its series, so every value must be zero or more")
    if not is_round_kind(chart_type):
        return problems
    values = numbers_in(series[0][1])
    if len(series) > 1:
        problems.append(f"a {chart_type} chart takes one series in data-values")
    if any(value < 0 for value in values) or sum(values) <= 0:
        problems.append(f"a {chart_type} chart needs positive shares")
    if len(labels) > DONUT_SLICE_MAXIMUM:
        problems.append(f"{len(labels)} slices are too many to read; group the smallest into one")
    return [*problems, single_slice_problem(chart_type, len(labels))]


def chart_figure_issues(page: Page) -> list[Issue]:
    issues = []
    for figure in page.charts():
        problems, units_by_axis = plotted_figure_problems(page.entry, figure.attributes)
        issues += [CHART_NOT_FROM_FIGURES.issue(f"{page.location}: {problem}", page.location) for problem in problems]
        issues += axis_unit_issues(page, figure.attributes, units_by_axis)
    return issues


def plotted_figure_problems(entry: OutlinePage, attributes: dict[str, str]) -> tuple[list[str], dict[int, dict[str, str]]]:
    series = chart_series(attributes)
    if isinstance(series, str):
        return [], {}
    labels = split_chart_list(attributes.get("data-labels", ""))
    axes = series_axes(attributes["data-chart"].strip(), len(series))
    problems, units_by_axis = [], {}
    for (name, values), axis in zip(series, axes):
        for label, value in zip(labels, values):
            figure = entry.figure(name, label)
            if figure is None:
                problems.append(f'"{" ".join(part for part in (label, name) if part)}" is not a figure of this page\'s outline entry; its figures are {listed_figures(entry)}')
            elif chart_number(value) != figure.number:
                problems.append(f'"{label}" plots {value}, but its figure is {figure.value}')
            else:
                units_by_axis.setdefault(axis, {})[figure.shown()] = figure.unit
    return problems, units_by_axis


def listed_figures(entry: OutlinePage) -> str:
    return ", ".join(f"{place} {figure.shown()}" for place, figure in enumerate(entry.figures, start=1)) or "none"


def axis_unit_issues(page: Page, attributes: dict[str, str], units_by_axis: dict[int, dict[str, str]]) -> list[Issue]:
    issues = []
    written = axis_unit_texts(attributes["data-chart"].strip(), attributes.get("data-unit", ""))
    for axis, units in sorted(units_by_axis.items()):
        if len(set(units.values())) > 1:
            issues.append(CHART_MIXED_UNITS.issue(f"{page.location}: one axis plots {', '.join(units)}", page.location))
        elif without_spaces(written[axis]) != without_spaces(next(iter(units.values()))):
            issues.append(CHART_NOT_FROM_FIGURES.issue(f'{page.location}: data-unit gives "{written[axis]}", but the figures it plots are in "{next(iter(units.values()))}"', page.location))
    return issues


def without_spaces(text: str) -> str:
    return "".join(text.split())


def repeated_chart_issues(page: Page) -> list[Issue]:
    stated = values_beside_charts(page)
    plotted = [[chart_number(value) for _, values in series for value in values] for figure in page.charts() if not isinstance(series := chart_series(figure.attributes), str)]
    plotted += [[chart_number(position.at) for position in page.entry.drawing.positions]] if page.entry.drawing and page.entry.drawing.positions else []
    doubled = [values for values in plotted if set(values) - {AXIS_START} <= stated]
    return [(CHART_REPEATED if len(values) >= CHART_VALUES_MINIMUM else CHART_ADDS_NOTHING).issue(f"{page.location}: it plots {listed_values(values)}, and the page states each of them again", page.location) for values in doubled]


def listed_values(values: list[float | None]) -> str:
    return ", ".join(f"{value:g}" for value in values if value is not None)


def numbers_written(text: str) -> set[float]:
    return {value for token in NUMBER_PATTERN.findall(text) if (value := chart_number(token.rstrip(".,"))) is not None}


def values_beside_charts(page: Page) -> set[float]:
    places = {element.attributes[FIGURE_ATTRIBUTE].strip() for element in page.element.descendants() if FIGURE_ATTRIBUTE in element.attributes}
    bound = [figure.number for place, figure in enumerate(page.entry.figures, start=1) if str(place) in places]
    typed = numbers_written(page.entry.title) | numbers_written(visible_text(page.element))
    return typed | {value for value in bound if value is not None}


def title_issues(page: Page) -> list[Issue]:
    count = sum(1 for element in (page.element, *page.element.descendants()) if "data-title" in element.attributes)
    if count != 1:
        return [PAGE_TITLE_UNBOUND.issue(f"{page.location} has {count} elements with data-title", page.location)]
    if not any("data-title" in element.attributes for element in page.element.child_elements()):
        return [PAGE_TITLE_UNBOUND.issue(f"{page.location} sets its title inside another part, so the frame cannot place it", page.location)]
    return []


def numbers_in(values: list[str]) -> list[float]:
    return [chart_number(value) for value in values if is_number(value)]


def is_number(text: str) -> bool:
    return chart_number(text) is not None


def image_issues(page: Page, directory: pathlib.Path) -> list[Issue]:
    problems = [image_problem(image.attributes.get("src", "").strip(), directory) for image in page.images()]
    return [IMAGE_NOT_FOUND.issue(f"{page.location}: {problem}", page.location) for problem in problems if problem]


def image_problem(source: str, directory: pathlib.Path) -> str:
    if not source:
        return "an <img> has no src"
    if source.startswith("data:"):
        return ""
    if source.startswith(("http:", "https:")):
        return f"{source} is remote and the build does not fetch it"
    resolved = resolve_resource_path(source, directory)
    return "" if resolved is not None and resolved.exists() else f"{source} does not exist"


def placeholder_issues(page: Page) -> list[Issue]:
    found = PLACEHOLDER_PATTERN.findall(page.text())
    if not found:
        return []
    return [PLACEHOLDER_LEFT.issue(f"{page.location} still shows {', '.join(sorted(set(found)))}", page.location, suggestion="replace it with the real value from the outline entry, or leave it out")]


def figure_binding_issues(page: Page) -> list[Issue]:
    places = [str(place) for place in range(1, len(page.entry.figures) + 1)]
    written = [element.attributes[FIGURE_ATTRIBUTE].strip() for element in page.element.descendants() if FIGURE_ATTRIBUTE in element.attributes]
    return [FIGURE_NOT_IN_OUTLINE.issue(f'{page.location}: data-figure="{place}"; the entry\'s figures are {listed_figures(page.entry)}', page.location) for place in written if place not in places]


def agreement_warnings(page: Page) -> list[Issue]:
    differences = []
    if page.entry.photos and not page.images():
        differences.append(f"the outline plans {len(page.entry.photos)} photo(s) and the page shows none")
    return [PAGE_DIFFERS_FROM_OUTLINE.issue(f"{page.location}: {difference}", page.location) for difference in differences]


def repetition_warnings(page: Page) -> list[Issue]:
    lines = [page.entry.title, *(normalized_text(line) for line in visible_text(page.element).split("\n"))]
    words = [(line, tuple(words_of(line))) for line in lines]
    sentences = [(line, found) for line, found in words if len(found) >= REPEATED_WORDS_MINIMUM]
    pairs = [(first, second) for index, (first, first_words) in enumerate(sentences) for second, second_words in sentences[index + 1:] if says_the_same(first_words, second_words)]
    return [TEXT_REPEATED.issue(f'{page.location}: "{first}" and "{second}" say the same thing', page.location) for first, second in pairs]


def says_the_same(first: tuple, second: tuple) -> bool:
    shorter, longer = sorted((Counter(first), Counter(second)), key=Counter.total)
    if shorter.total() < COMPARABLE_LENGTH_SHARE * longer.total() or any(word[0].isdigit() and word not in longer for word in shorter):
        return False
    return (shorter & longer).total() >= REPEATED_SHARE * shorter.total()
