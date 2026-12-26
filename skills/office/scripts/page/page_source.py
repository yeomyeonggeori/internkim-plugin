from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from core.office_inputs import read_text_input
from core.office_result import Issue, OfficeFailure
from core.text_checks import PLACEHOLDER_LEFT, PLACEHOLDER_PATTERN
from deck.resource_inlining import resolve_resource_path
from doc.blocks.pdf import uncovered_characters
from doc.doc_definitions import GLYPH_NOT_COVERED, TABLE_COLUMN_EMPTY
from doc.model.table_columns import columns_without_content, is_joined_to_words
from look.derive import Look
from page.page_charts import CHART_CLASS, is_squeezed, with_charts_drawn
from page.page_definitions import CHART_SQUEEZED, CONTENT_OUTSIDE_PAGES, DRAWING_ORNAMENTAL, IMAGE_NOT_FOUND, NO_PAGE_SECTIONS, RESOURCE_NOT_LOADED
from page.sheet import Sheet, page_declarations, sheet_of
from page.source_tree import Element, find_all, normalized_text, parse_source, visible_text
from render.renderer import bundled_fonts


BODY_OPENING = re.compile(r"<body\b", re.IGNORECASE)
HTML_OPENING = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
SKELETON_TAGS = re.compile(r"<!doctype[^>]*>|</?(?:html|head)\b[^>]*>", re.IGNORECASE)
UNPRINTED_TAGS = {"script", "style", "template", "link", "meta", "title", "base", "noscript"}
LOADED_BY = {"script": "src", "iframe": "src", "video": "src", "object": "data", "embed": "src", "canvas": "id"}
LABELS_MINIMUM = 2
DRAWN_TAGS = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"}
WRITE_IN_CELL = re.compile(r"(<td\b[^>]*)>\s*_{3,}\s*</td>", re.IGNORECASE)
WRITE_IN_ELEMENT = re.compile(r"(?P<opening><(?P<tag>span|div|p|b|strong|u|em|i)\b[^>]*)>\s*_{3,}\s*</(?P=tag)>", re.IGNORECASE)
WRITE_IN_PHRASE = re.compile(r"(?P<kept><(?P<tag>style|script|pre|svg|title)\b.*?</(?P=tag)>|<[^>]*>)|_{3,}", re.IGNORECASE | re.DOTALL)
WRITE_IN_ATTRIBUTE = "data-write-in"
WRITE_ON_ATTRIBUTE = "data-write-on"
WITHIN_WORDS = "within-words"
SPACE_BEFORE_A_PERCENT_SIGN = re.compile(r"(?<=\d) (?=%)")
SPAN_ATTRIBUTES = ("colspan", "rowspan")
SHOWN_TAGS = ("img", "svg", "input")
JOINERS_AND_VARIATION_SELECTORS = {0x200D: None, 0xFE0E: None, 0xFE0F: None}


@dataclass(frozen=True)
class PageSource:
    path: Path
    html: str
    root: Element
    sheet: Sheet
    page_margins: tuple[str, ...]

    @property
    def body(self) -> Element:
        return find_all(self.root, "body")[0]

    @property
    def sections(self) -> list[Element]:
        return [child for child in self.body.child_elements() if child.tag == "section"]

    def text(self) -> str:
        return normalized_text(" ".join(visible_text(section) for section in self.sections))



def complete_document(html: str) -> str:
    if BODY_OPENING.search(html):
        return html
    opening = HTML_OPENING.search(html)
    return f"{opening.group(0) if opening else '<html>'}<head></head><body>{SKELETON_TAGS.sub('', html)}</body></html>"


def read_page_source(path: Path, look: Look | None, chart_heights: dict[str, float] = {}) -> PageSource:
    html = with_charts_drawn(complete_document(read_text_input(str(path))), look, path.name, chart_heights)
    html = WRITE_IN_CELL.sub(rf"\1 {WRITE_IN_ATTRIBUTE}></td>", html)
    html = WRITE_IN_ELEMENT.sub(rf"\g<opening> {WRITE_ON_ATTRIBUTE}></\g<tag>>", html)
    html = WRITE_IN_PHRASE.sub(line_to_write_on, html)
    html = SPACE_BEFORE_A_PERCENT_SIGN.sub("&nbsp;", html)
    root = parse_source(html)
    stylesheet = "\n".join(child for style in find_all(root, "style") for child in style.children if isinstance(child, str))
    declarations = page_declarations(stylesheet)
    source = PageSource(path, html, root, sheet_of(declarations.get("size")), nonzero_margins(declarations))
    if not source.sections:
        raise OfficeFailure(NO_PAGE_SECTIONS.issue(f"{path.name} has no <section> directly in <body>", str(path)))
    return source


def line_to_write_on(mark: re.Match) -> str:
    if mark["kept"]:
        return mark["kept"]
    room = f'="{WITHIN_WORDS}"' if is_joined_to_words(mark) else ""
    return f"<span {WRITE_ON_ATTRIBUTE}{room}></span>"


def nonzero_margins(declarations: dict[str, str]) -> tuple[str, ...]:
    return tuple(f"{name}: {value}" for name, value in declarations.items() if name.startswith("margin") and re.search(r"[1-9]", value))


def source_issues(source: PageSource) -> list[Issue]:
    return outside_issues(source) + resource_issues(source) + repeated_drawing_issues(source) + [
        issue
        for number, section in enumerate(source.sections, start=1)
        for issue in section_issues(section, f"page {number}", source.path.parent)
    ]


