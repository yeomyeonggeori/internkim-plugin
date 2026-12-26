from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal
import re


from core.currencies import CURRENCY_SYMBOLS, WRITTEN_CURRENCIES
from core.number_format import displayed
from core.office_result import Issue
from schemas.expression import Binary, Call, Negate, Number, Path, Scope, Text, evaluate, referenced_paths
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.formula_language import SENTENCE_FUNCTIONS, SheetParser
from sheet.declared.measures import Measure
from sheet.declared.moments import FORMATS, Moment, counted_from_zero, is_moment, moment_format, moment_unit
from sheet.declared.placed import MORE_LABELS
from sheet.declared.particles import with_fitting_particle
from sheet.declared.row_formulas import AGGREGATES, rewritten
from sheet.declared.source_tables import Column, SourceTable, exact_number, invalid
from sheet.declared.units import WON_SUFFIX, NumberFormat, Unit, computed_decimals, given_decimals, labelled_format, names_unit
from sheet.declared.view_formulas import combined_text, excel_text, result_unit
from sheet.declared.vocabulary import EXTREMES, MOMENT_TYPES
from sheet.workbook_declaration import HOLDS_NOTHING, MOST_SENTENCES


SLOT = re.compile(r"\{([^{}]*)\}")
CLAUSE_END = re.compile(r"[.,:;]")
TYPED_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
CURRENCY_WORDS = (WON_SUFFIX, *WRITTEN_CURRENCIES)
SENTENCE_ENDS = (".", "!", "?")
QUOTE = '"'
SPACE_BETWEEN = '&" "&'
NAMING_FUNCTIONS = ("whereFirst", "which")
MOST_LISTED = 30
NOT_KNOWN = "–"
NONE_WORDS = {"ko": "없음", "en": "none"}
NONE_SENTENCES = {"ko": "해당하는 것이 없습니다.", "en": "There is none."}
SMALLEST_TELLING_NUMBER = 10
COUNT_FORMAT = NumberFormat("0", is_signed=False)


@dataclass(frozen=True)
class Figures:
    cells: list[str]
    values: list
    unit: Unit
    number_format: NumberFormat | None
    total: tuple[str, Decimal | None] | None = None

    @property
    def range(self) -> str:
        return f"{self.cells[0]}:{self.cells[-1]}"


@dataclass(frozen=True)
class SpokenView:
    labels: list[list[str]]
    label_texts: list[str]
    figures: dict[str, Figures]
    moments: dict[int, NumberFormat] = field(default_factory=dict)

    def label_at(self, position_text: str) -> str:
        return '&" "&'.join(self.written(index, f"INDEX({cells[0]}:{cells[-1]},{position_text})") for index, cells in enumerate(self.labels))

    def written(self, index: int, text: str) -> str:
        return f'TEXT({text},"{self.moments[index].code}")' if index in self.moments else text

    @property
    def label_count(self) -> str:
        cells = self.labels[0]
        is_down = cells[0].rstrip("0123456789") == cells[-1].rstrip("0123456789")
        return f"{'ROWS' if is_down else 'COLUMNS'}({cells[0]}:{cells[-1]})"

    def label_cells(self, index: int) -> str:
        return '&" "&'.join(self.written(place, cells[index]) for place, cells in enumerate(self.labels))


@dataclass(frozen=True)
class Operand:
    text: str
    value: object
    unit: Unit | None
    number_format: NumberFormat | None


@dataclass(frozen=True)
class Sentence:
    formula: str
    shown: str


