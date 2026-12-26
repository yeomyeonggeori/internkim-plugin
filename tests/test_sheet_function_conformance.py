import datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"))

from sheet.formulas.evaluation import evaluate_workbook
from sheet.formulas.functions import EXCEL_FUNCTIONS, stored_formula
from sheet.formulas.ironcalc_compatibility import NOT_COMPARED, NOT_LIKE_EXCEL, unsupported_functions
from sheet.formulas.tree import calls_in, parse_formula

FIXTURES = Path(__file__).parent / "fixtures"
ARGUMENTS = [line.split() for line in (FIXTURES / "function_arguments.txt").read_text(encoding="utf-8").splitlines()]
PUBLISHED = json.loads((FIXTURES / "published_functions.json").read_text(encoding="utf-8"))
SEMANTIC_CASES = json.loads((Path(__file__).parent / "sheet_formula_cases.json").read_text(encoding="utf-8"))
DAY = datetime.date.fromisoformat
RANGES = {
    "N": [3, 1, 4, 1, 5], "M": [2, 7, 1, 8, 2], "D": [DAY("2027-01-05"), DAY("2027-02-08"), DAY("2027-02-09")], "T": ["a", "b", "c"], "B": [True, True, False],
    "P": [0.09, 0.11, 0.1], "C": [-70000, 12000, 25000, 28000, 31000], "E": [DAY("2027-01-01"), DAY("2027-03-01"), DAY("2027-10-30"), DAY("2028-02-15"), DAY("2028-04-01")],
}
BLANK, TEXT, NOT_AVAILABLE = "S!$A$1", "S!$A$2", "S!$A$3"
OTHERWISE = {
    "a word below": "AVERAGEA CONCAT COUNTA GCD MINA MULTINOMIAL NETWORKDAYS NETWORKDAYS.INTL ROWS SERIESSUM STDEVA STDEVPA TEXTJOIN VARA VARPA WORKDAY WORKDAY.INTL",
    "an error below": "COLUMNS COUNT COUNTA COUNTIF MATCH ROWS VLOOKUP XMATCH",
    "blanks below": "ROWS XIRR XNPV",
    "the whole column": "ROWS XIRR XNPV",
    "a word": "MATCH VLOOKUP XLOOKUP XMATCH",
    "a number as text": "MATCH NOT VLOOKUP XLOOKUP XMATCH",
    "a blank for text": "ARABIC BIN2DEC BIN2HEX BIN2OCT DATEVALUE IMLN VALUE",
}


class FunctionBook:
    def __init__(self):
        self.book = Workbook()
        self.formulas, self.values, self.ranges = self.book.active, self.book.create_sheet("S"), self.book.create_sheet("R")
        self.formulas.title = "F"
        self.values["A2"], self.values["A3"] = "abc", "=NA()"
        for column, values in enumerate(RANGES.values()):
            for below, extra in enumerate((None, "word", "=NA()")):
                for row, value in enumerate([*values, extra], 1):
                    self.ranges.cell(row, 3 * column + below + 1, value)
        self.rows = []

    def held(self, value) -> str:
        row = self.values.max_row + 1
        self.values.cell(row, 1, value)
        return f"S!A{row}"

    def range(self, kind: str, below: int = 0, more: int = 0) -> str:
        column = get_column_letter(3 * list(RANGES).index(kind) + below + 1)
        return f"R!${column}$1:${column}${len(RANGES[kind]) + more}"

    def column(self, kind: str) -> str:
        column = get_column_letter(3 * list(RANGES).index(kind) + 1)
        return f"R!{column}:{column}"

    def expect(self, case: str, formula: str, expected: str | None) -> None:
        self.rows.append((case, formula, expected))
        self.formulas.cell(len(self.rows), 1, stored_formula(formula))
        if expected is not None and expected.startswith("="):
            self.formulas.cell(len(self.rows), 2, stored_formula(expected))

    def mismatches(self) -> tuple[list[str], set[str]]:
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/functions.xlsx"
            self.book.save(path)
            values = evaluate_workbook(path).values
        wrong, left = [], set()
        for row, (case, formula, expected) in enumerate(self.rows, 1):
            found = values.get(("F", f"A{row}"))
            if found is None:
                left.add(case.split(":")[0])
                continue
            wanted = None if expected is None else values.get(("F", f"B{row}")).text if expected.startswith("=") else expected
            if found.is_error if wanted is None else not is_same(found.text, wanted):
                wrong.append(f"{case} {formula} gives {found.text}, not {wanted}")
        return wrong, left


def is_same(found: str, wanted: str) -> bool:
    try:
        return abs(float(found) - float(wanted)) <= 1e-9 * max(1, abs(float(wanted)))
    except ValueError:
        return found == wanted


