#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile

from core.design_rules import render_rule_issues, render_rule_requests
from core.office_arguments import route_arguments
from core.office_outputs import preview_directory
from core.office_result import ERROR, Issue, OfficeFailure, Result, run_command
from core.skill_paths import ASSETS_PATH
from core.source_snapshot import write_source
from core.text_checks import text_presence_issues
from deck.deck_kit import KIT_MARKER
from deck.layout_thresholds import large_text_thresholds, renderer_thresholds
from deck.review.geometry_checks import geometry_warnings
from doc.blocks.design import WRITING_ROW, WRITING_WIDTH
from doc.blocks.pdf import draw
from fonts.registry import CSS_GENERIC_FAMILIES, SANS_BODY, default_family, drawn_family_names
from look.charts import SERIES_TONES, series_color
from look.choose import look_path_for
from look.derive import Look
from look.palette import WHITE, filled_palette, inverse_palette
from look.requested_look import read_requested_look
from look.variables import color_declarations, font_declarations, rule
from page.page_charts import FULL_HEIGHT_ATTRIBUTE
from page.page_definitions import CSS_NOT_DRAWN, UNREADABLE_KINDS
from page.page_source import WRITE_IN_ATTRIBUTE, PageSource, read_page_source, source_issues
from page.sheet import Sheet
from page.source_tree import find_all
from pdf.drawn_text import text_not_drawn_issues
from pdf.render_pdf import DEFAULT_SCALE, render_pages
from render.renderer import PrintStyles, RenderedPages, RenderRequest, render_html, render_issues


PAGE_SELECTOR = "body > section"
BASE_STYLESHEET_PATH = ASSETS_PATH / "page" / "page.css"
IMAGE_UPSCALE_MAXIMUM = 1
TEXT_SIZE_MEASURE = "textSize"
TEXT_SIZE_LIMITS = ("bodyMinimum", "captionMinimum")


def base_styles(sheet: Sheet, look: Look | None) -> tuple[str, ...]:
    default = f'html {{ font-family: "{default_family(SANS_BODY).name}"; }}'
    writing = f"td[{WRITE_IN_ATTRIBUTE}] {{ height: {WRITING_ROW:g}mm; min-width: {WRITING_WIDTH:g}mm; }}"
    page_box = f"{PAGE_SELECTOR} {{ width: {sheet.width}px !important; height: {sheet.height}px !important; }}"
    return BASE_STYLESHEET_PATH.read_text(encoding="utf-8"), default, *look_styles(look), writing, page_box


def look_styles(look: Look | None) -> tuple[str, ...]:
    if look is None:
        return ()
    return (
        rule("html", color_declarations(look.screen) | font_declarations(look) | {"corner": f"{look.print_corner:g}mm"}),
        f"html {{ font-family: var(--text-font); color: var(--ink); }} {PAGE_SELECTOR} {{ background: var(--paper); }} h1, h2, h3 {{ font-family: var(--display-font); }}",
    )


def page_look(output_path: Path) -> tuple[Look | None, list[Issue]]:
    path = look_path_for(output_path)
    if not path.is_file():
        return None, []
    look, issues = read_requested_look(path)
    if look is None:
        raise OfficeFailure(*issues)
    return look, issues


def look_colors(look: Look) -> list[str]:
    palettes = (look.screen, inverse_palette(look.screen), filled_palette(look.screen))
    return sorted({color for palette in palettes for color in (*palette.values(), *(series_color(palette, index) for index in range(len(SERIES_TONES))))})


def page_thresholds(sheet: Sheet, look: Look | None) -> dict[str, object]:
    limits = {"lookColors": [*look_colors(look), WHITE]} if look else {}
    return renderer_thresholds() | large_text_thresholds(sheet.width) | {"imageUpscaleMaximum": IMAGE_UPSCALE_MAXIMUM, "designRules": [read_at(request, look) for request in render_rule_requests(limits)]}


def read_at(request: dict, look: Look | None) -> dict:
    if look is None or request["measure"] != TEXT_SIZE_MEASURE:
        return request
    sizes = {name: value * look.reading_scale for name, value in request["threshold"].items() if name in TEXT_SIZE_LIMITS}
    return request | {"threshold": request["threshold"] | sizes}


