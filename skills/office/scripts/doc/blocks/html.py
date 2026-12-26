from __future__ import annotations

from dataclasses import dataclass, replace
import html
import mimetypes
from pathlib import Path

from charts.svg import chart_svg
from core.figure_phrase import FigurePhrase
from core.skill_paths import ASSETS_PATH
from core.units import millimetres_to_pixels
from doc.blocks.charts import Chart
from doc.blocks.composition import Caption, FieldStrip, FigureRow, Kind, Lead, Section, Title
from doc.blocks.design import BULLETS, POINTS_PER_MILLIMETRE, SECTION_VOICES, Design
from doc.blocks.grids import field_grid, figure_grid, number_width, rows_kept_together, table_grid, unit_gap, when_width, with_shared_edges
from doc.blocks.latex_math import LatexNotReadable, latex_html
from doc.blocks.markdown import CodeBlock, Equation, Image, ListItem, PageBreak, Paragraph, Quote, Table, ThematicBreak, inline_segments, link_parts, math_latex
from doc.blocks.spacing import space_above
from doc.blocks.stationery import LetterheadBlock, SignatureBlock
from doc.blocks.steps import Steps
from doc.blocks.unbroken import unbroken
from doc.model.charts import specification
from look.charts import CHART_HEIGHT_RATIO
from paperwork.stationery import letterhead_html, signer_html, stationery_css
from render.office_preview import data_uri


CSS_PATH = ASSETS_PATH / "document-pdf" / "document-pdf.css"
WRITE_IN_CLASS = ' class="write-in"'
FULL_WIDTH = (Kind, Title, Lead, FieldStrip, FigureRow, LetterheadBlock, SignatureBlock)
FLOWING = (Kind, Title, Lead, Paragraph, Caption, Equation, LetterheadBlock, SignatureBlock)


@dataclass(frozen=True)
class SizedImage:
    alt: str
    data: bytes
    suffix: str
    width: int
    height: int

    @property
    def source(self) -> str:
        return file_data_uri(self.data, f"image{self.suffix}")


def document_css(design: Design) -> str:
    return "\n".join([design.rhythm.css(stationery_css()), design.stylesheet(), CSS_PATH.read_text(encoding="utf-8")])


def document_html(blocks: list, design: Design, blocks_on_new_page: frozenset[int] = frozenset()) -> str:
    blocks = with_shared_edges(design, blocks)
    numbers = number_width(design, [block for block in blocks if isinstance(block, Section)])
    parts, previous, index = [], None, 0
    while index < len(blocks):
        end = group_end(blocks, index)
        space = space_above(previous, blocks[index], design.spaces)
        starts_page = index in blocks_on_new_page or isinstance(previous, PageBreak)
        parts.append(group_html(blocks[index:end], design, space, starts_page))
        previous, index = blocks[end - 1], end
    return f'<article class="document body" lang="{design.language}" style="--number-width:{numbers:.2f}pt">\n' + "\n".join(part for part in parts if part) + "\n</article>"


def group_end(blocks: list, index: int) -> int:
    end = index + 1
    if isinstance(blocks[index], ListItem):
        while end < len(blocks) and isinstance(blocks[end], ListItem) and not blocks[end].starts_list:
            end += 1
    elif isinstance(blocks[index], Caption) and blocks[index].is_above:
        end += 1
        end += end < len(blocks) and isinstance(blocks[end], Caption) and not blocks[end].is_above
    elif index + 1 < len(blocks) and isinstance(blocks[index + 1], Caption) and not blocks[index + 1].is_above:
        end += 1
    return end


def group_html(blocks: list, design: Design, space: float, starts_page: bool) -> str:
    if isinstance(blocks[0], PageBreak):
        return ""
    inner = html_list(blocks, design) if isinstance(blocks[0], ListItem) else "".join(block_html(block, design, space_above(blocks[position - 1] if position else None, block, design.spaces)) for position, block in enumerate(blocks))
    declarations = {
        "margin-top": f"{space:.2f}mm",
        "margin-left": f"{block_indent(blocks, design):.2f}pt",
        "break-before": "page" if starts_page else "",
        "break-inside": "avoid" if is_kept_together(blocks, design) else "",
    }
    return f'<div class="group"{style(declarations)}>{inner}</div>'


def is_kept_together(blocks: list, design: Design) -> bool:
    first = blocks[0]
    if isinstance(first, (ListItem, CodeBlock)) or any(row_count(block) > rows_kept_together(design, block) for block in blocks):
        return False
    return len(blocks) > 1 or not isinstance(first, FLOWING)


def row_count(block) -> int:
    return len(block.rows) if isinstance(block, Table) else len(block.entries) if isinstance(block, Steps) else 1