@dataclass
class SentenceReader:
    names: DeclaredNames
    language: str
    location: str
    view: SpokenView | None = None
    document: str | None = None
    facts: dict[str, Operand] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    operands: dict[str, Operand] = field(default_factory=dict)
    beneath: SpokenView | None = None

    def reading(self, expression) -> SentenceReader:
        is_beneath = self.beneath is not None and any(name in self.beneath.figures for name in referenced_paths(expression))
        return replace(self, view=self.beneath, beneath=None) if is_beneath else self

    def sentence(self, template: str) -> Sentence:
        texts, pieces, shown = SLOT.split(template), [], ""
        for index, piece in enumerate(texts):
            if index % 2:
                texts[index + 1] = without_repeated_ending(texts[index + 1], endings(self.parsed(piece)))
                said = self.slot(piece, texts[index + 1])
                texts[index + 1] = with_fitting_particle(texts[index + 1], said.value)
                pieces.append(said.text)
                shown += said.value
            elif piece:
                self.refuse_loose_braces(piece)
                self.refuse_typed_figures(piece)
                pieces.append(f'"{piece.replace('"', '""')}"')
                shown += piece
        return self.with_the_empty_case(Sentence("=" + "&".join(pieces), shown), texts)

    def with_the_empty_case(self, sentence: Sentence, texts: list[str]) -> Sentence:
        named = [call for slot in texts[1::2] for call in calls_outside_a_case(self.parsed(slot)) if call.function in NAMING_FUNCTIONS]
        if not named:
            return sentence
        readers = [self.reading(call) for call in named]
        conditions = [reader.condition_words(call.arguments[0]) for reader, call in zip(readers, named)]
        found = [reader.operand(call) for reader, call in zip(readers, named)]
        empty = [f'"{words.replace(QUOTE, QUOTE * 2)}: "&{operand.text}&"."' for words, operand in zip(conditions, found)]
        counted = ",".join(f"SUMPRODUCT({reader.condition_over(call.arguments[0])})" for reader, call in zip(readers, named))
        formula = f'=IF(MIN({counted})=0,{SPACE_BETWEEN.join(empty)},{sentence.formula[1:]})'
        if all(reader.holding(call.arguments[0]) for reader, call in zip(readers, named)):
            return Sentence(formula, sentence.shown)
        shown = " ".join(f"{words}: {operand.value}." for words, operand in zip(conditions, found))
        self.issues.append(HOLDS_NOTHING.issue(f"{self.location}: there is no row to name now, so it reads {shown!r}", self.location, f"word the empty case yourself: {both_cases(texts, [call_text(call.arguments[0]) for call in named], NONE_SENTENCES[self.language])}"))
        return Sentence(formula, shown)

    def condition_words(self, comparison: Binary) -> str:
        figure = next(self.view.figures[name] for name in referenced_paths(comparison) if name in self.view.figures)

        def words(part) -> str:
            if isinstance(part, Number) and figure.unit.is_number:
                return displayed(float(part.value), labelled_format(figure.unit, given_decimals(figure.unit, [part.value]), self.language).spoken).text
            return call_text(part)

        return f"{words(comparison.left)} {comparison.operator} {words(comparison.right)}"

    def slot(self, text: str, followed_by: str) -> Operand:
        return self.said(self.parsed(text), followed_by)

    def said(self, expression, followed_by: str) -> Operand:
        figure = self.read(expression)
        unit_word = figure.number_format.suffix.strip('"/ ') if figure.number_format is not None else ""
        if unit_word and (followed_by.lstrip().startswith(unit_word) or names_unit(CLAUSE_END.split(followed_by)[0], unit_word)):
            figure = replace(figure, number_format=replace(figure.number_format, suffix=""))
        return self.written_out(figure)

    def parsed(self, text: str):
        return SheetParser(text, self.location, (*self.names.every, *(self.view.figures if self.view else ()), *self.facts), SENTENCE_FUNCTIONS).parse()

    def read(self, expression) -> Operand:
        return self.worded(expression) if is_worded(expression) else self.figure(expression)

    def worded(self, part) -> Operand:
        if isinstance(part, Text):
            self.refuse_typed_figures(part.value)
            return Operand(excel_text(part, lambda call: None, str), part.value, None, None)
        if isinstance(part, Binary) and part.operator == "&":
            return self.joined(joined_parts(part))
        if not is_worded(part):
            return self.written_out(self.figure(part))
        tested, *branches = part.arguments
        read = rewritten(tested, self.operand_path)
        is_met = bool(evaluate(read, Scope(value_of=lambda name: self.operands[name].value)))
        met, unmet = (self.worded(branch) for branch in branches)
        condition = excel_text(read, lambda call: None, lambda name: self.operands[name].text)
        return Operand(f"IF({condition},{met.text},{unmet.text})", met.value if is_met else unmet.value, None, None)

    def joined(self, parts: list) -> Operand:
        read: list[Operand] = []
        for index, part in enumerate(parts):
            if isinstance(part, Text) and index and not isinstance(parts[index - 1], Text):
                part = Text(with_fitting_particle(part.value, read[-1].value))
            following = parts[index + 1].value if index + 1 < len(parts) and isinstance(parts[index + 1], Text) else ""
            read.append(self.worded(part) if isinstance(part, Text) else self.said(part, following))
        return Operand("&".join(operand.text for operand in read), "".join(operand.value for operand in read), None, None)

    def figure(self, expression) -> Operand:
        read = rewritten(expression, self.operand_path)
        if isinstance(read, Path):
            return self.operands[read.name]
        value = evaluate(read, Scope(value_of=lambda name: self.operands[name].value))
        unit = result_unit(read, lambda name: self.operands[name].unit) or Unit("quantity")
        written = excel_text(read, lambda call: None, lambda name: self.operands[name].text)
        if unit.type in MOMENT_TYPES:
            return Operand(written, value, unit, FORMATS[unit.type])
        if not unit.is_number:
            return Operand(written, NOT_KNOWN if value is None else value, None, None)
        number_format = labelled_format(unit, computed_decimals(unit, [value] if value is not None else []), self.language)
        return Operand(written, value, unit, number_format)

    def written_out(self, operand: Operand) -> Operand:
        if operand.number_format is None:
            return Operand(operand.text, str(operand.value), None, None)
        code = operand.number_format.spoken
        spoken = f'TEXT({operand.text},"{code.replace(chr(34), chr(34) * 2)}")'
        if operand.value is None:
            return Operand(f'IFERROR(IF(ISNUMBER({operand.text}),{spoken},"{NOT_KNOWN}"),"{NOT_KNOWN}")', NOT_KNOWN, None, None)
        return Operand(spoken, displayed(float(operand.value), code).text, None, None)

    def operand_path(self, part) -> Path | None:
        operand = self.operand(part)
        if operand is None:
            return None
        self.operands[operand.text] = operand
        return Path(operand.text)

    def operand(self, part) -> Operand | None:
        reader = self.reading(part)
        if reader is not self:
            return reader.operand(part)
        if isinstance(part, Path):
            return self.facts.get(part.name) or self.single(part.name)
        if not isinstance(part, Call):
            return None
        if part.function in AGGREGATES and len(part.arguments) == 1 and isinstance(part.arguments[0], Path) and part.arguments[0].name in self.names.of_other_tables:
            return self.whole_column(part)
        is_of_the_view = self.view is not None and len(part.arguments) == 1 and isinstance(part.arguments[0], Path) and part.arguments[0].name in self.view.figures
        reader = VIEW_READERS.get(SAME_READERS.get(part.function, part.function) if is_of_the_view else part.function)
        if reader is None:
            return None
        if self.view is None or not self.view.labels and part.function in LABEL_READERS:
            raise invalid(f"{self.location}: {part.function}() reads the rows of a view, and there are none here; write the figure's name by itself, or sum(Table.Column)", self.location)
        return reader(self, part)

    def single(self, name: str) -> Operand:
        if self.view is not None and self.view.labels and name in self.view.figures:
            raise invalid(f"{self.location}: {name} is a row or column of figures; say which one with {', '.join(function for function in VIEW_READERS if function not in ('count', 'which'))}", self.location, f"write {{total({name})}} or {{highest({name})}}")
        if name in self.names.of_other_tables and len(self.names.of_other_tables[name][0].rows) == 1:
            return self.single_row(*self.names.of_other_tables[name])
        figure = None if self.names.is_single(name) else self.names.single_figure(name, self.document, self.location)
        if figure is not None:
            return self.single_row(*figure)
        if not self.names.is_single(name):
            raise invalid(f"{self.location}: {name!r} is no figure of this view", self.location, f"name one of {', '.join(self.view.figures) if self.view else 'the total steps'}, an assumption, or sum(Table.Column)")
        value, unit = self.names.value(name), self.names.unit(name)
        if is_moment(value):
            return moment_operand(self.names.address(name), value)
        shown_as = labelled_format(unit, given_decimals(unit, [value] if value is not None else []), self.language) if unit.is_number else None
        return Operand(self.names.address(name), value, unit, shown_as)

    def single_row(self, table: SourceTable, column: Column) -> Operand:
        value = table.rows[0][table.index(column.name)]
        if is_moment(value):
            return moment_operand(table.fixed_cell(column.name, 0), value)
        if not column.holds_numbers:
            return Operand(table.fixed_cell(column.name, 0), value, None, None)
        number = None if value is None else exact_number(value)
        return Operand(table.fixed_cell(column.name, 0), number, column.unit, labelled_format(column.unit, table.decimals(column, column.unit), self.language))

    def whole_column(self, call: Call) -> Operand:
        table, column = self.names.of_other_tables[call.arguments[0].name]
        measure = Measure(table, column, self.names.assumptions, AGGREGATES[call.function])
        value = measure.value({})
        return Operand(combined_text(table, column, [], measure.combine), value, measure.unit, labelled_format(measure.unit, measure.decimals(measure.unit, [value] if value is not None else []), self.language))

    def figures(self, call: Call) -> Figures:
        name = call.arguments[0].name if isinstance(call.arguments[0], Path) else None
        if name not in self.view.figures:
            raise invalid(f"{self.location}: {call.function}() takes one of {', '.join(self.view.figures)}", self.location)
        return self.view.figures[name]

    def number(self, text: str, value: Decimal | None, figures: Figures) -> Operand:
        if is_moment(value):
            return moment_operand(text, value)
        decimals = len(figures.number_format.digits.partition(".")[2].rstrip("%")) if figures.number_format else 0
        return Operand(text, value, figures.unit, labelled_format(figures.unit, decimals, self.language))

    def total(self, call: Call) -> Operand:
        figures = self.figures(call)
        if figures.total is None:
            raise invalid(f"{self.location}: {call.arguments[0].name} does not add up, so it has no total", self.location, "say highest(), lowest() or last() of it")
        return self.number(*figures.total, figures)

    def lowest(self, call: Call) -> Operand:
        return self.extreme(call, *EXTREMES["lowest"])

    def highest(self, call: Call) -> Operand:
        return self.extreme(call, *EXTREMES["highest"])

    def extreme(self, call: Call, function: str, chosen: Callable) -> Operand:
        figures = self.figures(call)
        return self.number(f"{function}({figures.range})", chosen(given(figures.values), default=None), figures)

    def last(self, call: Call) -> Operand:
        figures = self.figures(call)
        return self.number(figures.cells[-1], figures.values[-1], figures)

    def where_lowest(self, call: Call) -> Operand:
        return self.where_extreme(call, *EXTREMES["lowest"])

    def where_highest(self, call: Call) -> Operand:
        return self.where_extreme(call, *EXTREMES["highest"])

    def where_extreme(self, call: Call, function: str, chosen: Callable) -> Operand:
        figures = self.figures(call)
        extreme, found = f"{function}({figures.range})", chosen(given(figures.values), default=None)
        tied = [label for label, value in zip(self.view.label_texts, figures.values) if found is not None and value == found]
        if len(self.view.label_texts) > MOST_LISTED:
            before, after = MORE_LABELS[self.language].split("{count}")
            others = f'COUNTIF({figures.range},{extreme})-1'
            named = f'{self.view.label_at(f"MATCH({extreme},{figures.range},0)")}&IF({others}>0,"{before}"&{others}&"{after}","")'
            shown = tied[0] + (MORE_LABELS[self.language].format(count=len(tied) - 1) if tied[1:] else "") if tied else NOT_KNOWN
            return Operand(f'IFERROR({named},"{NOT_KNOWN}")', shown, None, None)
        listed = self.labels_where(f"AND(ISNUMBER({cell}),{cell}={extreme})" for cell in figures.cells)
        return Operand(f'IF(COUNT({figures.range})=0,"{NOT_KNOWN}",{listed})', ", ".join(tied) or NOT_KNOWN, None, None)

    def labels_where(self, conditions: Iterable[str]) -> str:
        named = "&".join(f'IF({condition},", "&{self.view.label_cells(index)},"")' for index, condition in enumerate(conditions))
        return f"MID({named},3,999)"

    def where_first(self, call: Call) -> Operand:
        comparison = self.comparison(call)
        holding = self.holding(comparison)
        found = self.view.label_texts[holding[0]] if holding else NONE_WORDS[self.language]
        place = self.view.label_at(f"MATCH(1,INDEX({self.condition_over(comparison)},0),0)")
        return Operand(f'IFERROR({place},"{NONE_WORDS[self.language]}")', found, None, None)

    def count(self, call: Call) -> Operand:
        if not call.arguments:
            return Operand(self.view.label_count, Decimal(len(self.view.label_texts)), Unit("quantity"), COUNT_FORMAT)
        comparison = self.comparison(call)
        return Operand(f"SUMPRODUCT({self.condition_over(comparison)})", Decimal(len(self.holding(comparison))), Unit("quantity"), COUNT_FORMAT)

    def which(self, call: Call) -> Operand:
        comparison, count = self.comparison(call), len(self.view.label_texts)
        if count > MOST_LISTED:
            raise invalid(f"{self.location}: which() would list up to {count} names", self.location, f"say count({call_text(comparison)}) of a view with more than {MOST_LISTED} rows")
        listed = self.labels_where(self.condition_at(comparison, index) for index in range(count))
        holding = [self.view.label_texts[index] for index in self.holding(comparison)]
        none = NONE_WORDS[self.language]
        return Operand(f'IF(SUMPRODUCT({self.condition_over(comparison)})=0,"{none}",{listed})', ", ".join(holding) or none, None, None)

    def comparison(self, call: Call) -> Binary:
        comparison = call.arguments[0]
        compared = [name for name in referenced_paths(comparison) if name in self.view.figures]
        if not isinstance(comparison, Binary) or not compared:
            raise invalid(f"{self.location}: {call.function}() takes a comparison of a figure of the view, such as {call.function}({next(iter(self.view.figures))} > 0)", self.location)
        return comparison

    def condition_over(self, comparison: Binary) -> str:
        names = [name for name in dict.fromkeys(referenced_paths(comparison)) if name in self.view.figures]
        given_tests = [f'({self.view.figures[name].range}<>"")' for name in names]
        written = excel_text(comparison, lambda call: None, lambda name: self.view.figures[name].range if name in self.view.figures else self.names.address(name))
        return "*".join([*given_tests, f"({written})"])

    def condition_at(self, comparison: Binary, index: int) -> str:
        names = [name for name in dict.fromkeys(referenced_paths(comparison)) if name in self.view.figures]
        given_tests = [f'{self.view.figures[name].cells[index]}<>""' for name in names]
        written = excel_text(comparison, lambda call: None, lambda name: self.view.figures[name].cells[index] if name in self.view.figures else self.names.address(name))
        return f"AND({','.join([*given_tests, written])})"

    def holding(self, comparison: Binary) -> list[int]:
        def value_at(index: int) -> Callable[[str], object]:
            return lambda name: self.view.figures[name].values[index] if name in self.view.figures else self.names.value(name)

        return [index for index in range(len(self.view.label_texts)) if evaluate(comparison, Scope(value_of=value_at(index)))]

    def refuse_loose_braces(self, text: str) -> None:
        if "{" in text or "}" in text:
            raise invalid(f"{self.location}: a brace in {text.strip()!r} is opened or closed without the other", self.location, "write each figure as {total(Amount)}, with one brace before it and one after")

    def refuse_typed_figures(self, text: str) -> None:
        for match in TYPED_NUMBER.finditer(text):
            value = Decimal(match.group().replace(",", ""))
            before, after = text[:match.start()].rstrip()[-1:], text[match.end():].lstrip()
            is_measured = before in CURRENCY_SYMBOLS.values() or after.startswith(("%", *CURRENCY_WORDS))
            named = self.name_of_value(value / 100 if after.startswith("%") else value)
            if is_measured or named is not None:
                written = match.group() + ("%" if after.startswith("%") else "")
                raise invalid(f"{self.location}: {written!r} types a figure into the sentence, where it goes stale when an input changes", self.location, f"write it as {{{named}}}" if named else "write it as a figure in braces, such as {total(...)} or an assumption's name")

    def name_of_value(self, value: Decimal) -> str | None:
        if value % 1 == 0 and value < SMALLEST_TELLING_NUMBER:
            return None
        singles = [name for name in self.names.assumptions.names if self.names.value(name) == value]
        listed = [f"highest({name})" for name, figures in (self.view.figures.items() if self.view else ()) if value in given(figures.values)]
        return next(iter([*singles, *listed]), None)


def moment_operand(text: str, value: Moment) -> Operand:
    return Operand(text, counted_from_zero(value), moment_unit(value), moment_format(value))


LABEL_READERS = ("whereLowest", "whereHighest", "whereFirst", "count", "which")
VIEW_READERS = {
    "total": SentenceReader.total, "lowest": SentenceReader.lowest, "highest": SentenceReader.highest, "last": SentenceReader.last,
    "whereLowest": SentenceReader.where_lowest, "whereHighest": SentenceReader.where_highest, "whereFirst": SentenceReader.where_first,
    "count": SentenceReader.count, "which": SentenceReader.which,
}
SAME_READERS = {"sum": "total", "min": "lowest", "max": "highest"}


def given(values: list) -> list[Decimal]:
    return [value for value in values if isinstance(value, Decimal)]


def is_worded(expression) -> bool:
    if isinstance(expression, Call):
        return expression.function == "if" and any(is_worded(branch) for branch in expression.arguments[1:])
    return isinstance(expression, Text) or isinstance(expression, Binary) and expression.operator == "&"


def endings(expression) -> list[str]:
    if isinstance(expression, Text):
        return [expression.value]
    if isinstance(expression, Binary) and expression.operator == "&":
        return endings(expression.right)
    return [ending for branch in expression.arguments[1:] for ending in endings(branch)] if is_worded(expression) else []


def without_repeated_ending(after: str, endings: list[str]) -> str:
    ending = CLAUSE_END.split(after)[0]
    if ending.strip() and any(end.rstrip(" .!?").endswith(ending.strip()) for end in endings):
        after = after[len(ending):]
    is_closed = bool(endings) and all(end.rstrip().endswith(SENTENCE_ENDS) for end in endings)
    return after[1:] if is_closed and after.startswith(SENTENCE_ENDS) else after


def calls_outside_a_case(expression) -> list[Call]:
    if is_worded(expression) and isinstance(expression, Call):
        return []
    parts = expression.arguments if isinstance(expression, Call) else (expression.left, expression.right) if isinstance(expression, Binary) else (expression.operand,) if isinstance(expression, Negate) else ()
    own = [expression] if isinstance(expression, Call) else []
    return own + [call for part in parts for call in calls_outside_a_case(part)]


def both_cases(texts: list[str], conditions: list[str], empty: str) -> str:
    counted = [f"count({condition})" for condition in conditions]
    fewest = counted[0] if len(counted) == 1 else f"min({', '.join(counted)})"
    pieces = [piece if index % 2 else f'"{piece.replace(QUOTE, "")}"' for index, piece in enumerate(texts) if piece]
    return f'{{if({fewest} = 0, "{empty}", {" & ".join(pieces)})}}'


def joined_parts(expression) -> list:
    if isinstance(expression, Binary) and expression.operator == "&":
        return joined_parts(expression.left) + joined_parts(expression.right)
    return [expression]


def flat_slots(template: str) -> str:
    flat, quoted = "", []
    for character in template:
        if character == "{":
            flat += ('" & (' if quoted[-1] else "(") if quoted else character
            quoted.append(False)
        elif character == "}" and quoted:
            quoted.pop()
            flat += (') & "' if quoted[-1] else ")") if quoted else character
        else:
            if character == '"' and quoted:
                quoted[-1] = not quoted[-1]
            flat += character
    return flat


def with_flat_slots(declaration: dict) -> dict:
    def flat(entry: dict) -> dict:
        says = {"says": [flat_slots(sentence) for sentence in entry["says"]]} if entry.get("says") else {}
        facts = {"facts": [fact | {"value": flat_slots(fact["value"])} if isinstance(fact.get("value"), str) else fact for fact in entry["facts"]]} if entry.get("facts") else {}
        return entry | says | facts

    return declaration | {name: [flat(entry) for entry in declaration[name]] for name in ("documents", "views", "schedules") if declaration.get(name)}


def call_text(comparison: Binary) -> str:
    return excel_text(comparison, lambda call: None, lambda name: name)


def sentences_of(templates: list[str], reader: SentenceReader) -> list[Sentence]:
    if len(templates) > MOST_SENTENCES:
        raise invalid(f"{reader.location}: {len(templates)} sentences, more than the {MOST_SENTENCES} a reader takes in above a view", reader.location, "keep the ones that answer the request")
    unspoken = next((index for index, template in enumerate(templates) if not SLOT.search(template)), None)
    if unspoken is not None:
        location = f"{reader.location}[{unspoken}]"
        raise invalid(f"{location}: a sentence in says holds at least one figure in braces, computed from cells", location, "write the figure as {total(Amount)} or {Target margin}, or move a sentence without figures to notes")
    return [reader.sentence(template) for template in templates]
