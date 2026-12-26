from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
from pathlib import Path
import re

from charts.numbers import chart_number
from core.figure_phrase import holds_a_number
from core.office_result import ERROR, Issue, IssueKind
from core.text_checks import PLACEHOLDER_LEFT, PLACEHOLDER_PATTERN
from deck.compose.forms import CHART_LABELS, CHART_SERIES, DRAWING_PARTS, FORMS, LAYERS, OUTLINE, TABLE_COLUMNS, TABLE_ROWS, TEXT_LIMITS, Chart, Drawing, Figure, Item, ItemCount, Outline, Page, Table, named_forms, outline_of
from powerpoint.definitions import SLIDE_COUNT_MISMATCH


OUTLINE_INVALID = IssueKind("OUTLINE_INVALID", ERROR, "outline.json is not JSON", 'write {"pages": [{"title": "...", ...}]} as office guide design shows')
PAGE_HAS_TWO_BODIES = IssueKind("PAGE_HAS_TWO_BODIES", ERROR, "a page names more than one body", "keep the one the title is about and give the other its own page")
FORM_COUNT = IssueKind("FORM_COUNT", ERROR, "a body holds fewer or more parts than its form can set", "group the parts, or split the page")
TEXT_TOO_LONG = IssueKind("TEXT_TOO_LONG", ERROR, "a text is longer than its place on the page", "cut it, or give the rest its own page")
FIGURE_INVALID = IssueKind("FIGURE_INVALID", ERROR, "a figure's value holds no number", "a word is a point's head; write the page as points")
TABLE_INVALID = IssueKind("TABLE_INVALID", ERROR, "a table's rows do not fit its columns, or it marks what it does not hold", "give every row one cell per column, and write mark and choice exactly as the table does")
CHART_INVALID = IssueKind("CHART_INVALID", ERROR, "a chart's values do not fit its labels", "give each series one number per label, the unit in unit alone")
CHART_WITHOUT_READING = IssueKind("CHART_WITHOUT_READING", ERROR, "a chart stands without the sentence that says what its shape means", "give reading from the request, or show the values as a table")
DRAWING_INVALID = IssueKind("DRAWING_INVALID", ERROR, "a drawing is not one of links between names, places at measured distances, or the layers of a thing", 'write "links": [["from", "to"]], or "positions": [{"label": "...", "at": 4.2}] with their "unit", or "layers": [{"head": "...", "text": "...", "size": 4}] with the "unit" of the sizes')


SAID_TWICE = IssueKind("SAID_TWICE", ERROR, "a page says one thing in two places", "keep one and leave the other out")
PHOTO_NOT_LISTED = IssueKind("PHOTO_NOT_LISTED", ERROR, "a page names a photo that is not one of the images office guide design lists", "use a path office guide design lists, or leave the photo out")
PHOTO_NOT_PLACED = IssueKind("PHOTO_NOT_PLACED", ERROR, "a photo stands beside a body that needs the page's whole width", "give the photo to a page of points or figures, or to one with a title and a lead alone")
SPACE_NOT_PLACED = IssueKind("SPACE_NOT_PLACED", ERROR, "a space to fill by hand stands beside a photo or a body that needs the page's whole width", "give the space to a page of points, figures, steps or asks, or to one with a title and a lead alone")
OUTLINE_ISSUE_KINDS = (OUTLINE_INVALID, PAGE_HAS_TWO_BODIES, FORM_COUNT, TEXT_TOO_LONG, FIGURE_INVALID, TABLE_INVALID, CHART_INVALID, CHART_WITHOUT_READING, DRAWING_INVALID, SAID_TWICE, PHOTO_NOT_LISTED, PHOTO_NOT_PLACED, SPACE_NOT_PLACED)

PHOTO_FORMS = ("", "points", "figures")
SPACE_FORMS = (*PHOTO_FORMS, "steps", "asks")
SEPARATORS = re.compile(r"[\W_]+")
SHORTEST_REPEATED_VALUE = 2
RECURRING_FIELDS = ("cell", "value", "when", "notes", "space")