def written(book: FunctionBook, argument: str) -> str:
    kind, value = argument[0], argument[1:]
    if kind == "n":
        return book.held(float(value) if "." in value else int(value))
    if kind == "d":
        return book.held(DAY(value))
    if kind == "t":
        return book.held(value)
    if kind == "=":
        return f'"{value}"' if value[0] in "<>" else value.replace('\\"', '"')
    return book.range(kind)


def argument_cases(book: FunctionBook, name: str, arguments: list[str]) -> None:
    parts = [written(book, argument) for argument in arguments]
    call = lambda position, text: f"={name}({','.join([*parts[:position], text, *parts[position + 1:]])})"
    base = f"={name}({','.join(parts)})"
    many = [position for position, argument in enumerate(arguments) if argument[0] in RANGES]
    together = lambda write: f"={name}({','.join(write(argument[0]) if position in many else parts[position] for position, argument in enumerate(arguments))})"
    book.expect(f"{name}: its own arguments", base, None)

    def expect(case: str, formula: str, expected: str) -> None:
        if name not in OTHERWISE.get(case, "").split():
            book.expect(f"{name}: {case}", formula, expected)

    for position, argument in enumerate(arguments):
        kind, value = argument[0], argument[1:]
        if kind in "nd":
            number = value if kind == "n" else str((DAY(value) - DAY("1899-12-30")).days)
            expect("a blank for a number", call(position, BLANK), call(position, "0"))
            expect("a word", call(position, TEXT), "#VALUE!")
            expect("a number as text", call(position, f'"{value}"'), call(position, number))
        if kind == "t":
            expect("a blank for text", call(position, BLANK), call(position, '""'))
        if kind in "ndt":
            expect("an error", call(position, NOT_AVAILABLE), "#N/A")
        if position in many[:1]:
            expect("blanks below", together(lambda kind: book.range(kind, more=9 - len(RANGES[kind]) if len(many) == 1 else 4)), base)
            expect("the whole column", together(book.column), base)
        if many == [position]:
            expect("a word below", call(position, book.range(kind, 1, 1)), base)
            expect("an error below", call(position, book.range(kind, 2, 1)), "#N/A")


class FunctionConformanceTest(unittest.TestCase):
    maxDiff = None

    def test_every_argument_is_read_as_excel_reads_it(self):
        book = FunctionBook()
        for name, *arguments in ARGUMENTS:
            argument_cases(book, name, arguments)
        wrong, left = book.mismatches()
        self.assertEqual(wrong, [])
        self.assertLessEqual(left, {"LCM", "WORKDAY", "NETWORKDAYS", "XIRR", "XNPV", "Z.TEST", "ZTEST", *dict.fromkeys("EDATE DATEDIF YEARFRAC WEEKNUM ISOWEEKNUM DAYS360 TEXT WORKDAY.INTL NETWORKDAYS.INTL DATEVALUE TIMEVALUE VALUE FORECAST FORECAST.LINEAR".split())})

    def test_published_examples_give_their_published_results(self):
        book = FunctionBook()
        for formula, _ in PUBLISHED:
            book.expect(formula, formula, None)
        _, left = book.mismatches()
        self.assertEqual(left, set())
        with tempfile.TemporaryDirectory() as directory:
            book.book.save(f"{directory}/published.xlsx")
            values = evaluate_workbook(f"{directory}/published.xlsx").values
        found = [(formula, values[("F", f"A{row}")].text, result) for row, (formula, result) in enumerate(PUBLISHED, 1)]
        self.assertEqual([case for case in found if not (case[1] == case[2] if isinstance(case[2], str) else abs(float(case[1]) - case[2]) <= 1e-5 * max(0.1, abs(case[2])))], [])

    def test_the_errors_of_a_function_nobody_compared_are_never_written(self):
        compared = {name for name, *_ in ARGUMENTS} | {call.function for formula, *_ in [*SEMANTIC_CASES, *PUBLISHED] for call in calls_in(parse_formula(formula))}
        self.assertEqual(EXCEL_FUNCTIONS - unsupported_functions() - NOT_LIKE_EXCEL - compared, NOT_COMPARED)

    def test_a_formula_that_stops_the_engine_leaves_every_other_formula_its_value(self):
        book = Workbook()
        book.active.append(["=1/4", "=_xlfn.BINOM.INV(6,0.5,A9)", "=B1+1", "=SUM(2,3)"])
        with tempfile.TemporaryDirectory() as directory:
            book.save(f"{directory}/stops.xlsx")
            evaluation = evaluate_workbook(f"{directory}/stops.xlsx")
        self.assertEqual(evaluation.values[("Sheet", "D1")].text, "5")
        self.assertNotIn(("Sheet", "B1"), evaluation.values)


if __name__ == "__main__":
    unittest.main()
