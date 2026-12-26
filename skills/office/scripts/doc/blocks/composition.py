from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import groupby
import re

from core.figure_phrase import FigurePhrase, figure_phrase, holds_a_number
from doc.blocks.charts import Chart
from doc.blocks.figures import Figures
from doc.blocks.markdown import CodeBlock, Equation, Heading, Image, ListItem, Paragraph, Quote, Table, ThematicBreak, emphasized_whole, strip_inline_markers
from doc.blocks.stationery import LetterheadBlock, SignatureBlock
from doc.blocks.steps import Step, Steps
from doc.blocks.writing_grid import crossed
from doc.model.table_columns import cell_figure, columns_with_words, ready_to_write_in, with_figures_aligned, with_room_to_write, without_missing_values, write_in_columns
from schemas.text_blanks import display_width


KIND_WIDTH_MAXIMUM = 60
LEAD_WIDTH_MAXIMUM = 320
FACT_WIDTH_MAXIMUM = 160
DIGIT = re.compile(r"\d")
INTRODUCTION_WIDTH_MAXIMUM = 200
SECTION_DEPTH = 3
NUMBERED_SECTIONS_MINIMUM = 3
LETTER_OPENING_BLOCKS = 2
FOLLOWS_THE_STYLE = "auto"
COUNTING_WORDS = 2
SUMMED_ROWS_MINIMUM = 3
SUMMED_COLUMNS_MINIMUM = 2
FIELD_PAIR = re.compile(r"\*\*(?P<label>[^*\n]+?)\s*(?:[:：]\*\*|\*\*\s*[:：])[ \t]*(?P<value>[^\n]*)")
FIELD_SEPARATOR = re.compile(r"(?:\s*[\n·|/,]\s*|[ \t]{2,})(?=\*\*)")
PLAIN_FIELD_PAIR = re.compile(r"(?P<label>[^:：*\n]{1,24}?)\s*[:：][ \t]+(?P<value>\S[^\n]*)")
ORDINAL = re.compile(r"(\d+)[.)]\s+")
ENUMERATION_LETTER = re.compile(r"(\w)[.)]\s")


@dataclass(frozen=True)
class Kind:
    text: str


@dataclass(frozen=True)
class Title:
    text: str
    stated_values: tuple[str, ...] = ()


@dataclass(frozen=True)
class Lead:
    text: str


@dataclass(frozen=True)
class FieldPair:
    label: str
    value: str


@dataclass(frozen=True)
class FieldStrip:
    pairs: tuple[FieldPair, ...]
    is_stacked: bool = False
    is_under_letterhead: bool = False
    is_over_section: bool = False

    @property
    def text(self) -> str:
        return "\n".join(f"{pair.label} {pair.value}" for pair in self.pairs)


@dataclass(frozen=True)
class KeyFigure:
    caption: str
    phrase: FigurePhrase


@dataclass(frozen=True)
class FigureRow:
    figures: tuple[KeyFigure, ...]
    is_under_fields: bool = False
    is_over_section: bool = False

    @property
    def text(self) -> str:
        return "\n".join(f"{figure.phrase.text} {figure.caption}" for figure in self.figures)


@dataclass(frozen=True)
class Section:
    level: int
    text: str
    number: str = ""


@dataclass(frozen=True)
class Caption:
    text: str
    is_above: bool = False


OBJECTS = (Table, Chart, Image)
INTRODUCED = (*OBJECTS, FigureRow, ListItem, Steps, CodeBlock, Equation)
TITLE_BLOCK = (Kind, Title, Lead, FieldStrip, FigureRow)
OPENING = (ThematicBreak, Paragraph, ListItem, Table, FigureRow)


def composed(blocks: list, is_authored: bool = True) -> list:
    blocks = [read_values(block) for block in blocks]
    if is_letter(blocks):
        return sharing_section_rules(sections_leveled(with_captions(with_letter_fields(blocks)), False))
    title = title_index(blocks, is_authored)
    opening, body = ([], blocks) if title is None else split_opening(blocks, title, is_authored)
    return sharing_section_rules(sections_leveled(with_captions(without_doubled_rules([*opening, *body])), is_authored))


def inserted(blocks: list, has_title: bool) -> list:
    blocks = with_captions([read_values(block) for block in blocks])
    return [Section(max(1, block.level - has_title), strip_inline_markers(block.text), FOLLOWS_THE_STYLE) if isinstance(block, Heading) else block for block in blocks]


