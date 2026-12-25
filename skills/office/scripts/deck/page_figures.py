from __future__ import annotations

import html
import re
import unicodedata

from deck.chart_data import CURRENCY_SYMBOL, currency_prefix, unit_after
from deck.deck_claims import FIGURE_ATTRIBUTE, Node, has_own_text, parsed
from deck.deck_look import TEXT_STYLES
from deck.outline import OutlineFigure, OutlinePage


HEADING_TAGS = {"h1", "h2", "h3", "h4"}
CELL_TAGS = {"td", "th"}
LABELLED_TAGS = {"div", "li"}
SIGN_CATEGORIES = {"So", "Sm"}
SHARE_SIGNS = "%‰"
LEADING_STYLE, FOLLOWING_STYLE = "figure", "figure-medium"
FIGURE_NUMBER_PATTERN = re.compile(r"[1-9]\d*")
CLASS_OPENING_PATTERN = re.compile(r"(\sclass\s*=\s*[\"']?)", re.IGNORECASE)
TAG_NAME_PATTERN = re.compile(r"<[a-zA-Z][\w-]*")
FIGURE_BINDING_PATTERN = re.compile(rf"\s{FIGURE_ATTRIBUTE}\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE)


def bound_figures(section: str) -> list[Node]:
    return [node for node in parsed(section).elements() if FIGURE_ATTRIBUTE in node.attributes]


def named_figure(node: Node, entry: OutlinePage) -> OutlineFigure | None:
    return numbered_figure(node.attributes[FIGURE_ATTRIBUTE], entry)


def numbered_figure(written: str, entry: OutlinePage) -> OutlineFigure | None:
    number = written.strip()
    if not FIGURE_NUMBER_PATTERN.fullmatch(number) or int(number) > len(entry.figures):
        return None
    return entry.figures[int(number) - 1]


def with_figures(section: str, entry: OutlinePage) -> str:
    return with_values(with_labels(section, entry), entry)


def with_labels(section: str, entry: OutlinePage) -> str:
    for node in reversed(bound_figures(section)):
        figure, holder = named_figure(node, entry), node.parent
        if figure and holder and holder.tag in LABELLED_TAGS and section[holder.inner_start:holder.inner_end].strip() == section[node.start:node.end]:
            section = f'{section[:node.end]}<span class="label">{html.escape(figure.label, quote=False)}</span>{section[node.end:]}'
    return section


def with_values(section: str, entry: OutlinePage) -> str:
    styles = default_styles(section, entry)
    for node in reversed(bound_figures(section)):
        figure = named_figure(node, entry)
        if figure is not None:
            opening = with_style(section[node.start:node.inner_start], styles.get(node.start, ""))
            section = section[:node.start] + opening + bound_markup(section, node, figure) + section[node.inner_end:]
    return section


def default_styles(section: str, entry: OutlinePage) -> dict[int, str]:
    unstyled = [node for node in bound_figures(section) if not is_in_a_sentence(node) and not is_styled(node)]
    leading = [node for node in unstyled if named_figure(node, entry) is entry.lead is not None][:1]
    if any(LEADING_STYLE in node.classes for node in parsed(section).elements()):
        leading = []
    return {node.start: LEADING_STYLE if node in leading else FOLLOWING_STYLE for node in unstyled}


def is_in_a_sentence(node: Node) -> bool:
    return node.tag in CELL_TAGS or any(ancestor.tag in CELL_TAGS or has_own_text(ancestor) for ancestor in node.ancestors() if ancestor.tag != "section")


def is_styled(node: Node) -> bool:
    return any(element.tag in HEADING_TAGS or element.classes & set(TEXT_STYLES) for element in (node, *node.ancestors()))


def with_style(opening: str, style: str) -> str:
    if not style:
        return opening
    if CLASS_OPENING_PATTERN.search(opening):
        return CLASS_OPENING_PATTERN.sub(lambda match: f"{match.group(1)}{style} ", opening, count=1)
    return TAG_NAME_PATTERN.sub(lambda match: f'{match.group(0)} class="{style}"', opening, count=1)


def bound_markup(section: str, node: Node, figure: OutlineFigure) -> str:
    if not is_in_a_sentence(node):
        return standing_markup(figure)
    before, after = section[:node.start].rstrip(), section[node.end:].lstrip()
    qualifier = "" if ends_with_word(before, figure.qualifier) else figure.qualifier
    prefix, unit = currency_prefix(figure.unit or ""), unit_after(figure.unit or "")
    is_unit_written = bool(unit) and starts_with_word(after, unit.strip())
    amount = f"{'' if names_currency(before) else prefix}{figure.value}{'' if is_unit_written else unit}"
    return html.escape(" ".join(part for part in (qualifier, amount) if part), quote=False)


def joined_sign(unit: str) -> str:
    first = unit.strip().partition(" ")[0]
    return first if first and (first[0] in SHARE_SIGNS or unicodedata.category(first[0]) in SIGN_CATEGORIES) else ""


def names_currency(text: str) -> bool:
    return bool(text) and unicodedata.category(text[-1]) == CURRENCY_SYMBOL


def ends_with_word(text: str, word: str) -> bool:
    return bool(word) and re.search(rf"(?<!\w){re.escape(word)}$", text, re.IGNORECASE) is not None


def starts_with_word(text: str, word: str) -> bool:
    return re.match(rf"{re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


def standing_markup(figure: OutlineFigure) -> str:
    unit = figure.unit or ""
    sign = joined_sign(unit)
    number = html.escape(f"{currency_prefix(unit)}{figure.value}{sign}", quote=False)
    return f"{part('qualifier', f'{figure.qualifier} ' if figure.qualifier else '')}{number}{part('unit', unit_after(unit.strip().removeprefix(sign)))}"


def part(name: str, text: str) -> str:
    return f'<span class="{name}">{html.escape(text, quote=False)}</span>' if text else ""


def without_changed_bindings(section: str, entry: OutlinePage) -> str:
    for node in reversed(bound_figures(section)):
        figure = named_figure(node, entry)
        if figure is None or section[node.inner_start:node.inner_end] != bound_markup(section, node, figure):
            section = section[:node.start] + FIGURE_BINDING_PATTERN.sub("", section[node.start:node.inner_start]) + section[node.inner_start:]
    return section
