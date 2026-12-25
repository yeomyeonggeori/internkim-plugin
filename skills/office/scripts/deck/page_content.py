from __future__ import annotations

from collections import Counter
import functools
import re
import unicodedata

from core.office_result import ERROR, Issue, IssueKind
from deck.deck_claims import FIGURE_ATTRIBUTE
from deck.deck_source import Element, visible_text
from deck.drawings import DRAWING_ATTRIBUTE, drawing_issues, drawings, drawn_outline
from deck.outline import ASKS_ATTRIBUTE, OutlineFigure, OutlinePage
from deck.page_checks import Page
from deck.page_figures import numbered_figure
from deck.wording import said_share


BOUND_ATTRIBUTES = {"data-title", FIGURE_ATTRIBUTE, "data-chart", DRAWING_ATTRIBUTE, ASKS_ATTRIBUTE, "data-logo"}
CONTENT_TAGS = {"img", "br", "wbr", "col", "colgroup", "td", "th"}
GROUND_CLASSES = {"panel", "tint", "inverse", "fill"}
GROUPED_BY = {"steps", "sides", "rows"}
GROUPING_TAGS = {"table", "ul", "ol", "figure"}
LARGEST_CLASS = "figure"
FIGURE_CLASSES = {LARGEST_CLASS, "figure-medium"}
WRITTEN_CHART_ATTRIBUTES = ("data-center", "data-center-label")
PIECE_PATTERN = re.compile(r"[.,;:!?·…—–()\[\]/|\n\"“”‘’]+")
BLANK_CELLS = {"-", "–", "—"}
PICTURED = "So"
SIDES_CLASS = "sides"
SIDE_PICTURES = {"img", "table", "svg"}
HEADING_TAGS = {"h2", "h3", "h4", "strong", "b"}
HEADING_CLASSES = {"label", "heading"}
PARTS_UNDER_ASKS_MAXIMUM = 2
TITLE_REPEATED_SHARE = 1.5
LABEL_REPEATED_SHARE = 2
RESTATED_SHARE = 0.6
SHOWN_PIECES_MAXIMUM = 6
SHOWN_SOURCE_LENGTH = 60

TEXT_NOT_IN_OUTLINE = IssueKind("TEXT_NOT_IN_OUTLINE", ERROR, "the page shows words its outline entry does not hold", "set the entry's own words, whole or cut; a line the page needs goes into the entry's brief first, and the outline is checked again")
PART_WITHOUT_CONTENT = IssueKind("PART_WITHOUT_CONTENT", ERROR, "a part of the page holds no text, figure, chart, table, photo or drawing of the outline", "delete it; space comes from gap and margin, a line or a ground from a class on a part that holds something")
GROUND_AROUND_A_LABEL = IssueKind("GROUND_AROUND_A_LABEL", ERROR, "a ground stands behind a single word or line, which makes a badge of it", "take the class off, or set the ground behind the whole group the line belongs to")
FIGURE_NOT_LEAD = IssueKind("FIGURE_NOT_LEAD", ERROR, "the number set largest is not the one the page's title is about", 'bind class="figure" to the figure the title states, or mark that figure "lead": true in the outline; every other number is figure-medium')
FIGURE_STATED_TWICE = IssueKind("FIGURE_STATED_TWICE", ERROR, "a number is said twice where it stands: typed beside its bound figure, again in the line that only names it, in a line that only lists the figures of the page, or again under the ask that states it", "keep the <span data-figure> and cut the line to the words that name it, or delete the line or the figure")
ASKS_NOT_PLACED = IssueKind("ASKS_NOT_PLACED", ERROR, "what the entry asks for does not lead its page", "place one empty <ol data-asks></ol> right after the title of the page whose entry has asks, with a line or a row of figures under it; what else the page held goes to the notes or an earlier page. No other page has one")
SIDES_UNEVEN = IssueKind("SIDES_UNEVEN", ERROR, "the sides of a comparison do not answer the same points, so there is nothing to compare", 'give both sides the same parts in the same number: a heading and as many lines, each line the counterpart of the one across; what has no counterpart stands under the sides or in the notes, and a text beside a chart is a row of your own, not class="sides"')
REPEATED_ACROSS_PAGES = IssueKind("REPEATED_ACROSS_PAGES", ERROR, "the same line or drawing stands on more than one page, so it says nothing about either", "delete it; the build writes the deck's title and the page number at the foot of every page")
PHOTO_NOT_PLANNED = IssueKind("PHOTO_NOT_PLANNED", ERROR, "the page shows a picture its outline entry does not plan", "take it out, or list the photo in the entry's photos")
CONTENT_ISSUE_KINDS = (TEXT_NOT_IN_OUTLINE, PHOTO_NOT_PLANNED, PART_WITHOUT_CONTENT, GROUND_AROUND_A_LABEL, FIGURE_NOT_LEAD, FIGURE_STATED_TWICE, ASKS_NOT_PLACED, SIDES_UNEVEN, REPEATED_ACROSS_PAGES)


