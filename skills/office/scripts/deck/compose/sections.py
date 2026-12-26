from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
import html
import json
import re

from charts.numbers import chart_number
from core.figure_phrase import DIGITS, NUMBER, FigurePhrase, figure_phrase, written_value
from deck.company_template.template import COVER, Template, TemplatePage, TextPlace
from deck.compose.forms import CUTS, Chart, Drawing, Figure, Item, Layer, Page, Table
from deck.value_units import with_unit
from deck.compose.number_writing import NumericColumn, grouped_size, numeric_column


CLOSE_UNITS = ("%", "°")
AS_TABLE = "table"
WORDY = ("cover", "statement")
PLAIN_CHART = "--series-1: var(--ink); --rest: var(--faint);"


@dataclass(frozen=True)
class DeckFrame:
    title: str
    grouping: str
    tones: dict[int, tuple[int, ...]] = field(default_factory=dict)
    recurring: dict[str, int] = field(default_factory=dict)
    can_stand_on_the_accent: bool = True
    template: Template | None = None
    has_foot: bool = True

    @property
    def accent_belongs_to_a_name(self) -> bool:
        return bool(self.tones)


@dataclass(frozen=True)
class Setting:
    arrangement: str
    size: str = "regular"
    chart_kind: str = ""
    labels_carry_unit: bool = True
    room: int = 0
    is_measured: bool = False


def escaped(text: str) -> str:
    return html.escape(text, quote=True)


def paragraph(name: str, text: str) -> str:
    return f'<p class="{name}">{escaped(text)}</p>' if text else ""


def value_markup(value: str, style: str) -> str:
    phrase = figure_phrase(value)
    qualifier = f'<span class="qualifier">{escaped(phrase.qualifier)} </span>' if phrase.qualifier else ""
    unit = f'<span class="unit{" close" if phrase.unit.startswith(CLOSE_UNITS) else ""}">{escaped(phrase.unit)}</span>' if phrase.unit else ""
    return f'<p class="value {style}">{qualifier}{escaped(phrase.number)}{unit}</p>'


def item_markup(item: Item, head: str = "item-head") -> str:
    return f'<div class="head"><h3 class="{head}">{escaped(item.head)}</h3></div>{paragraph("item-text", item.text)}'


def points_markup(points: tuple[Item, ...], arrangement: str) -> str:
    return grouped(arrangement, [f'<div class="item">{item_markup(point)}</div>' for point in points])


def grouped(arrangement: str, parts: list[str], tag: str = "div") -> str:
    return f'<{tag} class="{arrangement} of-{len(parts)}">{"".join(parts)}</{tag}>'


def figure_item(figure: Figure, style: str) -> str:
    return f'<div class="item">{paragraph("label", figure.label)}{value_markup(figure.value, style)}{paragraph("item-text", figure.text)}</div>'


def figure_row(figure: Figure, style: str) -> str:
    return f'<div class="item"><div class="amount">{value_markup(figure.value, style)}</div><div class="told">{paragraph("figure-name", figure.label)}{paragraph("item-text", figure.text)}</div></div>'


def same_number(number: str) -> str:
    return re.sub(DIGITS, lambda digits: written_value(digits[0]), without_spaces(number))


def without_spaces(text: str) -> str:
    return "".join(text.split())


def place_in_title(phrase: FigurePhrase, title: str) -> tuple[bool, int] | None:
    named = [number for number in NUMBER.finditer(title) if same_number(number[0]) == same_number(phrase.number)]
    with_unit = next((number.start() for number in named if without_spaces(title[number.end():]).startswith(without_spaces(phrase.unit))), None)
    if with_unit is not None:
        return False, with_unit
    return (True, named[0].start()) if named and sum(map(str.isdigit, phrase.number)) > 1 else None


def leading_place(figures: tuple[Figure, ...], title: str) -> int:
    places = [(place_in_title(figure_phrase(figure.value), title), place) for place, figure in enumerate(figures)]
    return min(((found, place) for found, place in places if found is not None), default=(None, 0))[1]


