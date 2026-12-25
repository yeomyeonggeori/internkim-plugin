from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

SCRIPTS_PATH = Path(os.environ.get("OFFICE_SCRIPTS_PATH") or Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts")
OFFICE_ENTRY = SCRIPTS_PATH / "office"
FREE_PAGE_CSS = Path(__file__).resolve().parent / "office_with_free_page_css.py"
if str(SCRIPTS_PATH) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PATH))

from charts.numbers import split_chart_list  # noqa: E402
from deck.chart_data import axis_unit_texts, chart_series, series_axes  # noqa: E402
from deck.outline import MEASURED_NUMBER_PATTERN, Outline, OutlineFigure, OutlinePage  # noqa: E402
from deck.deck_source import find_all, parse_source  # noqa: E402


LOOK = {
    "subject": "A parcel depot at dawn: sorting belts, green vests, white route boards",
    "paper": "#FFFFFF",
    "ink": "#14213D",
    "accent": "#0E7C66",
    "support": "#B7791F",
    "display": "Pretendard",
    "text": "Pretendard",
    "contrast": "firm",
    "corner": "soft",
    "grouping": "tint",
    "density": "regular",
}

PAGE_STYLE = """
section { gap: var(--s3); }
.row { display: flex; gap: var(--s4); }
.row > .card { flex: 1; }
.card { display: flex; flex-direction: column; gap: var(--s1); }
"""