def content_issues(page: Page) -> list[Issue]:
    drawn = drawing_issues(page.element, page.entry.drawing, page.location)
    return text_issues(page) + ask_issues(page) + drawn + photo_issues(page) + empty_part_issues(page) + ground_issues(page) + lead_figure_issues(page) + doubled_figure_issues(page) + side_issues(page)


def ask_issues(page: Page) -> list[Issue]:
    asks = page.entry.asks or ()
    placed = [part for part in shown_parts(page.element) if ASKS_ATTRIBUTE in part.attributes]
    if not asks and not placed:
        return []
    after_title = parts_after_title(page.element)
    problems = {
        f"holds {len(placed)} <ol {ASKS_ATTRIBUTE}>, and its entry asks for {len(asks)} things": len(placed) != int(bool(asks)),
        "writes into the asks, which the build fills": any(visible_text(part).strip() or part.tag != "ol" for part in placed),
        "sets something between its title and what it asks for": bool(placed) and after_title[:1] != placed[:1],
        f"holds {len(after_title) - 1} parts under what it asks for; at most {PARTS_UNDER_ASKS_MAXIMUM} leave it the largest": len(after_title) - 1 > PARTS_UNDER_ASKS_MAXIMUM,
    }
    return [ASKS_NOT_PLACED.issue(f"{page.location} {problem}", page.location) for problem, is_found in problems.items() if is_found][:1]


def spoken(element: Element, entry: OutlinePage) -> str:
    figure = figure_of(element, entry)
    if figure:
        return figure.value
    return "".join(child if isinstance(child, str) else spoken(child, entry) for child in element.children)


def lines_said_by_the_asks(page: Page) -> list[str]:
    asks = list(page.entry.asks or ())
    lines = [" ".join(spoken(holder, page.entry).split()) for holder in text_holders(page.element)] if asks else []
    return [line for line in lines if said_share(line, asks) >= RESTATED_SHARE]


def parts_after_title(section: Element) -> list[Element]:
    children = section.child_elements()
    title = next((index for index, child in enumerate(children) if "data-title" in child.attributes), -1)
    return [child for child in children[title + 1:] if not child.is_notes() and child.tag != "style"]


def doubled_figure_issues(page: Page) -> list[Issue]:
    held = [plain(text) for text in page.entry.texts()]
    doubled = [visible_text(holder).strip() for holder in text_holders(page.element) if states_a_figure_twice(holder, page.entry) and not any(plain(visible_text(holder)) in whole for whole in held)]
    standing = standing_figures(page)
    shown = list(dict.fromkeys(figure for _, _, figure in standing))
    doubled += lines_said_by_the_asks(page)
    doubled += [line for holder in text_holders(page.element) if only_restates(line := visible_text(holder).strip(), shown)]
    for group, part, figure in standing:
        beside = [visible_text(line).strip() for line in text_holders(group) if line is not part and names_figure_again(visible_text(line), figure)]
        doubled += [f"{figure.amount} / {line}" for line in beside + [ask for ask in page.entry.asks or () if figure.value in ask]]
    return [FIGURE_STATED_TWICE.issue(f"{page.location}: {'; '.join(doubled)}", page.location)] if doubled else []


def states_a_figure_twice(holder: Element, entry: OutlinePage) -> bool:
    typed = " ".join(runs(holder))
    bound = [figure for part in holder.descendants() if (figure := figure_of(part, entry))]
    return any(re.search(rf"(?<![\d.,]){re.escape(figure.value)}(?!\d|[.,]\d)", typed) for figure in bound)


def figure_of(part: Element, entry: OutlinePage) -> OutlineFigure | None:
    return numbered_figure(part.attributes[FIGURE_ATTRIBUTE], entry) if FIGURE_ATTRIBUTE in part.attributes else None


