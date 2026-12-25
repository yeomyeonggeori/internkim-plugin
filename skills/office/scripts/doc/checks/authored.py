from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
import re

from core.office_result import Issue, OfficeFailure
from doc.blocks.composition import FieldStrip, FigureRow, Lead, Section, Title, field_pairs
from doc.blocks.markdown import ListItem, Paragraph, Table, strip_inline_markers
from doc.doc_definitions import FACT_REPEATED, FIGURES_BELOW_A_HEADING, OPENING_WITHOUT_LEAD, TABLE_COLUMN_EMPTY, VALUE_REPEATED
from doc.model.table_columns import columns_without_content, is_left_open


REPEATED_FACTS_MINIMUM = 2
SECTIONS_THAT_NEED_A_LEAD = 3
LABELED_COLUMNS = 2


@dataclass(frozen=True)
class Fact:
    label: str
    value: str
    is_figure: bool = False

    def says_what(self, other: Fact) -> bool:
        first, second = unspaced(self.value), unspaced(other.value)
        if is_left_open(first) or is_left_open(second):
            return False
        if plain(self.label) == plain(other.label):
            return first in second or second in first
        return self.is_figure != other.is_figure and first == second


def plain(text: str) -> str:
    return " ".join(strip_inline_markers(text).casefold().split())


def unspaced(text: str) -> str:
    return plain(text).replace(" ", "")


def require_sound(blocks: list) -> list[Issue]:
    refused = [*empty_column_issues(blocks), *misplaced_figure_issues(blocks), *repeated_fact_issues(blocks)]
    if refused:
        raise OfficeFailure(*refused)
    return [*opening_issues(blocks), *repeated_value_issues(blocks)]


def require_filled_columns(blocks: list) -> None:
    refused = empty_column_issues(blocks)
    if refused:
        raise OfficeFailure(*refused)


def empty_column_issues(blocks: list) -> list[Issue]:
    return [
        TABLE_COLUMN_EMPTY.issue(f"no row has anything under {table.rows[0][index] or f'column {index + 1}'!r} in the table {' | '.join(table.rows[0])}")
        for table in blocks if isinstance(table, Table) and table.rows
        for index in columns_without_content(table.rows) if index not in table.write_in_columns
    ]


def misplaced_figure_issues(blocks: list) -> list[Issue]:
    opening, sections = parted(blocks)
    return [FIGURES_BELOW_A_HEADING.issue(f"the figures {captions(block)} stand under the heading {heading.text!r}") for heading, body in sections for block in body if opening and isinstance(block, FigureRow)]


def captions(row: FigureRow) -> str:
    return ", ".join(figure.caption for figure in row.figures)


def repeated_fact_issues(blocks: list) -> list[Issue]:
    opening, sections = parted(blocks)
    stated = [fact for block in opening for fact in title_block_facts(block)]
    twice = [fact.label for index, fact in enumerate(stated) if any(fact.says_what(earlier) for earlier in stated[:index])]
    repeated = [(heading, [label for block in body for label in labels_repeated_in(block, stated, is_right_below=index == 0)]) for index, (heading, body) in enumerate(sections)]
    return [
        *([FACT_REPEATED.issue(f"the title block gives {', '.join(twice)} twice")] if twice else []),
        *figures_said_already(opening),
        *(FACT_REPEATED.issue(f"the section {heading.text!r} gives {', '.join(labels)} again, which the title block already gives") for heading, labels in repeated if len(labels) >= REPEATED_FACTS_MINIMUM),
    ]


def figures_said_already(opening: list) -> list[Issue]:
    lead = unspaced(" ".join(block.text for block in opening if isinstance(block, (Lead, Paragraph))))
    said = [figure for block in opening if isinstance(block, FigureRow) for figure in block.figures if is_number_said(figure.phrase.number, lead)]
    if len(said) < REPEATED_FACTS_MINIMUM:
        return []
    return [FACT_REPEATED.issue(f"the paragraph under the title already says {', '.join(figure.phrase.text for figure in said)}, which stand again as large figures below it", suggestion="keep the paragraph as it is and leave these figures out; with none left, the document needs no figures")]


def repeated_value_issues(blocks: list) -> list[Issue]:
    opening, sections = parted(blocks)
    stated = [fact for block in opening if isinstance(block, FieldStrip) for fact in title_block_facts(block)]
    repeated = [(heading, [fact for block in body for fact in labeled_facts(block) if any(unspaced(fact.value) == unspaced(given.value) for given in stated)]) for heading, body in sections]
    return [
        VALUE_REPEATED.issue(f"the section {heading.text!r} gives {', '.join(f'{fact.label}: {fact.value}' for fact in facts)}, which the title block already gives")
        for heading, facts in repeated if len({unspaced(fact.value) for fact in facts}) >= REPEATED_FACTS_MINIMUM
    ]


def is_number_said(number: str, unspaced_text: str) -> bool:
    return re.search(rf"(?<![\d.,]){re.escape(unspaced(number))}(?![\d]|[.,]\d)", unspaced_text) is not None


def labels_repeated_in(block, stated: list[Fact], is_right_below: bool) -> list[str]:
    comparable = [fact for fact in stated if is_right_below or not (fact.is_figure and isinstance(block, Table))]
    return [fact.label for fact in labeled_facts(block) if any(fact.says_what(given) for given in comparable)]


def title_block_facts(block) -> list[Fact]:
    if isinstance(block, FieldStrip):
        return [Fact(pair.label, pair.value) for pair in block.pairs]
    if isinstance(block, FigureRow):
        return [Fact(figure.caption, figure.phrase.text, is_figure=True) for figure in block.figures]
    return []


def labeled_facts(block) -> list[Fact]:
    if isinstance(block, Table) and block.rows and len(block.rows[0]) == LABELED_COLUMNS:
        return [Fact(*row) for row in block.rows[1:]]
    return [Fact(pair.label, pair.value) for pair in field_pairs(block.text)] if isinstance(block, (Paragraph, ListItem)) else []


def opening_issues(blocks: list) -> list[Issue]:
    opening, sections = parted(blocks)
    leading = [heading for heading, _ in sections if heading.level == 1]
    if not opening or len(leading) < SECTIONS_THAT_NEED_A_LEAD or any(isinstance(block, (Lead, Paragraph)) for block in opening):
        return []
    return [OPENING_WITHOUT_LEAD.issue(f"nothing stands between the title and {leading[0].text!r} that says what the document comes to")]


def parted(blocks: list) -> tuple[list, list[tuple[Section, list]]]:
    first = next((index for index, block in enumerate(blocks) if isinstance(block, Section)), len(blocks))
    opening = blocks[:first] if any(isinstance(block, Title) for block in blocks[:first]) else []
    sections: list[tuple[Section, list]] = []
    for is_heading, run in groupby(blocks[first:], key=lambda block: isinstance(block, Section)):
        members = list(run)
        sections = [*sections, *((heading, []) for heading in members)] if is_heading else [*sections[:-1], (sections[-1][0], members)]
    return opening, sections