def figures_markup(figures: tuple[Figure, ...], arrangement: str, title: str) -> str:
    leading = leading_place(figures, title)
    first = figures[leading]
    if arrangement == "one-figure":
        meaning = f'<div class="figure-meaning">{paragraph("item-text", first.text)}</div>' if first.text else ""
        return f'<div class="one-figure"><div class="figure-itself">{value_markup(first.value, "figure accent")}{paragraph("figure-name", first.label)}</div>{meaning}</div>'
    if arrangement == "lead-figure":
        rest = "".join(figure_item(figure, "figure-medium") for place, figure in enumerate(figures) if place != leading)
        return f'<div class="lead-figure"><div class="first"><div>{paragraph("figure-name", first.label)}{value_markup(first.value, "figure accent")}</div>{paragraph("item-text", first.text)}</div><div class="rest">{rest}</div></div>'
    drawn = figure_row if arrangement == "figure-rows" else figure_item
    return grouped(arrangement, [drawn(figure, "figure-medium" + (" accent" if place == leading else "")) for place, figure in enumerate(figures)])


@dataclass(frozen=True)
class SetTable:
    table: Table
    recurring: dict[str, int]

    @cached_property
    def numeric(self) -> tuple[NumericColumn | None, ...]:
        return tuple(numeric_column(tuple(row[place] for row in self.table.every_row)) if place else None for place in range(len(self.table.columns)))

    @property
    def is_comparison(self) -> bool:
        return sum(column is not None for column in self.numeric) < (len(self.numeric) - 1) / 2

    def classes(self, place: int) -> str:
        held = {"number": self.numeric[place] is not None, "chosen": bool(self.table.choice) and self.table.columns[place] == self.table.choice, "point": place == 0}
        return " ".join(name for name, holds in held.items() if holds)

    def head(self, place: int) -> str:
        name, column = self.table.columns[place], self.numeric[place]
        key = f'<i class="key" style="background: var(--tone-{self.recurring[name] + 1})"></i>' if name in self.recurring else ""
        unit = f' <span class="head-unit">({escaped(column.unit)})</span>' if column and column.unit and column.unit.casefold() not in name.casefold() else ""
        return f'<th class="{self.classes(place)}">{key}{escaped(name)}{unit}</th>'

    def cell(self, place: int, index: int) -> str:
        column = self.numeric[place]
        shown = column.cells[index] if column else self.table.every_row[index][place]
        return f'<td class="{self.classes(place)}">{escaped(shown)}</td>'

    def row_kind(self, index: int) -> str:
        if index == len(self.table.rows):
            return "total"
        return "mark" if self.table.every_row[index][0] == self.table.mark else ""

    def row(self, index: int) -> str:
        kind = " ".join(filter(None, (self.row_kind(index), "" if index in self.table.shown_places else "on-another-slide")))
        return f'<tr class="{kind}">{"".join(self.cell(place, index) for place in range(len(self.numeric)))}</tr>'

    @property
    def markup(self) -> str:
        heads = "".join(map(self.head, range(len(self.numeric))))
        places = sorted(range(len(self.table.every_row)), key=lambda index: index not in self.table.shown_places)
        rows = "".join(map(self.row, places))
        return f'<table class="{"comparison" if self.is_comparison else "amounts"}"><thead><tr>{heads}</tr></thead><tbody>{rows}</tbody></table>'


def with_reading(drawn: str, reading: str, arrangement: str) -> str:
    said = f'<div class="reading">{paragraph("item-text", reading)}</div>' if reading else ""
    return f'<div class="{arrangement}"><div class="drawn">{drawn}</div>{said}</div>'


def table_of(chart: Chart) -> Table:
    columns = ("", *(series.name or chart.unit for series in chart.series))
    rows = tuple((label, *(with_unit(series.values[place], chart.unit) for series in chart.series)) for place, label in enumerate(chart.labels))
    return Table(columns, rows, mark=chart.highlight, reading=chart.reading)


def drawn_order(chart: Chart, kind: str) -> list[int]:
    places = list(range(len(chart.labels)))
    if kind != "bar" or chart.shows == "change":
        return places
    return sorted(places, key=lambda place: -(chart_number(chart.series[0].values[place]) or 0))


