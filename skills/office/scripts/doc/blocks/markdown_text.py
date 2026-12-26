from __future__ import annotations

from doc.blocks.charts import FENCE, Chart
from doc.blocks.figures import Figures
from doc.blocks.markdown import CodeBlock, Equation, Heading, Image, ListItem, Quote, Table, ThematicBreak
from doc.blocks.stationery import LetterheadBlock, SignatureBlock
from doc.blocks.steps import Steps


LIST_INDENT = "   "
DIVIDER_CELLS = {"": "---", "left": ":---", "center": ":---:", "right": "---:"}


def markdown_text(blocks: list) -> str:
    lines: list[str] = []
    previous = None
    for block in blocks:
        if lines and not (isinstance(block, ListItem) and isinstance(previous, ListItem)):
            lines.append("")
        lines.extend(markdown_lines(block))
        previous = block
    return "\n".join(lines).rstrip() + "\n"


def markdown_lines(block) -> list[str]:
    if isinstance(block, Heading):
        return [f"{'#' * block.level} {block.text}"]
    if isinstance(block, ListItem):
        marker = "1." if block.is_numbered else "-"
        return [f"{LIST_INDENT * block.level}{marker} {block.text}"]
    if isinstance(block, Table):
        return table_markdown(stressed_total(block), block.alignments)
    if isinstance(block, Quote):
        return [f"> {line}" for line in block.text.split("\n")]
    if isinstance(block, Image):
        return [f"![{block.alt}]({block.source})"]
    if isinstance(block, (Chart, Figures, Steps)):
        return block.source().split("\n")
    if isinstance(block, ThematicBreak):
        return ["---"]
    if isinstance(block, Equation):
        return [block.text]
    if isinstance(block, CodeBlock):
        return [f"{FENCE}{block.language}", *block.text.split("\n"), FENCE]
    if isinstance(block, (LetterheadBlock, SignatureBlock)):
        return [f"{line}  " for line in block.text.split("\n")]
    return block.text.split("\n")


def stressed_total(table: Table) -> list[list[str]]:
    if not table.has_total:
        return table.rows
    return [*table.rows[:-1], [f"**{cell}**" if cell else cell for cell in table.rows[-1]]]


def table_markdown(rows: list[list[str]], alignments: tuple[str, ...] = ()) -> list[str]:
    if not rows:
        return []
    width = max(len(row) for row in rows)
    padded = [[markdown_cell(row[index]) if index < len(row) else "" for index in range(width)] for row in rows]
    divider = "| " + " | ".join(DIVIDER_CELLS[alignments[index] if index < len(alignments) else ""] for index in range(width)) + " |"
    return ["| " + " | ".join(padded[0]) + " |", divider, *("| " + " | ".join(row) + " |" for row in padded[1:])]


def markdown_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", "<br>")