def block_indent(blocks: list, design: Design) -> float:
    if isinstance(blocks[0], FULL_WIDTH) or (isinstance(blocks[0], Section) and blocks[0].level == 1):
        return 0.0
    tables = [table_grid(design, block).indent for block in blocks if isinstance(block, Table)]
    return min(tables) if tables else design.indent * POINTS_PER_MILLIMETRE


def style(declarations: dict[str, str]) -> str:
    written = "; ".join(f"{name}: {value}" for name, value in declarations.items() if value)
    return f' style="{html.escape(written, quote=True)}"' if written else ""


def block_html(block, design: Design, space: float = 0.0) -> str:
    above = style({"margin-top": f"{space:.2f}mm" if space else ""})
    if isinstance(block, Kind):
        return f'<p class="kind">{inline_html(block.text)}</p>'
    if isinstance(block, Title):
        return f'<h1 class="title">{inline_html(unbroken(block.text, block.stated_values))}</h1>'
    if isinstance(block, Lead):
        return f'<p class="lead">{inline_html(block.text)}</p>'
    if isinstance(block, FieldStrip):
        return fields_html(block, design)
    if isinstance(block, FigureRow):
        return figures_html(block, design)
    if isinstance(block, Steps):
        return steps_html(block, design)
    if isinstance(block, Section):
        return section_html(block)
    if isinstance(block, Caption):
        return f'<p class="caption"{above}>{inline_html(block.text)}</p>'
    if isinstance(block, Table):
        return table_html(block, design, above)
    if isinstance(block, Quote):
        return f"<blockquote>{inline_html(block.text)}</blockquote>"
    if isinstance(block, Chart):
        return chart_html(block, design, above)
    if isinstance(block, SizedImage):
        return f'<img src="{block.source}" alt="{html.escape(block.alt, quote=True)}"{style({"width": f"{block.width}px", "height": f"{block.height}px"})}>'
    if isinstance(block, Image):
        return f'<img src="{html.escape(block.source, quote=True)}" alt="{html.escape(block.alt, quote=True)}">'
    if isinstance(block, ThematicBreak):
        return "<hr>"
    if isinstance(block, Equation):
        return f'<div class="equation">{math_html(block.latex, block.text, display=True)}</div>'
    if isinstance(block, CodeBlock):
        return f'<pre class="code">{html.escape(block.text)}</pre>'
    if isinstance(block, LetterheadBlock):
        return letterhead_html(block.letterhead)
    if isinstance(block, SignatureBlock):
        return signer_html(block.signer, block.alignment)
    return f"<p>{inline_html(block.text)}</p>"


def section_html(section: Section) -> str:
    tag, voice = f"h{section.level + 1}", SECTION_VOICES[section.level - 1]
    number = f'<span class="number">{section.number}</span> ' if section.number else ""
    return f'<{tag} class="{voice}">{number}<span class="words">{inline_html(unbroken(section.text))}</span></{tag}>'


def fields_html(strip: FieldStrip, design: Design) -> str:
    grid = field_grid(design, strip)
    rows = "".join("<div>" + "".join(f'<div{style({"width": f"{width:.2f}pt"})}><p class="field-label">{inline_html(pair.label)}</p><p class="field-value">{inline_html(pair.value)}</p></div>' for pair, width in zip(row, grid.widths)) + "</div>" for row in grid.rows)
    if grid.is_stacked:
        rows = "".join(f'<div><p class="field-label"{style({"width": f"{grid.widths[0]:.2f}pt"})}>{inline_html(pair.label)}</p><p class="field-value"{style({"width": f"{grid.widths[1]:.2f}pt"})}>{inline_html(pair.value)}</p></div>' for (pair,) in grid.rows)
    classes = ["fields", *(["stacked"] if grid.is_stacked else []), *(["attached"] if strip.is_under_letterhead else []), *(["over-section"] if strip.is_over_section else [])]
    return f'<div class="{" ".join(classes)}">{rows}</div>'


def figures_html(row: FigureRow, design: Design) -> str:
    grid = figure_grid(design, row)
    cells = "".join(
        f'<div{style({"width": f"{width:.2f}pt"})}><p class="figure"{style({"font-size": f"{grid.size:g}pt", "color": f"var(--{design.figure_color})" if index == 0 else "", **({"display": "block", "white-space": "normal"} if grid.is_wrapped else {})})}>{phrase_html(figure.phrase)}</p><p class="figure-caption">{inline_html(figure.caption)}</p></div>'
        for index, (figure, width) in enumerate(zip(row.figures, grid.widths))
    )
    classes = ["figures", *(["attached"] if row.is_under_fields else []), *(["over-section"] if row.is_over_section else [])]
    return f'<div class="{" ".join(classes)}">{cells}</div>'