def standing_figures(page: Page) -> list[tuple[Element, Element, OutlineFigure]]:
    groups = (page.element, *shown_parts(page.element))
    return [(group, part, figure) for group in groups for part in shown_children(group) if part.classes & FIGURE_CLASSES and (figure := figure_of(part, page.entry))]


def only_restates(line: str, figures: list[OutlineFigure]) -> bool:
    stated = [figure for figure in figures if figure.value in line]
    rest = functools.reduce(lambda text, figure: text.replace(figure.amount, " ").replace(figure.value, " "), stated, line)
    return len(stated) > 1 and said_share(rest, [figure.label for figure in stated]) >= RESTATED_SHARE


def names_figure_again(line: str, figure: OutlineFigure) -> bool:
    if figure.value not in line:
        return False
    rest, label = plain(line.replace(figure.amount, "").replace(figure.value, "")), plain(figure.label)
    return rest in label or label in rest and len(rest) <= LABEL_REPEATED_SHARE * len(label)


def side_point(part: Element) -> str:
    if FIGURE_ATTRIBUTE in part.attributes:
        return "figure"
    if part.tag in SIDE_PICTURES or BOUND_ATTRIBUTES & set(part.attributes):
        return "picture"
    if not writes(part):
        return ""
    return "heading" if part.tag in HEADING_TAGS or part.classes & HEADING_CLASSES else "line"


def side_points(side: Element) -> Counter:
    points = Counter()
    for part in shown_children(side):
        kind = side_point(part)
        points += Counter([kind]) if kind else side_points(part)
    return points


def described_points(points: Counter) -> str:
    return " and ".join(f"{count} {kind}{'s' if count > 1 else ''}" for kind, count in points.items()) or "nothing"


def side_issues(page: Page) -> list[Issue]:
    pairs = [[side_points(side) for side in shown_children(part)] for part in shown_parts(page.element) if SIDES_CLASS in part.classes]
    uneven = [", ".join(map(described_points, sides)) for sides in pairs if any(side != sides[0] for side in sides[1:])]
    return [SIDES_UNEVEN.issue(f"{page.location}: the sides hold {'; '.join(uneven)}", page.location)] if uneven else []


def photo_issues(page: Page) -> list[Issue]:
    unplanned = [source for image in page.images() if (source := image.attributes.get("src", "").strip()) not in page.entry.photos]
    return [PHOTO_NOT_PLANNED.issue(f"{page.location} shows {', '.join(source[:SHOWN_SOURCE_LENGTH] for source in unplanned)}, which its outline entry does not plan", page.location)] if unplanned else []


def shown_children(element: Element) -> list[Element]:
    return [child for child in element.child_elements() if not child.is_notes() and child.tag != "style" and "data-title" not in child.attributes]


def shown_parts(element: Element) -> list[Element]:
    return [part for child in shown_children(element) for part in (child, *(() if child.tag == "svg" else shown_parts(child)))]


def writes(element: Element) -> bool:
    return any(isinstance(child, str) and child.strip() for child in element.children)


def text_holders(element: Element) -> list[Element]:
    return [holder for child in shown_children(element) if child.tag != "svg" for holder in ([child] if writes(child) else text_holders(child))]


def plain(text: str) -> str:
    return "".join(character for character in unicodedata.normalize("NFKC", text).casefold() if character.isalnum())


def runs(element: Element) -> list[str]:
    if FIGURE_ATTRIBUTE in element.attributes:
        return []
    pieces: list[str] = []
    for child in element.children:
        pieces += [child] if isinstance(child, str) else runs(child)
    return pieces


def unheld_pieces(text: str, runs_of_text: list[str], held: list[str]) -> list[str]:
    def is_held(piece: str) -> bool:
        return any(plain(piece) in whole for whole in held)

    if is_held(text):
        return []
    return [piece.strip() for run in runs_of_text if not is_held(run) for piece in PIECE_PATTERN.split(run) if not is_held(piece)]


def unheld_signs(text: str, entry: OutlinePage) -> list[str]:
    written = "".join(entry.texts())
    if text.strip() in BLANK_CELLS or text.strip() in written:
        return []
    signs = [character for character in text if unicodedata.category(character) == PICTURED and character not in written]
    return signs or ([] if plain(text) else [text.strip()])