def outside_issues(source: PageSource) -> list[Issue]:
    elements = [f"<{child.tag}>" for child in source.body.child_elements() if child.tag != "section" and child.tag not in UNPRINTED_TAGS]
    texts = [f'"{child.strip()[:40]}"' for child in source.body.children if isinstance(child, str) and child.strip()]
    outside = elements + texts
    return [CONTENT_OUTSIDE_PAGES.issue(f"not printed, because it lies beside the page sections: {', '.join(outside)}", "body")] if outside else []


def resource_issues(source: PageSource) -> list[Issue]:
    stylesheets = [element.attributes.get("href", "") for element in find_all(source.root, "link") if "stylesheet" in element.attributes.get("rel", "")]
    active = [f"<{element.tag}> {element.attributes.get(LOADED_BY[element.tag], '')}".strip() for element in source.root.descendants() if element.tag in LOADED_BY]
    asked = stylesheets + active
    return [RESOURCE_NOT_LOADED.issue(f"left out: {', '.join(asked)}", "page")] if asked else []


def section_issues(section: Element, location: str, directory: Path) -> list[Issue]:
    text = normalized_text(visible_text(section))
    return image_issues(section, location, directory) + drawing_issues(section, location) + chart_issues(section, location) + empty_column_issues(section, location) + placeholder_issues(text, location) + glyph_issues(text, location)


def drawn_shapes(drawing: Element) -> list[Element]:
    return [part for part in drawing.descendants() if part.tag in DRAWN_TAGS]


def labels(drawing: Element) -> list[Element]:
    return [text for text in find_all(drawing, "text") if visible_text(text).strip()]


def drawn_outline(drawing: Element) -> tuple:
    return tuple((shape.tag, tuple(sorted((name, value) for name, value in shape.attributes.items() if name != "class"))) for shape in drawn_shapes(drawing))


def drawing_issues(section: Element, location: str) -> list[Issue]:
    unnamed = [drawing for drawing in find_all(section, "svg") if len(labels(drawing)) < LABELS_MINIMUM]
    return [DRAWING_ORNAMENTAL.issue(f"{location} holds {len(unnamed)} <svg> that names fewer than {LABELS_MINIMUM} of its parts", location)] if unnamed else []


def chart_issues(section: Element, location: str) -> list[Issue]:
    return [CHART_SQUEEZED.issue(f"{location}: {figure.attributes['id']} is less than two thirds as high as a chart of its width", location) for figure in find_all(section, "figure") if CHART_CLASS in figure.classes and is_squeezed(figure)]


def empty_column_issues(section: Element, location: str) -> list[Issue]:
    empty = [name for table in find_all(section, "table") for name in empty_columns(table)]
    return [TABLE_COLUMN_EMPTY.issue(f"{location}: no row of its table has anything under {', '.join(map(repr, empty))}", location)] if empty else []


def empty_columns(table: Element) -> list[str]:
    rows = [[cell for cell in row.child_elements() if cell.tag in ("td", "th")] for row in find_all(table, "tr")]
    if not rows or len({len(row) for row in rows}) > 1 or any(name in cell.attributes for row in rows for cell in row for name in SPAN_ATTRIBUTES):
        return []
    texts = [[cell_content(cell) for cell in row] for row in rows]
    return [texts[0][index] or f"column {index + 1}" for index in columns_without_content(texts)]


def cell_content(cell: Element) -> str:
    shown = [part.tag for part in cell.descendants() if part.tag in SHOWN_TAGS]
    return normalized_text(visible_text(cell)) or "".join(shown) or (WRITE_IN_ATTRIBUTE if WRITE_IN_ATTRIBUTE in cell.attributes else "")


def repeated_drawing_issues(source: PageSource) -> list[Issue]:
    drawn = [(number, drawn_outline(drawing)) for number, section in enumerate(source.sections, start=1) for drawing in find_all(section, "svg") if drawn_shapes(drawing)]
    repeated = [number for index, (number, outline) in enumerate(drawn) if any(outline == earlier for _, earlier in drawn[:index])]
    return [DRAWING_ORNAMENTAL.issue(f"page {number} repeats a drawing of an earlier place", f"page {number}") for number in dict.fromkeys(repeated)]


def image_problem(source: str, directory: Path) -> str:
    if not source:
        return "an <img> has no src"
    if source.startswith("data:"):
        return ""
    if source.startswith(("http:", "https:")):
        return f"{source} is remote and the build does not fetch it"
    resolved = resolve_resource_path(source, directory)
    return "" if resolved is not None and resolved.exists() else f"{source} does not exist"


def image_issues(section: Element, location: str, directory: Path) -> list[Issue]:
    problems = [image_problem(image.attributes.get("src", "").strip(), directory) for image in find_all(section, "img")]
    return [IMAGE_NOT_FOUND.issue(f"{location}: {problem}", location) for problem in problems if problem]


def placeholder_issues(text: str, location: str) -> list[Issue]:
    found = sorted(set(PLACEHOLDER_PATTERN.findall(text)))
    return [PLACEHOLDER_LEFT.issue(f"{location} still shows {', '.join(found)}", location)] if found else []


def glyph_issues(text: str, location: str) -> list[Issue]:
    missing = uncovered_characters(text.translate(JOINERS_AND_VARIATION_SELECTORS), list(bundled_fonts()))
    if not missing:
        return []
    return [GLYPH_NOT_COVERED.issue(f"{location}: no font the skill ships draws {' '.join(missing)}; each shows as an empty box", location, suggestion="write a word instead")]