def steps_html(steps: Steps, design: Design) -> str:
    width = style({"width": f"{when_width(design, steps):.2f}pt"})
    return "".join(
        f'<div class="step"{style({"margin-top": f"{design.spaces.item:.2f}mm" if index else ""})}><p class="step-when"{width}>{inline_html(step.when)}</p><p class="words">{inline_html(step.text)}</p></div>'
        for index, step in enumerate(steps.entries)
    )


def phrase_html(phrase: FigurePhrase) -> str:
    return f"{words_html(phrase.lead_in)}{html.escape(phrase.number)}{words_html(phrase.unit, has_gap=unit_gap(phrase) > 0)}"


def words_html(words: str, has_gap: bool = False) -> str:
    return f'<span class="figure-unit"{style({"color": "var(--ink)", "margin-left": "var(--width-unit)" if has_gap else ""})}>{html.escape(words)}</span>' if words else ""


def table_html(table: Table, design: Design, above: str = "") -> str:
    widths = table_grid(design, table).widths
    header, *body = (row_html(row, "td" if index else "th", voice, alignments, widths) for index, (row, voice, alignments) in enumerate(zip(table.rows, table.row_voices(), table.row_alignments())))
    return f'<table{WRITE_IN_CLASS if table.write_in_columns else ""}{above}><thead>{header}</thead><tbody>{"".join(body)}</tbody></table>'


def row_html(row: list[str], tag: str, voice: str, alignments: tuple[str, ...], widths: tuple[float, ...]) -> str:
    cells = "".join(f'<{tag} class="{voice}"{style({"width": f"{width:.2f}pt", "text-align": alignment})}>{inline_html(cell)}</{tag}>' for cell, alignment, width in zip(row, alignments, widths))
    return f'<tr class="{voice}">{cells}</tr>'


def chart_html(chart: Chart, design: Design, above: str = "") -> str:
    drawn = specification(chart.specification, design.look.reading_scale)
    width = millimetres_to_pixels(design.page.text_width - design.indent)
    svg = chart_svg(drawn.model(), width, width * CHART_HEIGHT_RATIO, drawn.look_in(design.colors), design.look.seeds.text)
    return f'<figure class="chart"{above}>{svg}</figure>'


def html_list(items: list[ListItem], design: Design) -> str:
    output: list[str] = []
    open_tags: list[str] = []
    counts: list[int] = []
    for item in items:
        tag = "ol" if item.is_numbered else "ul"
        while len(open_tags) > item.level + 1 or (len(open_tags) == item.level + 1 and open_tags[-1] != tag):
            output.append(f"</li></{open_tags.pop()}>")
            counts.pop()
        if len(open_tags) == item.level + 1:
            output.append("</li>")
        while len(open_tags) < item.level + 1:
            output.append(f"<{tag}>")
            open_tags.append(tag)
            counts.append(0)
        counts[-1] += 1
        marker = f"{counts[-1]}." if item.is_numbered else BULLETS[min(item.level, len(BULLETS) - 1)]
        output.append(f'<li{style({"margin-top": f"{design.spaces.item:.2f}mm" if len(output) > 1 else ""})}><span class="marker" aria-hidden="true">{marker}</span>{inline_html(item.text)}')
    while open_tags:
        output.append(f"</li></{open_tags.pop()}>")
    return "".join(output)


def inline_html(text: str) -> str:
    parts = []
    for segment in inline_segments(text):
        link = link_parts(segment)
        latex = math_latex(segment)
        if latex is not None:
            parts.append(math_html(latex, segment))
        elif link:
            parts.append(f'<a href="{html.escape(link[1], quote=True)}">{inline_html(link[0])}</a>')
        elif segment.startswith("**") and segment.endswith("**") and len(segment) > 4:
            parts.append(f"<strong>{html.escape(segment[2:-2])}</strong>")
        elif segment.startswith("*") and segment.endswith("*") and len(segment) > 2:
            parts.append(f"<em>{html.escape(segment[1:-1])}</em>")
        elif segment.startswith("`") and segment.endswith("`") and len(segment) > 2:
            parts.append(f"<code>{html.escape(segment[1:-1])}</code>")
        else:
            parts.append(html.escape(segment).replace("&lt;br&gt;", "<br>").replace("\n", "<br>"))
    return "".join(parts)


def math_html(latex: str, source: str, display: bool = False) -> str:
    try:
        return latex_html(latex, display)
    except LatexNotReadable:
        return html.escape(source)


def file_data_uri(blob: bytes, name: str) -> str:
    return data_uri(mimetypes.guess_type(name)[0] or "application/octet-stream", blob)


def embedded_image(block, source_directory: Path):
    if not isinstance(block, Image):
        return block
    image_path = source_directory / block.source
    if block.source.startswith(("http://", "https://", "data:")) or not image_path.is_file():
        return block
    return replace(block, source=file_data_uri(image_path.read_bytes(), image_path.name))
