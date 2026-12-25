from __future__ import annotations

import re

from core.office_result import ERROR, Issue, IssueKind
from deck.deck_look import COLOR_STYLES, TEXT_STYLES
from deck.deck_source import Element, find_all
from look.variables import SLIDE_SPACES


SPACED_PROPERTIES = re.compile(r"(?:row-|column-)?gap|margin(?:-(?:top|right|bottom|left|inline|block)(?:-(?:start|end))?)?")
ARRANGING_PROPERTIES = re.compile(
    r"display|(?:row-|column-)?gap|flex(?:-[a-z]+)*|grid(?:-[a-z]+)*|order|(?:align|justify|place)-[a-z]+|(?:(?:min|max)-)?(?:width|height)|"
    r"margin(?:-[a-z]+)*|position|top|right|bottom|left|inset|z-index|overflow(?:-[xy])?|object-(?:fit|position)|aspect-ratio|"
    r"vertical-align|text-align|white-space|word-break|overflow-wrap|table-layout|box-sizing|list-style(?:-[a-z]+)?"
)
EDGE_ALIGNMENTS = {"left", "start", "right", "end"}
SPACE_VALUES = {"0", "auto", "inherit", *(f"var(--{name})" for name in SLIDE_SPACES), *(f"{pixels}px" for pixels in SLIDE_SPACES.values()), "0px"}
RULE_PATTERN = re.compile(r"([^{}]*)\{([^{}]*)\}")
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
INSTEAD = (
    (re.compile(r"padding.*"), "the page frame and the classes panel, tint, rule and rows hold their own padding; set parts apart with gap or margin"),
    (re.compile(r"font.*|line-height|letter-spacing|text-transform"), f"set the text with a class: {', '.join(TEXT_STYLES)}, or <strong>"),
    (re.compile(r"color|-webkit-text-fill-color|opacity"), f"color text with a class: {', '.join(COLOR_STYLES)}"),
    (re.compile(r"background.*|box-shadow|border-radius|filter"), "give a part a ground with a class: panel, tint, inverse, fill or tag"),
    (re.compile(r"border.*|outline.*"), "draw a line with a class: rule (2px over a part), hair (1px over a part) or rows (between the items of a list)"),
)
STYLE_NOT_ARRANGEMENT = IssueKind("STYLE_NOT_ARRANGEMENT", ERROR, "the page's own CSS sets something other than where parts stand; text, color, lines and grounds come from the look's classes", "delete the declaration and put the class the message names on the element; a gap or margin is var(--s1) to var(--s6), 0 or auto")


def arrangement_issues(section: Element, location: str) -> list[Issue]:
    problems = [problem for selector, body in style_rules(section) for problem in declaration_problems(selector, body)]
    return [STYLE_NOT_ARRANGEMENT.issue(f"{location}: {'; '.join(dict.fromkeys(problems))}", location)] if problems else []


def style_rules(section: Element) -> list[tuple[str, str]]:
    sheets = [COMMENT_PATTERN.sub("", "".join(child for child in style.children if isinstance(child, str))) for style in find_all(section, "style")]
    own = [(f"<{element.tag} style>", element.attributes["style"]) for element in (section, *section.descendants()) if "style" in element.attributes and not is_shape(element)]
    return [(selector.strip(), body) for sheet in sheets for selector, body in RULE_PATTERN.findall(sheet)] + own


def is_shape(element: Element) -> bool:
    return element.tag in ("path", "g", "circle", "rect", "line", "polyline", "polygon", "text", "tspan")


def declaration_problems(selector: str, body: str) -> list[str]:
    declarations = [(name.strip().casefold(), value.strip()) for name, separator, value in (part.partition(":") for part in body.split(";")) if separator]
    return [f"{selector} {{ {name}: {value} }}: {problem}" for name, value in declarations if (problem := declaration_problem(name, value))]


def declaration_problem(name: str, value: str) -> str:
    if not ARRANGING_PROPERTIES.fullmatch(name):
        return next((instead for pattern, instead in INSTEAD if pattern.fullmatch(name)), "a page's CSS only arranges its parts")
    if name == "text-align" and value.split()[0] not in EDGE_ALIGNMENTS:
        return "everything on a page starts on one left edge; leave text where its column starts"
    if not SPACED_PROPERTIES.fullmatch(name):
        return ""
    outside = [word for word in value.replace("!important", "").split() if word not in SPACE_VALUES]
    return f"{' '.join(outside)} is not a space of the look; use var(--s1) to var(--s6) ({', '.join(str(pixels) for pixels in SLIDE_SPACES.values())}px)" if outside else ""