def chart_plan(chart: Chart, setting: Setting) -> str:
    order = drawn_order(chart, setting.chart_kind)
    return json.dumps({
        "unit": chart.unit if setting.labels_carry_unit else "",
        "labels": [chart.labels[place] for place in order],
        "series": [{"name": series.name, "values": [chart_number(series.values[place]) for place in order]} for series in chart.series],
        "highlight": chart.highlight,
    }, ensure_ascii=False)


def chart_markup(chart: Chart, setting: Setting, tones: tuple[int, ...], frame: DeckFrame) -> str:
    is_plain = frame.accent_belongs_to_a_name and not tones and setting.chart_kind != "donut"
    style = "".join(f"--series-{place + 1}: var(--tone-{tone + 1});" for place, tone in enumerate(tones)) or (PLAIN_CHART if is_plain else "")
    unit = "" if setting.labels_carry_unit or not chart.unit else f"<figcaption>{escaped(chart.unit)}</figcaption>"
    figure = f'<figure data-chart="{setting.chart_kind}" data-plan="{escaped(chart_plan(chart, setting))}" style="{style}">{unit}</figure>'
    return with_reading(figure, chart.reading, setting.arrangement)


def drawn_layer(layer: Layer, unit: str) -> dict:
    return {"head": layer.head, "text": layer.text, "size": chart_number(layer.size) if layer.size else None, "shown": with_unit(grouped_size(layer.size), unit) if layer.size else ""}


def drawn_parts(drawing: Drawing) -> tuple[str, object]:
    if drawing.links:
        return "data-links", drawing.links
    if drawing.layers:
        return "data-layers", [drawn_layer(layer, drawing.unit) for layer in drawing.layers]
    return "data-positions", [{"label": position.label, "at": position.at, "shown": with_unit(position.at, drawing.unit)} for position in drawing.positions]


def drawing_markup(drawing: Drawing) -> str:
    name, parts = drawn_parts(drawing)
    written = f' {name}="{escaped(json.dumps(parts, ensure_ascii=False))}" data-cut="{escaped(drawing.cut or CUTS[0])}"'
    figure = f'<figure data-drawing data-accent="{escaped(drawing.accent)}" aria-label="{escaped(drawing.reading or ", ".join(drawing.parts))}"{written}></figure>'
    return with_reading(figure, drawing.reading, "drawing")


def steps_markup(steps: tuple[Item, ...], arrangement: str) -> str:
    are_numbered = not any(step.when for step in steps)
    bare = "" if any(step.text for step in steps) else " bare"
    return grouped(arrangement + bare, [f'<li class="item"><p class="when">{escaped(str(place) if are_numbered else step.when)}</p><div class="step">{item_markup(step)}</div></li>' for place, step in enumerate(steps, start=1)], "ol")


def asks_markup(asks: tuple[Item, ...], arrangement: str) -> str:
    return grouped(arrangement, [f'<li class="item">{item_markup(ask, "ask")}</li>' for ask in asks], "ol")


def body_markup(page: Page, number: int, setting: Setting, frame: DeckFrame) -> str:
    if setting.arrangement in ("asks", "ask-rows"):
        return asks_markup(page.body, setting.arrangement)
    if page.form == "points":
        return points_markup(page.body, setting.arrangement)
    if page.form == "figures":
        return figures_markup(page.body, setting.arrangement, page.title)
    if page.form == "table":
        return with_reading(SetTable(page.body, frame.recurring).markup, page.body.reading, setting.arrangement)
    if page.form == "chart" and setting.chart_kind == AS_TABLE:
        return with_reading(SetTable(table_of(page.body), frame.recurring).markup, page.body.reading, setting.arrangement)
    if page.form == "chart":
        return chart_markup(page.body, setting, frame.tones.get(number - 1, ()), frame)
    if page.form == "steps":
        return steps_markup(page.body, setting.arrangement)
    return drawing_markup(page.body)