def read_values(block):
    if isinstance(block, Table):
        return aligned(crossed(block))
    if isinstance(block, (Paragraph, ListItem)):
        return replace(block, text=with_room_to_write(block.text))
    if isinstance(block, Steps):
        return replace(block, entries=tuple(replace(step, text=without_its_moment(step)) for step in block.entries))
    if isinstance(block, Figures):
        return FigureRow(tuple(KeyFigure(label, counted_once(figure_phrase(figure), label)) for label, figure in block.entries))
    return block


def without_its_moment(step: Step) -> str:
    told = re.fullmatch(rf"{re.escape(step.when)}\s*[\s:,–—-]\s*(?P<rest>\S.*)", step.text, re.DOTALL) if step.when else None
    return told["rest"] if told else step.text


def counted_once(phrase: FigurePhrase, caption: str) -> FigurePhrase:
    is_a_word_of_its_own = phrase.unit[:1].isspace()
    return replace(phrase, unit="") if is_a_word_of_its_own and phrase.unit.strip().casefold() in caption.casefold().split() else phrase


def with_letter_fields(blocks: list) -> list:
    pairs = {index: field_pairs(block.text) for index, block in enumerate(blocks[:LETTER_OPENING_BLOCKS]) if isinstance(block, Paragraph)}
    return [FieldStrip(tuple(pairs[index]), is_stacked=True, is_under_letterhead=True) if pairs.get(index) else block for index, block in enumerate(blocks)]


def aligned(table: Table) -> Table:
    if not table.rows:
        return table
    width = max(map(len, table.rows))
    rows = [[*row, *[""] * (width - len(row))] for row in table.rows]
    has_total = len(rows) > 2 and (is_bold_row(rows[-1]) or not is_one_of_a_series(rows) and sums_the_rows_above(rows))
    rows = [[strip_inline_markers(cell) if index == 0 or (has_total and index == len(rows) - 1) else cell for cell in row] for index, row in enumerate(rows)]
    to_write_in = write_in_columns(rows)
    rows = without_missing_values(rows, to_write_in)
    rows = [rows[0], *([(ready_to_write_in(cell) if index in to_write_in else cell) for index, cell in enumerate(row)] for row in rows[1:])]
    given = (*table.alignments, *[""] * (width - len(table.alignments)))
    return replace(table, rows=rows, write_in_columns=to_write_in, alignments=with_figures_aligned(rows, given), columns_with_words=columns_with_words(rows, given), has_total=has_total)


def is_bold_row(row: list[str]) -> bool:
    cells = [cell.strip() for cell in row if cell.strip()]
    return bool(cells) and all(cell.startswith("**") and cell.endswith("**") and len(cell) > 4 for cell in cells)


def is_one_of_a_series(rows: list[list[str]]) -> bool:
    *above, last = [DIGIT.sub("0", row[0]) for row in rows[1:]]
    return holds_a_number(last) and last in above


def sums_the_rows_above(rows: list[list[str]]) -> bool:
    *above, last = [[figure_amount(cell) for cell in row] for row in rows[1:]]
    summed = [index for index, total in enumerate(last) if total is not None and is_sum_of([row[index] for row in above], total)]
    needed = 1 if len(above) >= SUMMED_ROWS_MINIMUM else SUMMED_COLUMNS_MINIMUM
    return len(summed) >= needed


def is_sum_of(amounts: list[Decimal | None], total: Decimal) -> bool:
    return len(amounts) > 1 and total != 0 and all(amount is not None for amount in amounts) and sum(amounts) == total


def figure_amount(cell: str) -> Decimal | None:
    figure = cell_figure(cell)
    return figure.amount if figure is not None else None


def title_index(blocks: list, is_authored: bool) -> int | None:
    first = next((index for index, block in enumerate(blocks) if isinstance(block, Heading)), None)
    if first is None or blocks[first].level != 1:
        return None
    if first == 0:
        return 0 if is_authored or sum(1 for block in blocks if isinstance(block, Heading) and block.level == 1) == 1 else None
    return first if is_authored and first == 1 and is_kind(blocks[0]) else None


def is_kind(block) -> bool:
    return isinstance(block, Paragraph) and "\n" not in block.text and not field_pairs(block.text) and display_width(block.text) <= KIND_WIDTH_MAXIMUM


