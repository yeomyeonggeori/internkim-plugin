from __future__ import annotations

from dataclasses import dataclass, replace
import pathlib

from pptx import Presentation

from core.office_result import Issue, OfficeFailure, Result
from deck.check_deck import DeckCheck, DeckRequest, check_staged_deck
from deck.company_template.written_slides import write_on_template
from deck.compose.composer import ComposedDeck
from deck.compose.forms import Page
from deck.deck_definitions import TEXT_KEPT_AS_PICTURE
from deck.deck_html import EXCLUDED_STYLES, SPEAKER_NOTES_HIDDEN_STYLE, deck_html_text
from deck.deck_kit import KIT_MARKER
from deck.layout_thresholds import renderer_thresholds
from deck.page_frame import OWN_FRAME, PageFrame
from deck.pptx_export.theme import DeckTheme, deck_theme
from deck.pptx_export.editable import EditablePptx, read_text_layers, text_layers_path, write_editable_pptx
from deck.review.acceptance import judge_build
from deck.review.deck_review import review_deck
from deck.review.evidence import clear_stale_render_evidence
from deck.review.geometry_checks import GEOMETRY_FILE_NAME
from deck.review.visual_review import write_visual_review
from deck.self_running import Show, show_of, write_show
from deck.source_preflight import read_checked_source
from host import script_host
from look.families import FONT_NOT_EMBEDDED
from pdf.drawn_text import text_not_drawn_issues
from powerpoint.chart_audit import presentation_chart_issues
from render.renderer import PIXELS_FILE_NAME, RENDER_FAILED, RENDERER_UNAVAILABLE, RenderFailed, RendererUnavailable, RenderRequest, render_html, render_issues


BUILD_REVIEW_FACTS = ("slideCount", "renderedSlideCount")


@dataclass(frozen=True)
class ExportRequest:
    deck: DeckRequest
    deck_name: str
    build_path: pathlib.Path
    formats: set[str]

    @property
    def source_path(self) -> pathlib.Path:
        return self.deck.assembled_path

    @property
    def review_path(self) -> pathlib.Path:
        return self.build_path / "review"

    def output_path(self, suffix: str) -> pathlib.Path:
        return self.build_path / f"{self.deck_name}{suffix}"


@dataclass(frozen=True)
class DerivedOutputs:
    issues: list[Issue]
    pptx: dict | None
    review: Result


def export_deck(request: ExportRequest) -> Result:
    check = check_staged_deck(request.deck)
    if check.result.status == "error":
        return check.result
    source_text, _ = read_checked_source(request.source_path)
    remove_previous_outputs(request)
    html_output_path = request.output_path(".html")
    html_output_path.write_text(deck_html_text(request.source_path, check.look), encoding="utf-8")
    derived = write_derived_outputs(request, html_output_path, check)
    issues = list(check.result.issues) + derived.issues
    acceptance = judge_build(request.build_path, source_text, issues, deliverable_path(request), host_reviews_renders())
    return Result(
        summary=f"{acceptance.verdict}. {build_summary(request, derived)}",
        output_path=deliverable_path(request),
        issues=tuple(issues),
        details=build_details(request, derived) | spaces_to_fill(check.composed) | {"acceptance": acceptance.to_json()} | visual_review_details(request, check, issues),
    )


def host_reviews_renders() -> bool:
    return script_host.is_present()


def spaces_to_fill(composed: ComposedDeck) -> dict[str, list[dict]]:
    spaces = [{"page": number, "for": page.space} for number, page in enumerate(composed.outline.pages, start=1) if page.space]
    return {"spaces": spaces} if spaces else {}


def visual_review_details(request: ExportRequest, check: DeckCheck, issues: list[Issue]) -> dict[str, str]:
    if not host_reviews_renders():
        return {}
    return {"visualReview": str(write_visual_review(request, check.document, check.composed.page_numbers, issues))}


def remove_previous_outputs(request: ExportRequest) -> None:
    request.build_path.mkdir(parents=True, exist_ok=True)
    for suffix in (".html", ".pptx", ".pdf"):
        request.output_path(suffix).unlink(missing_ok=True)


def deliverable_path(request: ExportRequest) -> str:
    for format_name, suffix in (("pptx", ".pptx"), ("pdf", ".pdf")):
        if format_name in request.formats and request.output_path(suffix).exists():
            return str(request.output_path(suffix))
    return str(request.output_path(".html"))


def write_derived_outputs(request: ExportRequest, html_output_path: pathlib.Path, check: DeckCheck) -> DerivedOutputs:
    issues = render_deck(request, html_output_path, check.look.frame) + pdf_drawing_issues(request)
    pptx_details = None
    if "pptx" in request.formats:
        outline = check.composed.outline
        show = show_of(outline, check.document.get("seconds"), check.look.runs_by_itself)
        pptx_details, pptx_issues = write_pptx(request, [page.notes for page in outline.pages], deck_theme(check.look, outline.title), check.composed.template_pages, show)
        issues.extend(pptx_issues)
    review = review_deck(request.source_path, request.deck_name, request.review_path)
    issues.extend(review.issues)
    return DerivedOutputs(issues, pptx_details, review)


