from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import re

from deck.value_units import with_unit
from deck.compose.forms import named_forms, outline_of, written
from deck.compose.measure import deck_language
from deck.compose.written import texts_in
from schemas.claims import PLACE_SEPARATOR, described_table, sentences


PLACE_NAMES = {
    "ko": {"slide": "슬라이드", "title": "제목", "lead": "부제", "meta": "표지 정보", "caveat": "단서", "points": "항목", "steps": "단계", "asks": "요청", "figures": "수치", "table": "표", "chart": "차트", "drawing": "그림"},
    "en": {"slide": "slide", "title": "title", "lead": "lead", "meta": "cover line", "caveat": "caveat", "points": "point", "steps": "step", "asks": "ask", "figures": "figure", "table": "table", "chart": "chart", "drawing": "drawing"},
}
PAGE_TEXTS = ("title", "lead", "meta", "caveat")


@dataclass(frozen=True)
class Said:
    path: str
    text: str
    kind: str
    names: tuple[str, ...] = ()
    is_whole: bool = False
    is_heading: bool = False


def joined(*parts: str) -> str:
    return " ".join(part for part in parts if part)


def item_texts(path: str, form: str, items: list[dict]) -> Iterator[Said]:
    for place, item in enumerate(items):
        head = written(item.get("head"))
        yield Said(f"{path}[{place}].when", written(item.get("when")), form, (head,), is_whole=True)
        yield Said(f"{path}[{place}].head", head, form, is_heading=True)
        yield Said(f"{path}[{place}].text", written(item.get("text")), form, (head,))


def figure_texts(path: str, form: str, figures: list[dict]) -> Iterator[Said]:
    for place, figure in enumerate(figures):
        label = written(figure.get("label"))
        yield Said(f"{path}[{place}].value", written(figure.get("value")), form, (label,), is_whole=True)
        yield Said(f"{path}[{place}].text", written(figure.get("text")), form, (label,))


def table_texts(path: str, form: str, table: dict) -> Iterator[Said]:
    columns = [written(column) for column in table["columns"]]
    rows = [(f"rows[{place}]", row) for place, row in enumerate(table["rows"])]
    for name, row in rows + ([("total", table["total"])] if table.get("total") else []):
        first = written(row[0]) if row else ""
        for place, cell in enumerate(row):
            names = (first, columns[place]) if place and place < len(columns) else ()
            yield Said(f"{path}.{name}[{place}]", written(cell), form, names, is_whole=True)
    yield Said(f"{path}.reading", written(table.get("reading")), form)


def chart_texts(path: str, form: str, chart: dict) -> Iterator[Said]:
    unit = written(chart.get("unit"))
    for place, series in enumerate(chart["series"]):
        for at, (label, value) in enumerate(zip(chart["labels"], series["values"])):
            shown = with_unit(written(value), unit) if value is not None else ""
            yield Said(f"{path}.series[{place}].values[{at}]", shown, form, (written(label), written(series.get("name"))), is_whole=True)
    yield Said(f"{path}.reading", written(chart.get("reading")), form)


def drawing_texts(path: str, form: str, drawing: dict) -> Iterator[Said]:
    for place, link in enumerate(drawing.get("links") or ()):
        yield Said(f"{path}.links[{place}]", " → ".join(map(written, link)), form)
    for place, position in enumerate(drawing.get("positions") or ()):
        yield Said(f"{path}.positions[{place}].at", with_unit(written(position.get("at")), written(drawing.get("unit"))), form, (written(position.get("label")),), is_whole=True)
    yield from item_texts(f"{path}.layers", form, drawing.get("layers") or ())
    for place, layer in enumerate(drawing.get("layers") or ()):
        yield Said(f"{path}.layers[{place}].size", with_unit(written(layer.get("size")), written(drawing.get("unit"))) if written(layer.get("size")) else "", form, (written(layer.get("head")),), is_whole=True)
    yield Said(f"{path}.reading", written(drawing.get("reading")), form)


BODY_TEXTS = {"points": item_texts, "steps": item_texts, "asks": item_texts, "figures": figure_texts, "table": table_texts, "chart": chart_texts, "drawing": drawing_texts}


def page_texts(page: dict, number: int) -> Iterator[Said]:
    path = f"pages[{number}]"
    for name in PAGE_TEXTS:
        yield Said(f"{path}.{name}", written(page.get(name)), name, is_heading=name == "title")
    for form in named_forms(page):
        yield from BODY_TEXTS[form](f"{path}.{form}", form, page[form])


def said_on_page(page: dict, number: int) -> list[Said]:
    return [said for said in page_texts(page, number) if said.text]


def place_names(document: dict) -> dict[str, str]:
    return PLACE_NAMES[deck_language(texts_in(outline_of(document)))]


def outline_claims(document: dict) -> list[dict]:
    names = place_names(document)
    claims = []
    for number, page in enumerate(document["pages"]):
        for said in said_on_page(page, number):
            place = PLACE_SEPARATOR.join((f"{names['slide']} {number + 1} {names[said.kind]}", *filter(None, said.names)))
            if said.is_whole or said.is_heading:
                claims.append({"path": said.path, "at": place, "text": said.text})
                continue
            claims += [{"path": f"{said.path}#{index}", "at": place, "text": sentence} for index, sentence in enumerate(sentences(said.text))]
    return claims


def outline_tables(document: dict) -> list[dict]:
    return [described_table(f"pages[{number}].table", written(page.get("title")), page["table"]["columns"], page["table"]["rows"]) for number, page in enumerate(document["pages"]) if page.get("table")]