def split_opening(blocks: list, title: int, is_authored: bool) -> tuple[list, list]:
    title_text = strip_inline_markers(blocks[title].text)
    if not is_authored:
        return [Title(title_text)], blocks[title + 1:]
    end = next((index for index in range(title + 1, len(blocks)) if not isinstance(blocks[index], OPENING)), len(blocks))
    kind = [Kind(strip_inline_markers(blocks[0].text))] if title and not is_same_text(blocks[0].text, title_text) else []
    before_a_section = end < len(blocks) and isinstance(blocks[end], (Heading, Quote))
    opening = read_opening(blocks[title + 1:end], before_a_section)
    stated = tuple(pair.value for block in opening if isinstance(block, FieldStrip) for pair in block.pairs if pair.value in title_text)
    return [*kind, Title(title_text, stated), *opening], blocks[end:]


def is_same_text(first: str, second: str) -> bool:
    return strip_inline_markers(first).casefold().split() == second.casefold().split()


def read_opening(blocks: list, before_a_section: bool) -> list:
    pairs, rest = taken_fields(blocks)
    figures = [block for block in rest if isinstance(block, FigureRow)]
    rest = [block for block in rest if not isinstance(block, FigureRow)]
    written = [block for block in rest if not isinstance(block, ThematicBreak)]
    paragraphs = [block for block in written if isinstance(block, Paragraph)]
    has_lead = before_a_section and len(paragraphs) == 1 and written[0] is paragraphs[0] and is_lead(paragraphs[0])
    told = [pair for pair in pairs if before_a_section and display_width(pair.value) > FACT_WIDTH_MAXIMUM]
    pairs = [pair for pair in pairs if pair not in told]
    sentences = [Paragraph(f"**{pair.label}:** {pair.value}") for pair in told]
    opening = paragraphs[:1] if has_lead else [] if paragraphs else sentences[:1]
    return [
        *(Lead(paragraph.text) if is_lead(paragraph) else paragraph for paragraph in opening),
        *([FieldStrip(tuple(pairs), is_stacked=not before_a_section)] if pairs else []),
        *(replace(row, is_under_fields=bool(pairs) and index == 0) for index, row in enumerate(figures)),
        *(sentence for sentence in sentences if sentence not in opening),
        *(written[1:] if has_lead else rest),
    ]


def is_lead(paragraph: Paragraph) -> bool:
    return "\n" not in paragraph.text and display_width(paragraph.text) <= LEAD_WIDTH_MAXIMUM


def taken_fields(blocks: list) -> tuple[list[FieldPair], list]:
    pairs, rest = [], []
    for is_list, run in groupby(blocks, key=lambda block: isinstance(block, ListItem)):
        members = list(run)
        read = [title_field_pairs(block.text) if isinstance(block, Paragraph) else field_pairs(block.text) if isinstance(block, ListItem) and not block.is_numbered else [] for block in members]
        for block, block_pairs in zip(members, read):
            is_field = bool(block_pairs) and (not is_list or all(read))
            pairs.extend(block_pairs if is_field else [])
            rest.extend([] if is_field else [block])
    return pairs, rest


def title_field_pairs(text: str) -> list[FieldPair]:
    lines = text.strip().split("\n")
    return field_pairs(text) or (pairs_read(PLAIN_FIELD_PAIR, lines) if len(lines) > 1 else [])


def field_pairs(text: str) -> list[FieldPair]:
    return pairs_read(FIELD_PAIR, FIELD_SEPARATOR.split(text.strip()))


def pairs_read(shape: re.Pattern, parts: list[str]) -> list[FieldPair]:
    matches = [shape.fullmatch(part.strip()) for part in parts]
    return [FieldPair(match["label"].strip(), match["value"].strip()) for match in matches] if all(matches) else []


def without_doubled_rules(blocks: list) -> list:
    return [block for index, block in enumerate(blocks) if not (isinstance(block, ThematicBreak) and is_ruled_already(blocks, index))]


def is_ruled_already(blocks: list, index: int) -> bool:
    previous, following = blocks[index - 1] if index else None, blocks[index + 1] if index + 1 < len(blocks) else None
    return previous is None or following is None or isinstance(previous, TITLE_BLOCK) or isinstance(following, (Heading, ThematicBreak))


