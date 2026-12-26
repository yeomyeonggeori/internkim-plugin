from __future__ import annotations

from dataclasses import replace
import re

from deck.compose.forms import Chart, Outline, Page, Table
from look.charts import SERIES_TONES


BESIDE_A_WORD = re.compile(r"(?<!\d)[\W_]+|[\W_]+(?!\d)")


def same_name_key(name: str) -> str:
    return BESIDE_A_WORD.sub("", name).casefold()


def names_on(page: Page) -> tuple[str, ...]:
    if isinstance(page.body, Chart) and len(page.body.series) > 1:
        return tuple(series.name for series in page.body.series)
    return ()


def heads_on(page: Page) -> tuple[str, ...]:
    return page.body.columns[1:] if isinstance(page.body, Table) else ()


def with_one_name_each(outline: Outline) -> Outline:
    first_writings: dict[str, str] = {}
    for page in outline.pages:
        for name in (*names_on(page), *heads_on(page)):
            first_writings.setdefault(same_name_key(name), name)

    def renamed(name: str) -> str:
        return first_writings.get(same_name_key(name), name)

    return replace(outline, pages=tuple(replace(page, body=renamed_body(page.body, renamed)) for page in outline.pages))


def renamed_body(body, renamed):
    if isinstance(body, Chart):
        return replace(body, series=tuple(replace(series, name=renamed(series.name)) for series in body.series))
    if isinstance(body, Table):
        return replace(body, columns=(body.columns[0], *map(renamed, body.columns[1:])), choice=renamed(body.choice) if body.choice else "")
    return body


def tone_places(outline: Outline) -> dict[int, tuple[int, ...]]:
    charted = {number: names_on(page) for number, page in enumerate(outline.pages) if names_on(page)}
    every_name = [name for names in charted.values() for name in names]
    recurring = [name for name in dict.fromkeys(every_name) if every_name.count(name) > 1]
    own = {name: place for place, name in enumerate(recurring[: len(SERIES_TONES)])}
    return {number: placed(names, own) for number, names in charted.items()}


def placed(names: tuple[str, ...], own: dict[str, int]) -> tuple[int, ...]:
    open_places = [place for place in range(len(SERIES_TONES)) if place not in own.values()]
    free = iter([*open_places, *(place for place in own.values() if place not in {own.get(name) for name in names})])
    return tuple(own[name] if name in own else next(free) for name in names)


def recurring_tones(outline: Outline) -> dict[str, int]:
    tones = tone_places(outline)
    return {name: place for number, places in tones.items() for name, place in zip(names_on(outline.pages[number]), places)}