NOTES = '<aside class="notes">notes</aside>'
PICTURE_SOURCE = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1600' height='900'%3E%3Crect width='1600' height='900' fill='%23EEF5F2'/%3E%3Ccircle cx='800' cy='450' r='240' fill='%23D5E2DC'/%3E%3C/svg%3E"
PICTURE = f'<img alt="" src="{PICTURE_SOURCE}" style="flex: 1 1 0; min-height: 0; width: 100%; object-fit: cover">'
HEADING_PATTERN = re.compile(r"<(h[1-3])\b[^>]*>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
HEADING_OPEN_PATTERN = re.compile(r"<(h[1-3])(?=[\s>])", re.IGNORECASE)
NUMBER_PATTERN = re.compile(r"\d(?:[\d,.]*\d)?")
FIGURE_OPEN_PATTERN = re.compile(r"<figure\b[^>]*>", re.IGNORECASE)


def look_text(overrides: dict | None = None) -> str:
    seeds = {name: value for name, value in (LOOK | (overrides or {})).items() if value is not None}
    return json.dumps(seeds, ensure_ascii=False, indent=2)


def section_parts(content) -> tuple[str, str]:
    return ("", content) if isinstance(content, str) else content


def with_card_ground(markup: str) -> str:
    return markup.replace('class="card"', 'class="card panel"')


def with_bound_title(markup: str) -> str:
    if "data-title" in markup:
        return markup
    return HEADING_OPEN_PATTERN.sub(lambda match: f"<{match.group(1)} data-title", markup, count=1)


def page_markup(content, style: str = "") -> str:
    attributes, markup = section_parts(content)
    markup = with_card_ground(with_bound_title(markup))
    notes = "" if 'class="notes"' in markup else NOTES
    return f"<section{attributes}>\n<style>{PAGE_STYLE}{style}</style>\n{markup}{notes}\n</section>\n"


def plain_text(markup: str) -> str:
    return re.sub(r"\s+", " ", TAG_PATTERN.sub(" ", markup)).strip()


def page_title(markup: str, number: int) -> str:
    heading = HEADING_PATTERN.search(re.sub(r"<aside\b.*?</aside>", "", markup, flags=re.S))
    return plain_text(heading.group(2)) if heading else f"Page {number}"


def page_type(number: int, count: int, markup: str) -> str:
    if number == 1:
        return "cover"
    if number == count and count > 2:
        return "closing"
    return "data" if "data-chart" in markup else "content"


def outline_page(number: int, count: int, content, photos: list[str]) -> OutlinePage:
    _, markup = section_parts(content)
    visible = plain_text(re.sub(r"<aside\b.*?</aside>|<style\b.*?</style>", "", markup, flags=re.S)) or "the page"
    return OutlinePage(page_title(markup, number), page_type(number, count, markup), (visible,), tuple(photos), "one part leads and the rest stands beside it", outline_figures(markup, page_title(markup, number)), asks=() if page_type(number, count, markup) == "closing" else None)


def outline_figures(markup: str, title: str) -> tuple[OutlineFigure, ...]:
    charted = chart_figures(markup)
    measured = MEASURED_NUMBER_PATTERN.search(title) if charted else None
    return (*charted, OutlineFigure("in the title", NUMBER_PATTERN.search(measured.group()).group(), "")) if measured else charted


def grouped(value: str) -> str:
    whole, point, decimals = value.partition(".")
    return f"{int(whole):,}{point}{decimals}" if whole.lstrip("-").isdigit() else value


def chart_figures(markup: str) -> tuple[OutlineFigure, ...]:
    figures = []
    for opening in FIGURE_OPEN_PATTERN.findall(markup):
        attributes = find_all(parse_source(opening + "</figure>"), "figure")[0].attributes
        series = chart_series(attributes)
        if "data-chart" not in attributes or isinstance(series, str):
            continue
        chart_type = attributes["data-chart"].strip()
        units = axis_unit_texts(chart_type, attributes.get("data-unit", ""))
        for (name, values), axis in zip(series, series_axes(chart_type, len(series))):
            figures += [OutlineFigure(label, grouped(value), units[axis], name) for label, value in zip(split_chart_list(attributes.get("data-labels", "")), values)]
    return tuple(figures)


def staged_outline(sections: list, photos: dict[int, list[str]] | None = None) -> Outline:
    count = len(sections)
    return Outline("A sample deck for the tests", tuple(outline_page(number, count, content, (photos or {}).get(number, [])) for number, content in enumerate(sections, start=1)))


def write_staged_deck(directory: Path, sections: list, style: str = "", look: dict | None = None, photos: dict[int, list[str]] | None = None) -> Path:
    pages_directory = directory / "pages"
    pages_directory.mkdir(parents=True, exist_ok=True)
    (directory / "look.json").write_text(look_text(look), encoding="utf-8")
    (directory / "outline.json").write_text(json.dumps(staged_outline(sections, photos).to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
    for number, content in enumerate(sections, start=1):
        (pages_directory / f"{number:02d}.html").write_text(page_markup(content, style), encoding="utf-8")
    return directory


def run_office(arguments: list[str], working_directory: Path, environment: dict | None = None) -> dict:
    completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), *arguments], capture_output=True, text=True, cwd=working_directory, env=environment)
    return json.loads(completed.stdout)


def run_office_with_free_page_css(arguments: list[str], working_directory: Path, environment: dict | None = None) -> dict:
    return run_office(["python", str(FREE_PAGE_CSS), *arguments], working_directory, environment)


def build_deck(directory: Path, name: str = "deck", extension: str = "pptx", extra: list[str] | None = None, environment: dict | None = None) -> dict:
    return run_office_with_free_page_css(["create", f"build/{name}.{extension}", ".", *(extra or [])], directory, environment)


def check_deck(directory: Path, target: str = ".", extra: list[str] | None = None, environment: dict | None = None) -> dict:
    return run_office_with_free_page_css(["check", target, *(extra or [])], directory, environment)


def issue_codes(envelope: dict) -> set[str]:
    return {issue["code"] for issue in envelope.get("issues", [])}


def codes_at(envelope: dict, location: str) -> set[str]:
    return {issue["code"] for issue in envelope.get("issues", []) if issue.get("location") == location}


def issues_at(envelope: dict, code: str) -> list[dict]:
    return [issue for issue in envelope.get("issues", []) if issue["code"] == code]