def render_request(source: PageSource, look: Look | None, html_path: Path, **written: object) -> RenderRequest:
    html_path.write_text(source.html, encoding="utf-8")
    return RenderRequest(
        html_path=html_path,
        base_path=source.path,
        page_selector=PAGE_SELECTOR,
        viewport=source.sheet.viewport,
        **written,
        script_selector=f"script[{KIT_MARKER}]",
        print_styles=PrintStyles(source.path.stem, base_styles(source.sheet, look), drawn_family_names(), default_family(SANS_BODY).name),
    )


def source_using_its_room(path: Path, look: Look | None) -> PageSource:
    source = read_page_source(path, look)
    if not any(FULL_HEIGHT_ATTRIBUTE in figure.attributes for figure in find_all(source.root, "figure")):
        return source
    with tempfile.TemporaryDirectory(prefix="office-page-") as scratch:
        heights_path = Path(scratch) / "heights.json"
        render_html(render_request(source, look, Path(scratch) / "page.html", chart_heights_path=heights_path))
        return read_page_source(path, look, json.loads(heights_path.read_text(encoding="utf-8")))


def draw_pages(source: PageSource, look: Look | None, output_path: Path) -> tuple[RenderedPages, list[dict]]:
    with tempfile.TemporaryDirectory(prefix="office-page-") as scratch:
        html_path, geometry_path = Path(scratch) / "page.html", Path(scratch) / "geometry.json"
        rendered: list[RenderedPages] = []
        draw(output_path, lambda pdf_path: rendered.append(render_html(render_request(source, look, html_path, pdf_path=pdf_path, geometry_path=geometry_path, geometry_thresholds=page_thresholds(source.sheet, look)))))
        return rendered[0], json.loads(geometry_path.read_text(encoding="utf-8"))["slides"]


def css_issues(source: PageSource, rendered: RenderedPages) -> list[Issue]:
    margins = [CSS_NOT_DRAWN.issue(f"@page {margin}: a page has no margin of its own", "@page", "give the page's <section> that much padding") for margin in source.page_margins]
    return margins + [CSS_NOT_DRAWN.issue(f"{entry['text']}: {entry['reason']}", entry["place"]) for entry in rendered.undrawn]


def measured_issues(measured: dict, location: str) -> list[Issue]:
    return render_rule_issues(measured["designFindings"], location) + [located(issue, location) for issue in geometry_warnings(measured)]


def located(issue: Issue, location: str) -> Issue:
    return replace(issue, location=location, kind=UNREADABLE_KINDS.get(issue.kind.code, issue.kind))


def page_images(output_path: Path, page_count: int) -> dict:
    directory = preview_directory(output_path, None)
    for stale in directory.glob("page-*.png"):
        stale.unlink()
    return render_pages(output_path, f"1-{page_count}", DEFAULT_SCALE, directory, None)


def font_substitutions(rendered: RenderedPages) -> dict[str, str]:
    return {name: drawn for name, drawn in rendered.drawn_families.items() if name.casefold() not in CSS_GENERIC_FAMILIES and name != drawn}


def summary_text(source: PageSource, output_path: Path, issues: list[Issue]) -> str:
    count = len(source.sections)
    drawn = f"drew {output_path} on {count} page{'' if count == 1 else 's'} of {source.sheet.label}"
    errors = sum(issue.kind.severity == ERROR for issue in issues)
    return f"{drawn}; {errors} to fix in {source.path.name} before it is delivered" if errors else f"{drawn}; look at its page images"


def main() -> Result:
    arguments = route_arguments("create", "page")
    output_path = Path(arguments.output).expanduser().resolve()
    look, look_issues = page_look(output_path)
    source = source_using_its_room(Path(arguments.source).expanduser(), look)
    rendered, geometry = draw_pages(source, look, output_path)
    issues = look_issues + source_issues(source) + css_issues(source, rendered) + list(render_issues(rendered, str(source.path)))
    issues += [issue for number, measured in enumerate(geometry, start=1) for issue in measured_issues(measured, f"page {number}")]
    issues += text_not_drawn_issues(output_path) + text_presence_issues(source.text(), arguments.required_text, arguments.forbidden_text)
    images = page_images(output_path, len(source.sections))
    write_source(output_path, {"command": "office create", "arguments": [str(output_path), str(source.path.resolve())], "page": str(source.path.resolve())})
    return Result(
        summary=summary_text(source, output_path, issues),
        output_path=str(output_path),
        issues=tuple(issues),
        details={"sheet": source.sheet.label, "pages": [page["path"] for page in images["pages"]], "contactSheet": images["contactSheet"], "fonts": font_substitutions(rendered), "source": str(source.path.resolve())},
    )


if __name__ == "__main__":
    raise SystemExit(run_command(main))
