from __future__ import annotations

from pathlib import Path
import tempfile

from pptx import Presentation

from core.office_result import Issue, OfficeFailure
from core.text_script import has_east_asian
from deck.company_template.colors import accents_on, ink_on, is_plain_between, paper_under_the_body, scheme_colors, scheme_names
from deck.company_template.frame import page_frame
from deck.company_template.layouts import COVER_TITLE, SAID_KINDS, TITLE, chosen_layouts
from deck.company_template.places import text_place
from deck.company_template.probes import placeholder_in, remove_slides, text_of
from deck.company_template.template import COVER, PAGE, STATEMENT, TEMPLATE_SIDE_EMPTY, TEMPLATE_WITHOUT_FRAME, SlideMeasure, Template, TemplatePage, TextPlace
from fonts.registry import resolved_face
from look.seeds import Seeds
from powerpoint.check_pptx import SLIDE_SELECTOR, preview_fonts
from powerpoint.model.inheritance import SlideContext, slide_context
from powerpoint.preview.document import preview_document
from render.renderer import RENDER_FAILED, RenderFailed, RendererUnavailable, draw_preview


STAND_IN_TRACKING = 0.05
EMPTY_SIDE_SHARE, UNEVEN = 0.2, 2


def read_template(path: Path, sample: str) -> tuple[Template | None, list[Issue]]:
    presentation = Presentation(str(path))
    remove_slides(presentation)
    layouts = chosen_layouts(presentation)
    measure = SlideMeasure(presentation.slide_width, presentation.slide_height)
    frame = layouts and page_frame(presentation, layouts, measure)
    if not frame:
        return None, [TEMPLATE_WITHOUT_FRAME.issue(f"{path.name} has no layout with a title and enough empty room under it", path.name)]
    remove_slides(presentation)
    chosen = {PAGE: layouts.page, COVER: layouts.cover, STATEMENT: layouts.statement}
    slides = {name: presentation.slides.add_slide(layout) for name, layout in chosen.items() if layout is not None}
    contexts = {name: slide_context(presentation, slide) for name, slide in slides.items()}
    pages = {name: template_page(name, slide, contexts[name], measure, sample) for name, slide in slides.items()}
    grounds = drawn_grounds(presentation, list(slides))
    colors = scheme_colors(contexts[PAGE])
    seeds = template_seeds(paper_under_the_body(grounds[PAGE], frame), colors, pages[PAGE].title, body_font(contexts[PAGE], pages[PAGE].title, measure, sample))
    return Template(path, measure, pages, grounds, frame, seeds, scheme_names(colors), widening(pages, sample)), empty_side_issues(path, pages, grounds, measure)


def empty_side_issues(path: Path, pages: dict[str, TemplatePage], grounds: dict[str, bytes], measure: SlideMeasure) -> list[Issue]:
    boxes = [place.box for page in pages.values() for place in page.places.values()]
    left, right = min(box.left for box in boxes), max(box.right for box in boxes)
    before, after = left, measure.pixels_wide - right
    side = (0, left) if before > after else (right, measure.pixels_wide)
    is_uneven = max(before, after) >= max(EMPTY_SIDE_SHARE * measure.pixels_wide, UNEVEN * min(before, after))
    if not is_uneven or not all(is_plain_between(ground, *(edge / measure.pixels_wide for edge in side)) for ground in grounds.values()):
        return []
    share = round(100 * max(before, after) / measure.pixels_wide)
    return [TEMPLATE_SIDE_EMPTY.issue(f"the layouts of {path.name} hold nothing in the {'left' if before > after else 'right'} {share}% of the slide", path.name)]


def template_page(name: str, slide, context: SlideContext, measure: SlideMeasure, sample: str) -> TemplatePage:
    title = text_place(context, placeholder_in(slide, (TITLE, COVER_TITLE)), measure, sample)
    layout_part = str(slide.slide_layout.part.partname)
    if name != PAGE:
        said = placeholder_in(slide, SAID_KINDS)
        return TemplatePage(layout_part, title, said=text_place(context, said, measure, sample) if said is not None else None)
    number, footer = (placeholder_in(slide.slide_layout, (kind,)) for kind in ("sldNum", "ftr"))
    footer_text = text_of(footer) if footer is not None else ""
    return TemplatePage(
        layout_part,
        title,
        number=text_place(context, number, measure, "1") if number is not None else None,
        footer=text_place(context, footer, measure, footer_text) if footer_text else None,
        footer_text=footer_text,
    )


def drawn_grounds(presentation, names: list[str]) -> dict[str, bytes]:
    preview = preview_document(presentation, list(range(1, len(names) + 1)))
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "grounds.html"
        path.write_text(preview.html, encoding="utf-8")
        try:
            drawn = draw_preview(path, SLIDE_SELECTOR, preview_fonts(preview.faces))
        except (RendererUnavailable, RenderFailed) as reason:
            raise OfficeFailure(RENDER_FAILED.issue(f"the template was not drawn: {reason}", "template"))
        return {name: picture.read_bytes() for name, picture in zip(names, drawn.png_paths, strict=True)}


def body_font(context: SlideContext, title: TextPlace, measure: SlideMeasure, sample: str) -> str:
    held = placeholder_in(context.slide.slide_layout.slide_master, SAID_KINDS)
    return text_place(context, held, measure, sample).font if held is not None else title.font


def template_seeds(paper: str, colors: dict[str, str], title: TextPlace, body: str) -> Seeds:
    ink = ink_on(paper, colors)
    accent, *others = accents_on(paper, ink, colors)
    display, text = title.face.family.name, resolved_face(body).family.name
    return Seeds(subject="the company's own template", paper=paper, ink=ink, accent=accent, support=others[0] if others else "", display=display, text=text, figures=display, contrast="quiet", corner="square", grouping="rule", density="regular")


def widening(pages: dict[str, TemplatePage], sample: str) -> float:
    is_stood_in = any(page.title.face.is_substitute for page in pages.values())
    return STAND_IN_TRACKING if is_stood_in and has_east_asian(sample) else 0.0