def text_issues(page: Page) -> list[Issue]:
    held = [plain(text) for text in page.entry.texts()]
    written = [(visible_text(holder), runs(holder)) for holder in text_holders(page.element)]
    written += [(figure.attributes[name], [figure.attributes[name]]) for figure in page.charts() for name in WRITTEN_CHART_ATTRIBUTES if figure.attributes.get(name)]
    found = [piece for text, pieces in written for piece in (*unheld_pieces(text, pieces, held), *(unheld_signs(text, page.entry) if text.strip() else ()))]
    shown = ", ".join(f'"{piece}"' for piece in dict.fromkeys(found[:SHOWN_PIECES_MAXIMUM]))
    return [TEXT_NOT_IN_OUTLINE.issue(f"{page.location} shows {shown}, which outline entry {page.number} does not hold", page.location)] if found else []


def holds_content(element: Element) -> bool:
    return bool(visible_text(element).strip()) or any(part.tag in CONTENT_TAGS or BOUND_ATTRIBUTES & set(part.attributes) for part in (element, *element.descendants()))


def described(element: Element) -> str:
    return f"<{element.tag}{''.join(f' {name}="{value}"' for name, value in element.attributes.items() if name != 'style')}>"


def empty_part_issues(page: Page) -> list[Issue]:
    empty = [part for part in shown_parts(page.element) if part.tag != "svg" and not holds_content(part)]
    return [PART_WITHOUT_CONTENT.issue(f"{page.location}: {', '.join(dict.fromkeys(map(described, empty)))} holds nothing", page.location)] if empty else []


def content_count(element: Element) -> int:
    held = [part for part in (element, *element.descendants()) if part.tag in ("img", "table") or BOUND_ATTRIBUTES & set(part.attributes)]
    return len(text_holders(element)) + (2 if held else 0) if not writes(element) else 1 + (1 if held else 0)


def ground_issues(page: Page) -> list[Issue]:
    grounds = [part for parent in (page.element, *shown_parts(page.element)) if not parent.classes & GROUPED_BY and parent.tag not in ("tr", "table", "tbody") for part in shown_children(parent) if part.classes & GROUND_CLASSES and content_count(part) < 2]
    return [GROUND_AROUND_A_LABEL.issue(f"{page.location}: {', '.join(map(described, grounds))} holds one line", page.location)] if grounds else []


def lead_figure_issues(page: Page) -> list[Issue]:
    lead = page.entry.lead
    largest = [part for part in shown_parts(page.element) if LARGEST_CLASS in part.classes]
    bound = [next((inner.attributes[FIGURE_ATTRIBUTE] for inner in (part, *part.descendants()) if FIGURE_ATTRIBUTE in inner.attributes), "") for part in largest]
    place = str(page.entry.figures.index(lead) + 1) if lead else ""
    wrong = [number for number in bound if number.strip() != place or not place]
    if not wrong:
        return []
    stated = f'its lead is data-figure="{place}", {lead.shown()}' if lead else "what it asks for is its largest text" if page.entry.asks else "its entry marks no figure as the lead"
    return [FIGURE_NOT_LEAD.issue(f"{page.location} sets {'data-figure ' + wrong[0] if wrong[0] else 'typed text'} as its largest number, but {stated}", page.location)]


def free_lines(element: Element) -> list[str]:
    free = [child for child in shown_children(element) if child.tag not in GROUPING_TAGS and child.tag != "svg" and not child.classes & GROUPED_BY]
    return [line for child in free for line in ([plain(visible_text(child))] if writes(child) else free_lines(child)) if line]


def standing_content(page: Page) -> dict[str, str]:
    lines = {line: "a line" for line in free_lines(page.element)}
    drawn = {f"{drawn_outline(drawing)}": "the drawing" for drawing in drawings(page.element)}
    return lines | drawn | {image.attributes.get("src", ""): "the photo" for image in page.images()}


def repeated_content_issues(pages: list[Page]) -> list[Issue]:
    issues = []
    for page in pages:
        others = {content: other.number for other in pages if other.number < page.number for content in (plain(other.entry.title), *standing_content(other))}
        repeated = [f"{kind} of page {others[content]}" for content, kind in standing_content(page).items() if content in others]
        title = plain(page.entry.title)
        repeated += ["its own title" for line in free_lines(page.element) if title in line and len(line) <= TITLE_REPEATED_SHARE * len(title)]
        issues += [REPEATED_ACROSS_PAGES.issue(f"{page.location} repeats {', '.join(repeated)}", page.location)] if repeated else []
    return issues
