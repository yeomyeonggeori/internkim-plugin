from __future__ import annotations

from doc.blocks.charts import Chart
from doc.blocks.composition import Caption, FieldStrip, FigureRow, Lead, Section, Title
from doc.blocks.design import Spaces
from doc.blocks.markdown import CodeBlock, Equation, Image, ListItem, Quote, Table, ThematicBreak
from doc.blocks.stationery import LetterheadBlock, SignatureBlock


OBJECTS = (Table, Chart, Image, CodeBlock, FigureRow, FieldStrip, ThematicBreak, Equation)
OPENING_SPACES = {Title: "title", Lead: "lead", FieldStrip: "fields", FigureRow: "figures"}


def space_above(previous, block, spaces: Spaces) -> float:
    if previous is None:
        return 0.0
    if isinstance(previous, LetterheadBlock):
        return spaces.letterhead
    if isinstance(block, SignatureBlock):
        return spaces.signature
    if isinstance(block, FigureRow) and block.is_under_fields:
        return 0.0
    if type(block) in OPENING_SPACES:
        return getattr(spaces, OPENING_SPACES[type(block)])
    if isinstance(block, Section):
        return section_space(previous, block, spaces)
    if isinstance(block, Quote) or isinstance(previous, Quote):
        return spaces.callout
    if isinstance(previous, Caption) and previous.is_above:
        return spaces.caption
    if isinstance(block, Caption):
        return spaces.object if block.is_above else spaces.caption
    if isinstance(previous, (Title, Lead, *OBJECTS)) or isinstance(block, OBJECTS):
        return spaces.object
    if isinstance(block, ListItem) and isinstance(previous, ListItem) and not block.starts_list:
        return spaces.item
    return spaces.paragraph


def section_space(previous, section: Section, spaces: Spaces) -> float:
    if section.level == 1:
        return spaces.section
    return spaces.object if isinstance(previous, Section) else spaces.subsection