@dataclass(frozen=True)
class SaidText:
    place: str
    field: str
    text: str


def read_outline(path: Path) -> tuple[dict | None, list[Issue]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as reason:
        return None, [OUTLINE_INVALID.issue(f"{path.name} cannot be read: {reason}", path.name)]
    problems = OUTLINE.problems(document, "")
    return (None, problems) if problems else (document | {"pages": list(map(with_a_head_over_the_names, document["pages"]))}, [])


def with_a_head_over_the_names(page: dict) -> dict:
    table = page.get("table")
    if not table or any(len(row) != len(table["columns"]) + 1 for row in table["rows"]):
        return page
    return page | {"table": table | {"columns": ["", *table["columns"]]}}


def checked_outline(document: dict, listed_photos: set[str]) -> tuple[Outline, list[Issue]]:
    outline = outline_of(document)
    issues = [issue for number, fields in enumerate(document["pages"], start=1) for issue in two_body_issues(fields, number)]
    issues += [issue for number, page in enumerate(outline.pages, start=1) for issue in page_issues(page, number, listed_photos)]
    return outline, issues


def two_body_issues(fields: dict, number: int) -> list[Issue]:
    named = named_forms(fields)
    return [refusal(PAGE_HAS_TWO_BODIES, number, fields["title"], f"has one body and this names {' and '.join(named)}")] if len(named) > 1 else []


def page_place(number: int) -> str:
    return f"page {number}"


def refusal(kind: IssueKind, number: int, title: str, problem: str, suggestion: str | None = None) -> Issue:
    return kind.issue(f'page {number} "{title}" {problem}', page_place(number), suggestion)


def page_issues(page: Page, number: int, listed_photos: set[str]) -> list[Issue]:
    def refuse(kind: IssueKind, problem: str, suggestion: str | None = None) -> Issue:
        return refusal(kind, number, page.title, problem, suggestion)

    body = BODY_CHECKS[page.form](page.body, refuse) if page.form else []
    return body + long_texts(page, refuse) + repeated_texts(page, refuse) + photo_issues(page, listed_photos, refuse) + space_issues(page, refuse) + placeholders(page, refuse)


Refuse = Callable[..., Issue]
BodyCheck = Callable[[tuple[Item, ...], Refuse], list[Issue]]


def count_problem(name: str, held: int, count: ItemCount, refuse: Refuse) -> list[Issue]:
    return [] if count.least <= held <= count.most else [refuse(FORM_COUNT, f"has {held} {name} and its form takes {count}", count.advice)]


def figure_problems(figures: tuple[Figure, ...], refuse: Refuse) -> list[Issue]:
    wordless = [refuse(FIGURE_INVALID, f'has the figure "{figure.value}", which holds no number') for figure in figures if not holds_a_number(figure.value)]
    repeated = [refuse(SAID_TWICE, f'writes the value {figure.value} again in its label "{figure.label}"', "let the label name what the number measures") for figure in figures if stands_in(figure.value, figure.label)]
    return count_problem("figures", len(figures), FORMS["figures"].count, refuse) + wordless + repeated


def stands_in(value: str, text: str) -> bool:
    return len(value) >= SHORTEST_REPEATED_VALUE and not value.isdigit() and re.search(rf"(?<![\d.,]){re.escape(value)}(?![\d.,]*\d)", text) is not None


def table_problems(table: Table, refuse: Refuse) -> list[Issue]:
    ragged = [refuse(TABLE_INVALID, f'has {len(row)} cells in the row "{row[0] if row else ""}" for {len(table.columns)} columns') for row in table.every_row if len(row) != len(table.columns)]
    first_cells = {row[0] for row in table.every_row if row}
    unknown = [refuse(TABLE_INVALID, f'marks "{table.mark}", which is no row\'s first cell')] if table.mark and table.mark not in first_cells else []
    unknown += [refuse(TABLE_INVALID, f'has the choice "{table.choice}", and choice is the column the deck recommends, one of {", ".join(table.columns[1:])}; a row is marked with mark')] if table.choice and table.choice not in table.columns[1:] else []
    return count_problem("table columns", len(table.columns), TABLE_COLUMNS, refuse) + count_problem("table rows", len(table.rows), TABLE_ROWS, refuse) + ragged + unknown


def chart_problems(chart: Chart, refuse: Refuse) -> list[Issue]:
    problems = count_problem("chart labels", len(chart.labels), CHART_LABELS, refuse) + count_problem("chart series", len(chart.series), CHART_SERIES, refuse)
    for series in chart.series:
        if len(series.values) != len(chart.labels):
            problems.append(refuse(CHART_INVALID, f'has {len(series.values)} values in the series "{series.name}" for {len(chart.labels)} labels'))
        problems += [refuse(CHART_INVALID, f'has the chart value "{value}", which is not a number') for value in series.values if chart_number(value) is None]
    names = [series.name for series in chart.series]
    if len(names) > 1 and (not all(names) or len(set(names)) < len(names)):
        problems.append(refuse(CHART_INVALID, "has several series and not each its own name", "name what each series is"))
    if chart.shows == "share" and any((chart_number(value) or 0) < 0 for series in chart.series for value in series.values):
        problems.append(refuse(CHART_INVALID, "shows shares of a whole and one is below zero", "a loss beside gains is a change or a ranking"))
    if chart.highlight and chart.highlight not in chart.labels:
        problems.append(refuse(CHART_INVALID, f'highlights "{chart.highlight}", which is none of its labels'))
    return problems if chart.reading else [*problems, refuse(CHART_WITHOUT_READING, "has a chart and no reading")]


def drawing_problems(drawing: Drawing, refuse: Refuse) -> list[Issue]:
    kinds = [kind for kind in (drawing.links, drawing.positions, drawing.layers) if kind]
    are_pairs = all(len(link) == 2 and link[0] != link[1] for link in drawing.links)
    places = [chart_number(position.at) for position in drawing.positions]
    sizes = [chart_number(layer.size) for layer in drawing.layers if layer.size]
    faults = {
        "has a drawing without links, positions or layers, or with more than one of them": len(kinds) != 1,
        "has a link that is not two different names": not are_pairs,
        'has a position whose "at" is not a number': None in places,
        "puts every position at the same place": len(places) > 1 and None not in places and len(set(places)) == 1,
        "gives a size to some of its layers and not to the others": 0 < len(sizes) < len(drawing.layers),
        'has a layer whose "size" is not a number above zero': any(size is None or size <= 0 for size in sizes),
        f'gives the accent to "{drawing.accent}", which is none of its parts': bool(drawing.accent) and drawing.accent not in drawing.parts,
    }
    found = [refuse(DRAWING_INVALID, fault) for fault, is_found in faults.items() if is_found]
    if found or not drawing.layers:
        return found or count_problem("drawing parts", len(drawing.parts), DRAWING_PARTS, refuse)
    return count_problem("layers", len(drawing.layers), LAYERS, refuse)


def item_problems(form: str) -> BodyCheck:
    return lambda items, refuse: count_problem(form, len(items), FORMS[form].count, refuse)


BODY_CHECKS = {
    "points": item_problems("points"),
    "asks": item_problems("asks"),
    "steps": item_problems("steps"),
    "figures": figure_problems,
    "table": table_problems,
    "chart": chart_problems,
    "drawing": drawing_problems,
}


def said_texts(page: Page) -> list[SaidText]:
    said = [SaidText(name, name, getattr(page, name)) for name in ("title", "lead", "meta", "space", "caveat", "notes")]
    said += [SaidText(f"{place}[{index}].{name}", name, getattr(part, name)) for place, parts in named_parts(page) for index, part in enumerate(parts) for name in part.__dataclass_fields__ if name in TEXT_LIMITS]
    if isinstance(page.body, Table | Chart | Drawing):
        said.append(SaidText(f"{page.form}.reading", "reading", page.body.reading))
    if isinstance(page.body, Table):
        said += [SaidText(f'the cell "{cell}"', "cell", cell) for row in (page.body.columns, *page.body.every_row) for cell in row]
    return [one for one in said if one.text]


def named_parts(page: Page) -> list[tuple[str, tuple]]:
    if isinstance(page.body, Drawing):
        return [("drawing.layers", page.body.layers)]
    return [(page.form, page.body)] if isinstance(page.body, tuple) else []


def long_texts(page: Page, refuse: Refuse) -> list[Issue]:
    return [refuse(TEXT_TOO_LONG, f"has {len(said.text)} characters in {said.place}, which holds {TEXT_LIMITS[said.field]}") for said in said_texts(page) if TEXT_LIMITS[said.field].is_exceeded_by(said.text)]


def repeated_texts(page: Page, refuse: Refuse) -> list[Issue]:
    seen: dict[str, str] = {}
    issues = []
    for said in said_texts(page):
        key = SEPARATORS.sub("", said.text).casefold()
        may_recur = said.field in RECURRING_FIELDS or page.form == "steps" and said.field == "head"
        if may_recur or not key:
            continue
        if key in seen:
            issues.append(refuse(SAID_TWICE, f"says in {said.place} what {seen[key]} says"))
        seen.setdefault(key, said.place)
    return issues


def photo_issues(page: Page, listed_photos: set[str], refuse: Refuse) -> list[Issue]:
    if not page.photo:
        return []
    if page.photo not in listed_photos:
        return [refuse(PHOTO_NOT_LISTED, f"names the photo {page.photo}, which office guide design does not list")]
    return [] if page.form in PHOTO_FORMS else [refuse(PHOTO_NOT_PLACED, f"puts a photo beside its {page.form}")]


def template_cover_issues(outline: Outline) -> list[Issue]:
    cover = outline.pages[0]
    refused = ((PHOTO_NOT_PLACED, cover.photo, "photo"), (SPACE_NOT_PLACED, cover.space, "space"))
    return [refusal(kind, 1, cover.title, f"holds a {name}, and the cover is the template's own", f"move the {name} to another page") for kind, held, name in refused if held]


def space_issues(page: Page, refuse: Refuse) -> list[Issue]:
    if not page.space or page.form in SPACE_FORMS and not page.photo:
        return []
    return [refuse(SPACE_NOT_PLACED, f'leaves a space for "{page.space}" beside its {"photo" if page.photo else page.form}')]


def placeholders(page: Page, refuse: Refuse) -> list[Issue]:
    found = sorted({match for said in said_texts(page) for match in PLACEHOLDER_PATTERN.findall(said.text)})
    return [refuse(PLACEHOLDER_LEFT, f"still holds {', '.join(found)}", "take every figure and name from the request or its attachments; leave out what they do not state")] if found else []


def long_table_note(outline: Outline, slides_of_each_page: dict[int, int]) -> str:
    return "; ".join(f'the table on page {number} "{outline.pages[number - 1].title}" goes on over {count} slides' for number, count in slides_of_each_page.items() if count > 1)


def slide_count(outline: Outline, slides_of_each_page: dict[int, int]) -> int:
    return sum(slides_of_each_page.get(number, 1) for number in range(1, len(outline.pages) + 1))


def count_issues(outline: Outline, slides_of_each_page: dict[int, int], requested: int | None) -> list[Issue]:
    page_count, count = len(outline.pages), slide_count(outline, slides_of_each_page)
    if requested in (None, count):
        return []
    if count == page_count:
        return [SLIDE_COUNT_MISMATCH.issue(f"the outline has {page_count} pages, but {requested} were requested", "outline")]
    problem = f"the outline's {page_count} pages make {count} slides, but {requested} were requested: {long_table_note(outline, slides_of_each_page)}"
    pages_that_fit = page_count + requested - count
    fewer_rows = ["keep the rows the title needs, so the table takes fewer slides"] if count > requested else []
    another_count = [f"write {pages_that_fit} pages"] if pages_that_fit > 1 else []
    return [SLIDE_COUNT_MISMATCH.issue(problem, "outline", ", or ".join(fewer_rows + another_count))]