def ground_of(page: Page, arrangement: str, frame: DeckFrame) -> str:
    if arrangement == "cover":
        return "fill" if frame.can_stand_on_the_accent and not frame.accent_belongs_to_a_name else "inverse"
    return "inverse" if arrangement == "statement" or page.form == "asks" else ""


def photo_markup(page: Page, is_measured: bool) -> str:
    if not page.photo:
        return ""
    return '<div class="photo"></div>' if is_measured else f'<img class="photo" src="{escaped(page.photo)}" data-name="Photo" alt="">'


def space_markup(page: Page) -> str:
    return f'<div class="space">{paragraph("space-name", page.space)}</div>' if page.space else ""


def placed(name: str, part: str, place: TextPlace, inner: str, share: float = 1.0) -> str:
    size = f' style="font-size: {place.size * share:g}px"' if share < 1 else ""
    return f'<div class="template-place {name}-{part}"{size}>{inner}</div>'


def written_place(name: str, part: str, place: TextPlace, texts: tuple[str, ...], template: Template) -> str:
    marked = " data-title" if part == "title" else ""
    inner = "".join(f"<p{marked}>{escaped(text)}</p>" for text in texts)
    return placed(name, part, place, inner, template.share_that_fits(place, texts))


def template_said(page: Page, name: str, held: TemplatePage, template: Template) -> str:
    title, texts = written_place(name, "title", held.title, (page.written_title,), template), page.said_beside_the_title
    if held.said is None:
        return title + paragraph("lead", page.lead) + paragraph("meta", page.meta)
    return title + (written_place(name, "said", held.said, texts, template) if texts else "")


def template_foot(name: str, number: int, held: TemplatePage) -> str:
    footer = placed(name, "footer", held.footer, f'<span class="kit-foot-title">{escaped(held.footer_text)}</span>') if held.footer else ""
    return footer + (placed(name, "number", held.number, f'<span class="kit-page-number">{number}</span>') if held.number else "")


@dataclass(frozen=True)
class Surround:
    classes: str
    said: str
    foot: str


def template_surround(page: Page, number: int, arrangement: str, template: Template, has_foot: bool) -> Surround:
    name = template.page_name(arrangement, page.holds_more_than_words)
    held = template.pages[name]
    return Surround(f"in-template on-{name}", template_said(page, name, held, template), template_foot(name, number, held) if has_foot else "")


def own_surround(page: Page, number: int, arrangement: str, frame: DeckFrame) -> Surround:
    sign = f' <span class="part-sign">{escaped(page.part_sign)}</span>' if page.part_sign else ""
    title = f'<h1 data-title class="{"display" if arrangement in WORDY else "title"}">{escaped(page.title)}{sign}</h1>'
    foot = f'<div class="kit-foot"><span class="kit-foot-title">{escaped(frame.title)}</span><span class="kit-page-number">{number}</span></div>'
    return Surround(ground_of(page, arrangement, frame), f"{paragraph('meta', page.meta)}{title}{paragraph('lead', page.lead)}", foot if frame.has_foot and arrangement != COVER else "")


def section_markup(page: Page, number: int, setting: Setting, frame: DeckFrame) -> str:
    arrangement = setting.arrangement
    around = template_surround(page, number, arrangement, frame.template, frame.has_foot) if frame.template else own_surround(page, number, arrangement, frame)
    names = ["page", f"set-{arrangement}", f"size-{setting.size}", f"group-{frame.grouping}", around.classes, "with-photo" if page.photo else "", "with-space" if page.space else "", "measured" if setting.is_measured else ""]
    notes = f'<aside class="notes">{escaped(page.notes)}</aside>' if page.notes else ""
    held = "" if arrangement in WORDY else f'<div class="body">{body_markup(page, number, setting, frame)}</div>'
    room = f' style="--room: {setting.room}px"' if setting.room else ""
    return f'<section class="{" ".join(filter(None, names))}" data-type="{COVER if arrangement == COVER else "page"}" data-page="{number}"{room}>{photo_markup(page, setting.is_measured)}{space_markup(page)}{around.said}{held}{paragraph("caveat", page.caveat)}{around.foot}{notes}</section>'