def sharing_section_rules(blocks: list) -> list:
    return [replace(block, is_over_section=True) if isinstance(block, (FieldStrip, FigureRow)) and is_ruled_section(block_at(blocks, index + 1)) else block for index, block in enumerate(blocks)]


def is_ruled_section(block) -> bool:
    return isinstance(block, Section) and block.level == 1


def with_captions(blocks: list) -> list:
    return [captioned(blocks, index) if isinstance(block, Paragraph) else block for index, block in enumerate(blocks)]


def captioned(blocks: list, index: int):
    text = emphasized_whole(blocks[index].text)
    is_under, is_over = isinstance(block_at(blocks, index - 1), OBJECTS), isinstance(block_at(blocks, index + 1), OBJECTS)
    if not text or not is_under and not is_over:
        return blocks[index]
    return Caption(text, is_above=is_over and (not is_under or names_the_next(blocks, index)))


def names_the_next(blocks: list, index: int) -> bool:
    if is_emphasized(block_at(blocks, index - 2)):
        return True
    return isinstance(blocks[index + 1], Table) and not is_emphasized(block_at(blocks, index + 2))


def is_emphasized(block) -> bool:
    return isinstance(block, Paragraph) and bool(emphasized_whole(block.text))


def block_at(blocks: list, index: int):
    return blocks[index] if 0 <= index < len(blocks) else None


def introduces(blocks: list, index: int) -> bool:
    block, following = blocks[index], block_at(blocks, index + 1)
    is_introduced = isinstance(following, INTRODUCED) or isinstance(following, Caption) and following.is_above
    return is_introduced and isinstance(block, Paragraph) and display_width(block.text) <= INTRODUCTION_WIDTH_MAXIMUM


def sections_leveled(blocks: list, is_authored: bool) -> list:
    levels = [block.level for block in blocks if isinstance(block, Heading)]
    if not levels:
        return blocks
    shift = min(levels) - 1
    sections = [Section(min(block.level - shift, SECTION_DEPTH), strip_inline_markers(block.text)) for block in blocks if isinstance(block, Heading)]
    leveled = iter(numbered(sections) if is_authored else sections)
    return [next(leveled) if isinstance(block, Heading) else block for block in blocks]


def numbered(sections: list[Section]) -> list[Section]:
    leading = [section for section in sections if section.level == 1]
    ordinals = [ORDINAL.match(section.text) for section in leading]
    written = [int(ordinal[1]) for ordinal in ordinals if ordinal]
    if written:
        return [with_written_number(section) for section in sections] if written == list(range(1, len(written) + 1)) else sections
    if len(leading) < NUMBERED_SECTIONS_MINIMUM or counts_itself([section.text for section in leading]):
        return sections
    numbers = iter(range(1, len(leading) + 1))
    return [replace(section, number=str(next(numbers))) if section.level == 1 else section for section in sections]


def with_written_number(section: Section) -> Section:
    ordinal = ORDINAL.match(section.text) if section.level == 1 else None
    return replace(section, number=ordinal[1], text=section.text[ordinal.end():]) if ordinal else section


def counts_itself(headings: list[str]) -> bool:
    letters = [ENUMERATION_LETTER.match(heading) for heading in headings]
    return sum(1 for letter in letters if letter) > 1 or any(count_up([heading.split()[position:position + 1] for heading in headings]) for position in range(COUNTING_WORDS))


def count_up(words: list[list[str]]) -> bool:
    counts = [count for count in (numeral(word) for found in words for word in found) if count is not None]
    return len(counts) > 1 and counts == list(range(counts[0], counts[0] + len(counts)))


def numeral(word: str) -> int | None:
    digits = re.search(r"\d+", word)
    if digits:
        return int(digits[0])
    values = [UNICODE_NUMERALS.get(character) for character in word]
    return next((value for value in values if value is not None), None)


UNICODE_NUMERALS = {chr(start + offset): offset + 1 for start, count in ((0x2160, 12), (0x2460, 20)) for offset in range(count)}


def document_title(blocks: list) -> str:
    return next((block.text for block in blocks if isinstance(block, (Title, Section))), "")


def running_kind(blocks: list) -> str:
    return next((block.text for block in blocks if isinstance(block, Kind)), "")


def running_title(blocks: list) -> str:
    return next((block.text for block in blocks if isinstance(block, Title)), "")


def is_letter(blocks: list) -> bool:
    return any(isinstance(block, (LetterheadBlock, SignatureBlock)) for block in blocks)
