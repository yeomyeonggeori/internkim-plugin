from __future__ import annotations

import html
from itertools import count
import re

from charts.svg import chart_svg
from core.office_result import Issue, OfficeFailure
from core.units import millimetres_to_pixels
from doc.blocks.charts import Chart, parse_chart_fence
from doc.blocks.design import Page
from doc.doc_definitions import CHART_BLOCK_INVALID
from doc.model.charts import specification
from look.charts import CHART_HEIGHT_RATIO
from look.derive import Look
from look.plain import plain_look
from page.sheet import length_in_pixels
from page.source_tree import find_all, parse_source


CHART_BLOCK = re.compile(r"(?P<opening><pre\b[^>]*>)(?P<lines>.*?)</pre>", re.IGNORECASE | re.DOTALL)
CHART_CLASS = "chart"
FULL_HEIGHT_ATTRIBUTE = "data-full-height"
SQUEEZED_SHARE = 2 / 3
DECLARATION = re.compile(r"(?P<name>[\w-]+)\s*:\s*(?P<value>[^;]+)")
HEX_COLOR = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)
DEFAULT_WIDTH = millimetres_to_pixels(Page().text_width)


def with_charts_drawn(source: str, look: Look | None, source_name: str, heights: dict[str, float]) -> str:
    issues: list[Issue] = []
    names = (f"chart-{number}" for number in count(1))

    def drawn(match: re.Match) -> str:
        element = find_all(parse_source(match["opening"]), "pre")[0]
        if CHART_CLASS not in element.classes:
            return match[0]
        chart = parse_chart_fence(html.unescape(match["lines"]).splitlines(), source.count("\n", 0, match.start()))
        issues.extend(CHART_BLOCK_INVALID.issue(f"{source_name}: {problem}", source_name) for problem in chart.problems)
        return "" if chart.problems else chart_figure(chart, look, style_of(element), next(names), heights)

    page = CHART_BLOCK.sub(drawn, source)
    if issues:
        raise OfficeFailure(*issues)
    return page


def is_squeezed(figure) -> bool:
    full_height = float(figure.attributes.get(FULL_HEIGHT_ATTRIBUTE, 0))
    return any(float(drawing.attributes["height"]) < full_height * SQUEEZED_SHARE for drawing in find_all(figure, "svg"))


def style_of(element) -> dict[str, str]:
    return {match["name"].casefold(): match["value"].strip() for match in DECLARATION.finditer(element.attributes.get("style", ""))}


def chart_figure(chart: Chart, look: Look | None, style: dict[str, str], name: str, heights: dict[str, float]) -> str:
    color = style.get("color", "")
    look = look or plain_look(color.removeprefix("#").upper() if HEX_COLOR.fullmatch(color) else "")
    width = length_in_pixels(style.get("width", "")) or DEFAULT_WIDTH
    full_height = width * CHART_HEIGHT_RATIO
    height = heights.get(name) or length_in_pixels(style.get("height", "")) or full_height
    room = f' {FULL_HEIGHT_ATTRIBUTE}="{full_height:.1f}"' if height < full_height else ""
    drawn = specification(chart.specification, look.reading_scale)
    drawing = chart_svg(drawn.model(), width, height, drawn.look_in(look.screen), look.seeds.text)
    return f'<figure id="{name}" class="{CHART_CLASS}"{room} style="margin: 0">{drawing}</figure>'
