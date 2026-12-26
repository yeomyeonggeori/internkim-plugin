from __future__ import annotations

from doc.blocks.charts import Chart
from doc.blocks.figures import Figures
from doc.blocks.markdown import CELL_LINE_BREAK_PATTERN, LINK_PATTERN, Heading, ListItem, Paragraph, Quote, Table, strip_inline_markers
from doc.blocks.steps import Steps
from delivery.units import Units, grid_units, series_units, text_units
from schemas.claims import PLACE_SEPARATOR


def units_of_blocks(blocks: list) -> Units:
    parts, title = [], ""
    for index, block in enumerate(blocks):
        title = plain(block.text) if isinstance(block, Heading) else title
        parts.append(units_of_block(block, f"blocks/{index}", title))
    return Units.joined(parts)


def units_of_block(block, path: str, title: str) -> Units:
    if isinstance(block, (Heading, Paragraph, ListItem, Quote)):
        return text_units(plain(block.text), path, title or plain(block.text))
    if isinstance(block, Table):
        return grid_units([[plain(cell) for cell in row] for row in block.rows], path, title or "table")
    if isinstance(block, Figures):
        return labelled_units(block.entries, path, title)
    if isinstance(block, Steps):
        return labelled_units([(step.when, step.text) for step in block.entries], path, title)
    if isinstance(block, Chart):
        return series_units(block.specification, path, title or "chart")
    return Units()


def labelled_units(entries, path: str, title: str) -> Units:
    return Units.joined(text_units(text, f"{path}/{index}", PLACE_SEPARATOR.join(part for part in (title, label) if part)) for index, (label, text) in enumerate(entries))


def plain(text: str) -> str:
    return strip_inline_markers(LINK_PATTERN.sub(r"\1", CELL_LINE_BREAK_PATTERN.sub("\n", text)))
