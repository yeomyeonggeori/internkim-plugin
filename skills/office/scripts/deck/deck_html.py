from __future__ import annotations

from dataclasses import replace
import json
import pathlib
import tempfile

from core.design_rules import render_rule_issues
from core.office_result import ERROR, WARNING, Issue, IssueKind, OfficeFailure
from deck.deck_kit import KIT_MARKER, inject_deck_kit, kit_script_element, slide_size
from deck.deck_look import look_families
from deck.deck_photos import focus_photos
from deck.deck_preparation import kit_additions, prepare_deck
from deck.layout_thresholds import gate_thresholds
from fonts.digit_sides import digit_script
from look.derive import Look
from deck.resource_inlining import VENDORED_FONTS_MARKER, inject_vendored_paperlogy_fallback, inline_local_fonts, inline_local_images
from deck.slide_source import SPEAKER_NOTES_CLASS
from deck.slide_viewer import SLIDE_VIEWER_MARKER, inject_screen_slide_viewer
from render.renderer import RENDER_FAILED, RENDERER_UNAVAILABLE, RenderFailed, RendererUnavailable, RenderRequest, render_html


RENDER_GATE_SKIPPED = IssueKind("RENDER_GATE_SKIPPED", WARNING, "the renderer is not available, so the slides were not measured against the render rules", "run office setup, then check again; a build needs the renderer anyway")
SPEAKER_NOTES_HIDDEN_STYLE = f"section .{SPEAKER_NOTES_CLASS} {{ display: none !important; }}"
EXCLUDED_STYLES = f"style[{SLIDE_VIEWER_MARKER}], style[{VENDORED_FONTS_MARKER}]"
GATE_GEOMETRY_FILE = "geometry.json"
GATE_HTML_FILE = "gate.html"



def kit_html_text(source_path: pathlib.Path, look: Look) -> str:
    source_text = inject_deck_kit(source_path.read_text(encoding="utf-8"), kit_additions(prepare_deck(), look) + kit_script_element(digit_script(tuple(look_families(look)))))
    source_text = inject_vendored_paperlogy_fallback(source_text)
    source_text = inline_local_images(focus_photos(source_text, source_path.parent), source_path.parent)
    return inline_local_fonts(source_text, source_path.parent)


def deck_html_text(source_path: pathlib.Path, look: Look) -> str:
    return inject_screen_slide_viewer(kit_html_text(source_path, look))


def gate_measurements(source_path: pathlib.Path, look: Look) -> tuple[list[dict], list[Issue]]:
    try:
        return measure_for_gate(source_path, look), []
    except OfficeFailure as failure:
        if any(issue.kind is RENDERER_UNAVAILABLE for issue in failure.issues):
            return [], [RENDER_GATE_SKIPPED.issue(str(failure), str(source_path))]
        raise


def slide_rule_issues(slide: dict, location: str) -> list[Issue]:
    return render_rule_issues(slide.get("designFindings", []), location) + measured_issues(slide, location)


def measured_issues(slide: dict, location: str) -> list[Issue]:
    from deck.review.geometry_checks import geometry_warnings

    return [replace(issue, kind=replace(issue.kind, severity=ERROR), location=location) for issue in geometry_warnings(slide)]


def measure_for_gate(source_path: pathlib.Path, look: Look) -> list[dict]:
    with tempfile.TemporaryDirectory() as scratch:
        html_path = pathlib.Path(scratch) / GATE_HTML_FILE
        geometry_path = pathlib.Path(scratch) / GATE_GEOMETRY_FILE
        html_path.write_text(kit_html_text(source_path, look), encoding="utf-8")
        draw_for_gate(source_path, html_path, geometry_path, look)
        return json.loads(geometry_path.read_text(encoding="utf-8"))["slides"]


def draw_for_gate(source_path: pathlib.Path, html_path: pathlib.Path, geometry_path: pathlib.Path, look: Look) -> None:
    request = RenderRequest(
        html_path=html_path,
        page_selector="section",
        viewport=slide_size(),
        geometry_path=geometry_path,
        geometry_thresholds=gate_thresholds(look),
        script_selector=f"script[{KIT_MARKER}]",
        excluded_styles=EXCLUDED_STYLES,
        extra_css=(SPEAKER_NOTES_HIDDEN_STYLE,),
    )
    try:
        render_html(request)
    except RendererUnavailable as reason:
        raise OfficeFailure(RENDERER_UNAVAILABLE.issue(f"{source_path.name} was not checked: {reason}", str(source_path)))
    except RenderFailed as reason:
        raise OfficeFailure(RENDER_FAILED.issue(f"{source_path.name} was not checked: {reason}", str(source_path)))
