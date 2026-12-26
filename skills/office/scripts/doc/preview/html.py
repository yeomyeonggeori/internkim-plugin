from __future__ import annotations

from charts.svg import chart_svg
from doc.preview.layout import BreakLayout, Fragment, Line, ParagraphLayout, TableLayout, trimmed
from doc.preview.pagination import NOTE_SEPARATOR_PIXELS, Page, ParagraphSlice, TableSlice
from doc.preview.css import border_value
from doc.preview.model import FieldItem, ParagraphBlock, TableBlock
from render.office_preview import escaped, page_section, pixels, positioned, style_attribute
from fonts.preview import draws_scripts_apart, script_font_family, script_runs


FLEX_ALIGNMENT = {"center": "center", "right": "flex-end"}
TAB_SLACK_PIXELS = 0.5
VERTICAL_JUSTIFY = {"top": "flex-start", "center": "center", "bottom": "flex-end"}


class PageWriter:
    def __init__(self, page_number: int, page_count: int, shown_number: int):
        self.page_number = page_number
        self.page_count = page_count
        self.shown_number = shown_number

    def page_html(self, page: Page) -> str:
        geometry = page.geometry
        width = geometry.content_width
        parts = [watermark_image_html(page)] if page.section.watermark_image else []
        parts.append(positioned(geometry.margin_left, page.body_top, width, "".join(self.placed_html(item) for item in page.placed)))
        if page.header:
            parts.append(positioned(geometry.margin_left, geometry.header_distance, width, self.layouts_html(page.header)))
        if page.footer:
            footer_height = sum(layout.height for layout in page.footer)
            parts.append(positioned(geometry.margin_left, geometry.height - geometry.footer_distance - footer_height, width, self.layouts_html(page.footer)))
        if page.notes:
            parts.append(self.notes_html(page))
        if page.section.watermark:
            parts.append(watermark_html(page))
        return page_section(self.page_number, geometry, "".join(parts))

    def notes_html(self, page: Page) -> str:
        geometry = page.geometry
        note_layouts = [layout for note in page.notes for layout in note.note_layouts]
        top = page.body_bottom - page.notes_height
        separator = f'<div{style_attribute({"width": "33%", "height": pixels(NOTE_SEPARATOR_PIXELS), "border-top": "1px solid #000000", "box-sizing": "border-box", "margin-top": "6px"})}></div>'
        return positioned(geometry.margin_left, top, geometry.content_width, separator + self.layouts_html(note_layouts))

    def placed_html(self, placed) -> str:
        if isinstance(placed, ParagraphSlice):
            return self.paragraph_html(placed.layout, placed.first_line, placed.last_line, placed.space_before_suppressed)
        if isinstance(placed, TableSlice):
            return self.table_html(placed.layout, placed.rows)
        return ""

    def layouts_html(self, layouts: list) -> str:
        return "".join(self.layout_html(layout) for layout in layouts)

    def layout_html(self, layout) -> str:
        if isinstance(layout, ParagraphLayout):
            return self.paragraph_html(layout, 0, len(layout.lines))
        if isinstance(layout, TableLayout):
            return self.table_html(layout, list(range(len(layout.row_heights))))
        if isinstance(layout, BreakLayout):
            return ""
        return ""

    def paragraph_html(self, layout: ParagraphLayout, first: int, last: int, space_before_suppressed: bool = False) -> str:
        block = layout.block
        is_start, is_end = first == 0, last == len(layout.lines)
        spacing = {
            "padding-top": pixels(block.space_before) if is_start and block.space_before and not space_before_suppressed else None,
            "padding-bottom": pixels(block.space_after) if is_end and block.space_after else None,
        }
        lines = "".join(self.line_html(block.align, line) for line in layout.lines[first:last])
        return f"<div{style_attribute(spacing)}>{panel_html(block, layout.width, lines, is_start, is_end)}</div>"

    def line_html(self, align: str, line: Line) -> str:
        fragments = trimmed(line.fragments)
        declarations = {
            "height": pixels(line.height),
            "line-height": pixels(line.height),
            "white-space": "pre",
            "margin-left": pixels(line.start) if line.start else None,
            "width": pixels(max(line.available, 0)),
            "text-align": "left" if align == "justify" else align,
            "overflow": "visible",
        }
        if align == "justify" and not line.is_last:
            declarations["word-spacing"] = justify_spacing(fragments, line.available)
        if any(fragment.kind in ("image", "box", "chart") for fragment in fragments):
            declarations.update({"display": "flex", "align-items": "flex-end", "justify-content": FLEX_ALIGNMENT.get(align, "flex-start")})
        if any(fragment.fills_line for fragment in fragments):
            declarations.update({"display": "flex", "align-items": "baseline"})
        return f"<div{style_attribute(declarations)}>{self.fragments_html(fragments)}</div>"

    def fragments_html(self, fragments: list[Fragment]) -> str:
        pieces, text, style = [], "", None
        for fragment in fragments:
            if fragment.kind in ("text", "label", "note", "field") and fragment.style is not None:
                piece = self.field_text(fragment) if fragment.kind == "field" else fragment.text
                if fragment.kind == "label":
                    pieces.append(span(text, style))
                    pieces.append(f'<span{style_attribute({**fragment.style.declarations(), "display": "inline-block", "width": pixels(fragment.width)})}>{escaped(piece)}</span>')
                    text, style = "", None
                    continue
                if style is not None and fragment.style is not style:
                    pieces.append(span(text, style))
                    text = ""
                text, style = text + piece, fragment.style
                continue
            pieces.append(span(text, style))
            text, style = "", None
            pieces.append(self.object_html(fragment))
        pieces.append(span(text, style))
        return "".join(pieces)

    def field_text(self, fragment: Fragment) -> str:
        item = fragment.item
        return str(self.shown_number if isinstance(item, FieldItem) and item.kind == "page" else self.page_count)

    def object_html(self, fragment: Fragment) -> str:
        if fragment.fills_line:
            return f'<span{style_attribute({"flex": "1 1 0px"})}></span>'
        if fragment.kind == "tab":
            return f'<span{style_attribute({"display": "inline-block", "width": pixels(max(0.0, fragment.width - TAB_SLACK_PIXELS))})}></span>'
        if fragment.kind == "image":
            return f'<img src="{fragment.item.source}"{style_attribute({"width": pixels(fragment.width), "height": pixels(fragment.height), "vertical-align": "bottom"})}>'
        if fragment.kind == "chart":
            item = fragment.item
            box = {"display": "inline-block", "width": pixels(fragment.width), "height": pixels(fragment.height), "vertical-align": "bottom"}
            return f"<div{style_attribute(box)}>{chart_svg(item.model, fragment.width, fragment.height, item.look, fragment.text)}</div>"
        if fragment.kind == "box":
            box = {"display": "inline-block", "width": pixels(fragment.width), "height": pixels(fragment.height), "vertical-align": "bottom", "overflow": "hidden", "white-space": "normal"}
            return f"<div{style_attribute(box)}>{self.layouts_html(fragment.inner)}</div>"
        return ""

    def table_html(self, layout: TableLayout, rows: list[int]) -> str:
        block = layout.block
        positions = {row: index for index, row in enumerate(rows)}
        declarations = {
            "display": "grid",
            "grid-template-columns": " ".join(pixels(width) for width in block.columns),
            "grid-template-rows": " ".join(pixels(layout.row_heights[row]) for row in rows),
            "width": pixels(sum(block.columns)),
            "margin-left": table_offset(block),
        }
        first_shown = rows[0] if rows else 0
        cells = "".join(
            self.cell_html(cell, cell_layouts, positions, first_shown)
            for cell, cell_layouts in zip(block.cells, layout.cell_layouts)
            if cell.row in positions
        )
        return f"<div{style_attribute(declarations)}>{cells}</div>"

    def cell_html(self, cell, layouts: list, positions: dict, first_shown: int) -> str:
        borders = dict(cell.borders)
        if positions[cell.row] == 0 and cell.row != 0 and "top" not in borders:
            borders["top"] = cell.continuation_top
        row_span = sum(1 for row in range(cell.row, cell.row + cell.row_span) if row in positions)
        declarations = {
            "grid-column": f"{cell.column + 1} / span {cell.span}",
            "grid-row": f"{positions[cell.row] + 1} / span {max(row_span, 1)}",
            "box-sizing": "border-box",
            "padding": " ".join(pixels(value) for value in cell.padding),
            "background": cell.background,
            "display": "flex",
            "flex-direction": "column",
            "justify-content": VERTICAL_JUSTIFY.get(cell.vertical_align, "flex-start"),
            "overflow": "hidden",
            **{f"border-{side}": border_value(value) for side, value in borders.items() if border_value(value)},
        }
        return f"<div{style_attribute(declarations)}>{self.layouts_html(layouts)}</div>"