def pdf_drawing_issues(request: ExportRequest) -> list[Issue]:
    pdf_path = request.output_path(".pdf")
    return text_not_drawn_issues(pdf_path) if "pdf" in request.formats and pdf_path.exists() else []


def output_formats(requested: str) -> set[str]:
    return {requested, "html", "review", *(("pdf",) if requested == "pptx" else ())}


def deck_render_request(request: ExportRequest, html_output_path: pathlib.Path, frame: PageFrame) -> RenderRequest:
    return RenderRequest(
        html_path=html_output_path,
        page_selector="section",
        png_directory=request.review_path,
        png_prefix=request.deck_name,
        pdf_path=request.output_path(".pdf") if "pdf" in request.formats else None,
        viewport=frame.size,
        geometry_path=request.review_path / GEOMETRY_FILE_NAME,
        geometry_thresholds=renderer_thresholds(frame.width),
        layers_directory=text_layers_path(request.review_path) if "pptx" in request.formats else None,
        pixels_path=request.review_path / PIXELS_FILE_NAME,
        contact_sheet_directory=request.review_path,
        script_selector=f"script[{KIT_MARKER}]",
        excluded_styles=EXCLUDED_STYLES,
        extra_css=(SPEAKER_NOTES_HIDDEN_STYLE,),
    )


def render_deck(request: ExportRequest, html_output_path: pathlib.Path, frame: PageFrame = OWN_FRAME) -> list[Issue]:
    clear_stale_render_evidence(request.review_path, request.deck_name)
    try:
        rendered = render_html(deck_render_request(request, html_output_path, frame))
    except RendererUnavailable as reason:
        html_output_path.unlink()
        raise OfficeFailure(RENDERER_UNAVAILABLE.issue(f"{request.deck_name} was not built: {reason}", str(request.source_path)))
    except RenderFailed as reason:
        clear_stale_render_evidence(request.review_path, request.deck_name)
        raise OfficeFailure(RENDER_FAILED.issue(f"{request.deck_name} was not built: {reason}", str(html_output_path)))
    return list(render_issues(rendered, str(html_output_path)))


def write_pptx(request: ExportRequest, notes: list[str], theme: DeckTheme, template_pages: list[tuple[str, Page]] = (), show: Show | None = None) -> tuple[dict, list[Issue]]:
    pptx_path = request.output_path(".pptx")
    layers_path = text_layers_path(request.review_path)
    layers = read_text_layers(request.review_path, len(notes))
    if layers is None:
        raise OfficeFailure(RENDER_FAILED.issue(f"{pptx_path.name} was not written: the renderer left no editable layer for each of the {len(notes)} slides", str(layers_path)))
    written = write_editable_pptx(layers, notes, pptx_path, theme)
    if theme.template:
        write_on_template(pptx_path, theme.template, template_pages, theme.has_foot)
        written = replace(written, embedded_typefaces=())
    if show:
        write_show(pptx_path, show)
    return editable_pptx_details(written, layers_path) | ({"show": show.to_json()} if show else {}), editable_pptx_issues(written, pptx_path) + presentation_chart_issues(Presentation(str(pptx_path)))


def editable_pptx_details(written: EditablePptx, layers_path: pathlib.Path) -> dict:
    return {
        "textBoxes": written.text_box_count,
        "shapes": written.shape_count,
        "pictures": written.picture_count,
        "connectors": written.connector_count,
        "charts": written.chart_count,
        "tables": written.table_count,
        "boxesKeptAsPicture": written.boxes_kept_as_picture,
        "embeddedFonts": list(written.embedded_typefaces),
        "unembeddedFonts": list(written.unembedded_families),
        "textKeptAsPicture": list(written.picture_texts),
        "layers": str(layers_path),
    }


def editable_pptx_issues(written: EditablePptx, pptx_path: pathlib.Path) -> list[Issue]:
    issues = []
    if written.unembedded_families:
        issues.append(FONT_NOT_EMBEDDED.issue("not embedded: " + ", ".join(written.unembedded_families), str(pptx_path)))
    if written.picture_texts:
        issues.append(TEXT_KEPT_AS_PICTURE.issue("kept as picture: " + " / ".join(written.picture_texts), str(pptx_path)))
    return issues


def build_summary(request: ExportRequest, derived: DerivedOutputs) -> str:
    written = [name for name, path in output_paths(request, derived).items() if path]
    return f"built {', '.join(written)} into {request.build_path}; {derived.review.summary}"


def build_details(request: ExportRequest, derived: DerivedOutputs) -> dict:
    review = {field: derived.review.details[field] for field in BUILD_REVIEW_FACTS}
    return {"outputs": output_paths(request, derived), "pptx": derived.pptx, "review": review}


def output_paths(request: ExportRequest, derived: DerivedOutputs) -> dict[str, str | None]:
    candidates = {
        "html": request.output_path(".html"),
        "pdf": request.output_path(".pdf"),
        "pptx": request.output_path(".pptx"),
        "review": request.review_path / "slide-review.json",
    }
    return {name: str(path) if path.exists() else None for name, path in candidates.items() if name in request.formats}
