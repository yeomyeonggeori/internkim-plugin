from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields, is_dataclass, replace
import re

from deck.compose.forms import Chart, Drawing, Figure, Item, Layer, Outline, Page, Position, Series, Table
from deck.compose.number_writing import grouped_value, in_one_writing, tidied
from schemas.claims import sentences


AROUND_A_WORD = re.compile(r"^[^\w£$€₩−-]+|[^\w%]+$")
LONGEST_ENDING = 3
HEADS_THAT_MAY_GO = ("points", "asks")
AS_GIVEN = (Chart, Series, Position)
NAMED_BY_OTHERS = {Table: ("columns", "mark", "choice"), Page: ("photo", "form"), Layer: ("size",), Drawing: ("cut",)}


def rewritten_in(value: object, rewritten: Callable[[str], str]) -> object:
    if isinstance(value, str):
        return rewritten(value)
    if isinstance(value, tuple):
        return tuple(rewritten_in(entry, rewritten) for entry in value)
    if isinstance(value, Chart):
        return replace(value, reading=rewritten(value.reading))
    if is_dataclass(value) and not isinstance(value, AS_GIVEN):
        kept = NAMED_BY_OTHERS.get(type(value), ())
        return replace(value, **{field.name: rewritten_in(getattr(value, field.name), rewritten) for field in fields(value) if field.name not in kept})
    return value


def texts_in(value: object) -> list[str]:
    seen: list[str] = []
    rewritten_in(value, lambda text: seen.append(text) or text)
    return seen


def with_grouped_values(page: Page) -> Page:
    if page.form != "figures":
        return page
    figures: tuple[Figure, ...] = page.body
    return replace(page, body=tuple(replace(figure, value=grouped_value(figure.value)) for figure in figures))


def with_numbers_written_once(outline: Outline) -> Outline:
    tidy = rewritten_in(replace(outline, pages=tuple(map(with_grouped_values, outline.pages))), tidied)
    return rewritten_in(tidy, in_one_writing(texts_in(tidy)))


def words_of(text: str) -> list[str]:
    return [word for part in text.casefold().split() if (word := AROUND_A_WORD.sub("", part))]


def is_said_again(word: str, said: list[str]) -> bool:
    return any(word == known or len(known) > 1 and word.startswith(known) and len(word) - len(known) <= LONGEST_ENDING for known in said)


def adds_a_word(text: str, *said: str) -> bool:
    known = words_of(" ".join(said))
    return any(not is_said_again(word, known) for word in words_of(text))


def beyond(text: str, *said: str) -> str:
    kept = [sentence for sentence in sentences(text) if adds_a_word(sentence, *said)]
    return text if len(kept) == len(sentences(text)) else " ".join(kept)


def without_text_that_adds_no_word(entry: object) -> object:
    if isinstance(entry, Item):
        return replace(entry, text=beyond(entry.text, entry.head, entry.when))
    if isinstance(entry, Figure):
        return replace(entry, text=beyond(entry.text, entry.label, entry.value))
    return entry


def body_said_once(body: object) -> object:
    if isinstance(body, Drawing):
        return replace(body, layers=body_said_once(body.layers))
    return tuple(map(without_text_that_adds_no_word, body)) if isinstance(body, tuple) else body


def without_heads_of_the_title(page: Page) -> Page:
    if page.form not in HEADS_THAT_MAY_GO:
        return page
    items: tuple[Item, ...] = page.body
    kept = tuple(item for item in items if item.text or adds_a_word(item.head, page.title))
    if len(items) == 1 and items[0].text and not adds_a_word(items[0].head, page.title):
        return replace(page, form="", body=None, lead=" ".join(filter(None, (page.lead, items[0].text))))
    return replace(page, body=kept or items)


def page_said_once(page: Page) -> Page:
    return without_heads_of_the_title(replace(page, lead=beyond(page.lead, page.title), body=body_said_once(page.body)))


def with_each_thing_said_once(outline: Outline) -> Outline:
    return replace(outline, pages=tuple(map(page_said_once, outline.pages)))