def panel_html(block: ParagraphBlock, width: float, lines: str, is_start: bool, is_end: bool) -> str:
    sides = [side for side, is_shown in (("top", is_start), ("right", True), ("bottom", is_end), ("left", True)) if is_shown and border_value(block.borders.get(side))]
    if not sides and not block.background:
        return lines
    reach = {side: block.border_space(side) if side in sides else 0.0 for side in ("top", "right", "bottom", "left")}
    left = min(block.indent_left, block.indent_left - block.hanging + block.first_line) - reach["left"]
    panel = {
        "position": "absolute",
        "left": pixels(left),
        "top": "0",
        "bottom": "0",
        "width": pixels(width - left - block.indent_right + reach["right"]),
        "box-sizing": "border-box",
        "background": block.background,
        **{f"border-{side}": border_value(block.borders[side]) for side in sides},
    }
    text = {"position": "relative", "padding-top": pixels(reach["top"]), "padding-bottom": pixels(reach["bottom"])}
    return f'<div style="position:relative"><div{style_attribute(panel)}></div><div{style_attribute(text)}>{lines}</div></div>'


def span(text: str, style) -> str:
    if not text:
        return ""
    if style is None:
        return escaped(text)
    if not draws_scripts_apart(style.font, text):
        return f"<span{style_attribute(style.declarations())}>{escaped(text)}</span>"
    return "".join(f'<span{style_attribute({**style.declarations(), "font-family": script_font_family(style.font, piece)})}>{escaped(piece)}</span>' for piece in script_runs(text))


def justify_spacing(fragments: list[Fragment], available: float) -> str | None:
    spaces = sum(1 for fragment in fragments if fragment.is_space)
    slack = available - sum(fragment.width for fragment in fragments)
    if spaces == 0 or slack <= 0:
        return None
    return pixels(slack / spaces)


def table_offset(block: TableBlock) -> str | None:
    if block.align == "center":
        return "auto"
    return pixels(block.indent) if block.indent else None


def watermark_image_html(page: Page) -> str:
    geometry, image = page.geometry, page.section.watermark_image
    picture = f'<img src="{image.source}"{style_attribute({"width": pixels(image.width), "height": pixels(image.height)})}>'
    return positioned((geometry.width - image.width) / 2, (geometry.height - image.height) / 2, image.width, picture)


def watermark_html(page: Page) -> str:
    geometry = page.geometry
    declarations = {"text-align": "center", "font-size": "96px", "font-weight": "700", "color": "#d9d9d9", "transform": "rotate(-45deg)", "white-space": "pre"}
    return positioned(0, geometry.height / 2 - 60, geometry.width, escaped(page.section.watermark), declarations)
