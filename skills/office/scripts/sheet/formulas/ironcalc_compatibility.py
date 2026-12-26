from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
import re

from openpyxl.formula.tokenizer import Token

from sheet.formulas.functions import DYNAMIC_ARRAY_FUNCTIONS, EXCEL_FUNCTIONS, FUTURE_FUNCTIONS, SPILL_REFERENCE_FUNCTION, WORKSHEET_ONLY_FUNCTIONS, stored_function_name
from sheet.formulas.parameters import REFERENCE, parameter_class
from sheet.formulas.tree import Call, Group, NotComputable, calls_in, meaningful, parse_formula, render, sibling_nodes, text_literal, tokens_in
from sheet.formulas.written_names import has_unknown_name


ROUNDING_FUNCTIONS = frozenset(("ROUND", "ROUNDUP", "ROUNDDOWN"))
# IronCalc 0.8.3 ROUND/ROUNDUP/ROUNDDOWN scale by 10^digits after their 15-digit cleanup, so ROUND(1.005,2) gives 1
# (base/src/functions/math_and_trigonometry/mathematical.rs fn_round); its own digits=0 path cleans the scaled value.
SCALED_ROUNDING = (
    "_xlfn.LET(_xlpm.internkimvalue,{value},_xlpm.internkimdigits,TRUNC({digits}),"
    "IF(_xlpm.internkimdigits>=0,"
    "{function}(_xlpm.internkimvalue*10^_xlpm.internkimdigits,0)/10^_xlpm.internkimdigits,"
    "{function}(_xlpm.internkimvalue/10^-_xlpm.internkimdigits,0)*10^-_xlpm.internkimdigits))"
)
COUNTED_BY_A_NUMBER = frozenset(("LEFT", "RIGHT", "MID"))
STOPS_BEFORE_AN_ERROR = frozenset(("AND", "OR"))
IN_FIRST_TWO_MONTHS = "(_xlpm.internkimday<61)*(_xlpm.internkimday>=0)"
DAY_ZERO = {
    "YEAR": "1900",
    "MONTH": "IF(_xlpm.internkimday<32,1,2)",
    "DAY": "INT(_xlpm.internkimday)-IF(_xlpm.internkimday<32,0,31)",
    "WEEKDAY": "WEEKDAY(_xlpm.internkimday+7{kind})",
}
COUNTS_WORKDAYS = frozenset(("WORKDAY", "WORKDAY.INTL", "NETWORKDAYS", "NETWORKDAYS.INTL"))
TEMPERATURES = frozenset(("C", "cel", "F", "fah", "K", "kel", "Rank", "Reau"))
FIRST_MONTH_ENDS = (
    "_xlfn.LET(_xlpm.internkimstart,{start},_xlpm.internkimmonth,IF(_xlpm.internkimstart<32,1,2)+{months},"
    "IF((_xlpm.internkimstart<61)*(_xlpm.internkimstart>=0)*(_xlpm.internkimmonth>0),"
    "IF(_xlpm.internkimmonth<3,CHOOSE(_xlpm.internkimmonth,31,60),EOMONTH(61,_xlpm.internkimmonth-3)),"
    "EOMONTH(_xlpm.internkimstart,{months})))"
)
# IronCalc 0.8.3 counts a blank cell of a range as 0 in LCM and as a category in CHISQ.TEST, where Excel skips it; the
# evaluated copy holds sheets of its own
NOT_LIKE_EXCEL = frozenset(("LCM", "CHISQ.TEST", "CHITEST", "SHEET", "SHEETS"))
# errors IronCalc 0.8.3 gives where Excel has a value: two ranges on different sheets, a blank date, a count written as
# text; and the functions whose errors have not been compared with Excel's
PAIRED_RANGES = "CORREL PEARSON RSQ SLOPE INTERCEPT STEYX FORECAST FORECAST.LINEAR SUMX2MY2 SUMX2PY2 SUMXMY2"
READS_BLANK_DATES = "WORKDAY WORKDAY.INTL NETWORKDAYS NETWORKDAYS.INTL EDATE EOMONTH DATEDIF YEARFRAC WEEKNUM ISOWEEKNUM DAYS360 XIRR XNPV"
ERRORS_NOT_TRUSTED = {
    **dict.fromkeys(PAIRED_RANGES.split(), ("#VALUE!",)),
    **dict.fromkeys(READS_BLANK_DATES.split(), ("#NUM!",)),
    **dict.fromkeys(("TEXT", "DATEVALUE", "TIMEVALUE", "VALUE", "Z.TEST", "ZTEST"), ("#VALUE!",)),
}
OPERATORS_BINDING_A_PRODUCT = ("/", "^")
SINGLE_CRITERIA_FUNCTIONS = frozenset(("COUNTIF", "SUMIF", "AVERAGEIF"))
FIRST_CRITERIA_RANGE = {"COUNTIF": 0, "SUMIF": 0, "AVERAGEIF": 0, "COUNTIFS": 0, "SUMIFS": 1, "AVERAGEIFS": 1, "MAXIFS": 1, "MINIFS": 1}
NEEDS_A_RANGE = frozenset((*FIRST_CRITERIA_RANGE, "RANK", "RANK.EQ", "RANK.AVG"))
ONE_CELL = re.compile(r"(?:^|!)\$?[A-Za-z]{1,3}\$?\d+$")
UNSUPPORTED_ERRORS = frozenset(("#NAME?", "#N/IMPL!"))
# IronCalc 0.8.3 answers #VALUE! for ROWS and COLUMNS of an array that is not a reference; counting one
# column or one row of it gives the same size
ARRAY_SIZE_FUNCTIONS = {"ROWS": "CHOOSECOLS", "COLUMNS": "CHOOSEROWS"}
ARRAY_RESULT_FUNCTIONS = DYNAMIC_ARRAY_FUNCTIONS - {SPILL_REFERENCE_FUNCTION}
# IronCalc 0.8.3 does not know HYPERLINK; its value is the text it shows
REWRITTEN_FUNCTIONS = frozenset(("HYPERLINK",))
# IronCalc 0.8.3 cuts a time a hair before the minute down to the minute before it, where Excel rounds it to the millisecond
TO_THE_MILLISECOND = "_xlfn.LET(_xlpm.internkimmoment,{value},{function}(IF(ISNUMBER(_xlpm.internkimmoment),_xlpm.internkimmoment+0.0000000058,_xlpm.internkimmoment),{format}))"
NAME_ERROR_FORMULA = "=INTERNKIMNAMEERROR()"
QUOTED = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]')
DATE_TOKENS = re.compile(r"[yYmMdDhHsS]|AM/PM|A/P", re.IGNORECASE)
NUMBER_TEXT = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


@dataclass(frozen=True)
class CriteriaPair:
    range_text: str
    criteria_text: str
    criteria_literal: str | None


@dataclass(frozen=True)
class Preparation:
    formula: str
    is_computable: bool
    fixed_error: str | None
    criteria: tuple[CriteriaPair, ...]
    may_be_a_range: bool = False
    has_unknown_name: bool = False


@lru_cache(maxsize=1)
def unsupported_functions() -> frozenset:
    import ironcalc

    names = sorted(EXCEL_FUNCTIONS)
    model = ironcalc.create("probe", "en", "UTC")
    for row, name in enumerate(names, 1):
        model.set_user_input(0, row, 1, f"={stored_function_name(name)}()")
    model.evaluate()
    return frozenset(name for row, name in enumerate(names, 1) if model.get_cell_value(0, row, 1) in UNSUPPORTED_ERRORS)


def prepare(formula: str, allows_user_functions: bool, context) -> Preparation:
    nodes = parse_formula(formula)
    try:
        return prepared(context.written_out(nodes), formula, allows_user_functions, context) if nodes is not None else not_computable(formula)
    except NotComputable:
        return not_computable(formula)


def not_computable(formula: str) -> Preparation:
    return Preparation(formula, False, None, ())


def prepared(nodes: list, formula: str, allows_user_functions: bool, context) -> Preparation:
    calls = list(calls_in(nodes))
    if any(is_unprefixed_future_call(call) for call in calls):
        return Preparation(NAME_ERROR_FORMULA, True, "#NAME?", ())
    if allows_user_functions and any(call.function not in EXCEL_FUNCTIONS for call in calls) or not all(map(is_computed_like_excel, calls)):
        return not_computable(formula)
    settled = context.settled(nodes)
    return Preparation(engine_formula(settled), True, None, tuple(pair for call in calls_in(settled) for pair in criteria_pairs(call)), context.may_be_a_range(settled), has_unknown_name(nodes))


def is_computed_like_excel(call: Call) -> bool:
    if call.function in unsupported_functions() - REWRITTEN_FUNCTIONS or call.function in NOT_LIKE_EXCEL:
        return False
    return is_text_computable(call) and not converts_a_temperature(call) and not lists_holidays_as_text(call)


def converts_a_temperature(call: Call) -> bool:
    # IronCalc 0.8.3 converts 68 F to 19.65 C
    return call.function == "CONVERT" and any(unit is None or unit in TEMPERATURES for unit in map(text_literal, call.arguments[1:]))


def lists_holidays_as_text(call: Call) -> bool:
    # IronCalc 0.8.3 answers #VALUE! for holidays written as {"2027-01-01"}
    return call.function in COUNTS_WORKDAYS and any(token.subtype == Token.TEXT for argument in call.arguments[2:] for node in argument if isinstance(node, Group) for token in tokens_in([node]))


def engine_formula(nodes: list) -> str:
    multiply_for_double_negation(nodes)
    return "=" + render(nodes, evaluation_call)


def multiply_for_double_negation(nodes: list) -> None:
    # IronCalc 0.8.3 gives 0 for a negated range, so SUMPRODUCT(--(A1:A9>0)) is evaluated as SUMPRODUCT(1*(A1:A9>0))
    for siblings in sibling_nodes(nodes):
        for index, (first, second) in enumerate(pairwise(siblings)):
            before = siblings[index - 1] if index else None
            if is_negation(first) and is_negation(second) and getattr(before, "value", "") not in OPERATORS_BINDING_A_PRODUCT:
                first.value, second.value = "1", "*"


def is_negation(node: object) -> bool:
    return isinstance(node, Token) and node.type == Token.OP_PRE and node.value == "-"


def is_unprefixed_future_call(call: Call) -> bool:
    if call.function not in FUTURE_FUNCTIONS and call.function not in WORKSHEET_ONLY_FUNCTIONS:
        return False
    return not call.name.upper().startswith("_XLFN.")


def evaluation_call(call: Call) -> str | None:
    if call.function in COUNTED_BY_A_NUMBER:
        return with_numeric_counts(call)
    if call.function in STOPS_BEFORE_AN_ERROR:
        return checked_for_errors(call)
    if call.function in COUNTS_WORKDAYS and len(call.arguments) > 1:
        return counted_from_1900(call)
    if call.function == "EOMONTH" and len(call.arguments) == 2:
        return FIRST_MONTH_ENDS.format(start=render(call.arguments[0], evaluation_call), months=render(call.arguments[1], evaluation_call))
    if call.function in DAY_ZERO and call.arguments:
        return dated_from_1900(call)
    if call.function in ROUNDING_FUNCTIONS and len(call.arguments) == 2:
        value, digits = (render(argument, evaluation_call) for argument in call.arguments)
        return scaled_rounding(call.function, value, digits)
    if call.function == "TEXT" and len(call.arguments) == 2:
        return rounded_text_call(call)
    if call.function in ARRAY_SIZE_FUNCTIONS and len(call.arguments) == 1 and is_array_expression(call.arguments[0]):
        return array_size_call(call)
    if call.function == "HYPERLINK" and call.arguments:
        return f"({render(call.arguments[-1], evaluation_call)})"
    if call.function in NEEDS_A_RANGE and any(is_one_cell(argument) for argument in call.arguments):
        return with_ranges_of_one_cell(call)
    return None


def with_ranges_of_one_cell(call: Call) -> str:
    # IronCalc 0.8.3 answers #VALUE! for COUNTIF(B1,4), where Excel takes one cell for a range
    arguments = [render(argument, evaluation_call) for argument in call.arguments]
    ranged = [as_a_range(text) if parameter_class(call, position) == REFERENCE else text for position, text in enumerate(arguments)]
    return f"{call.name}({','.join(ranged)})"


def as_a_range(reference: str) -> str:
    return f"{reference}:{reference.rpartition('!')[2]}" if ONE_CELL.search(reference) else reference


def is_one_cell(argument: list) -> bool:
    significant = meaningful(argument)
    return len(significant) == 1 and isinstance(significant[0], Token) and significant[0].subtype == Token.RANGE and ONE_CELL.search(significant[0].value) is not None


def with_numeric_counts(call: Call) -> str:
    # IronCalc 0.8.3 answers #VALUE! for LEFT("Sale","2"), where Excel reads the count as 2
    arguments = [render(argument, evaluation_call) for argument in call.arguments]
    return f"{call.name}({','.join([arguments[0], *(f'0+({argument})' for argument in arguments[1:])])})"


def checked_for_errors(call: Call) -> str:
    # IronCalc 0.8.3 stops at the first value that settles AND or OR and misses an error after it
    arguments = ",".join(render(argument, evaluation_call) for argument in call.arguments)
    return f"_xlfn.LET(_xlpm.internkimsum,SUM({arguments}),IF(ISERROR(_xlpm.internkimsum),_xlpm.internkimsum,{call.name}({arguments})))"


def dated_from_1900(call: Call) -> str:
    # IronCalc 0.8.3 counts days from 1899-12-31 and answers #NUM! for day 0, a blank cell, which Excel shows as 1900-01-00
    value, *others = (render(argument, evaluation_call) for argument in call.arguments)
    later = f"{call.name}({','.join(['_xlpm.internkimday', *others])})"
    return f"_xlfn.LET(_xlpm.internkimday,{value},IF({IN_FIRST_TWO_MONTHS},{DAY_ZERO[call.function].format(kind="".join(f",{other}" for other in others))},{later}))"


def counted_from_1900(call: Call) -> str:
    # a thousand weeks later the days of the week are the same and IronCalc 0.8.3 knows the date; a holiday that is one
    # blank cell is #VALUE! to it
    start, end, *others = (render(argument, evaluation_call) for argument in call.arguments)
    if len(call.arguments) == (4 if call.function.endswith(".INTL") else 3) and ":" not in others[-1]:
        others[-1] = f'IF({others[-1]}="",61,{others[-1]})'
    weekend = [f",{others[0]}"] if call.function.endswith(".INTL") and others else []
    asked = ",".join(["_xlpm.internkimstart", "_xlpm.internkimend", *others])
    if call.function.startswith("WORKDAY"):
        is_early, later = "(_xlpm.internkimstart<61)*(_xlpm.internkimstart>=0)*(_xlpm.internkimend>=0)", f"{call.name}(_xlpm.internkimstart+7000,_xlpm.internkimend{''.join(weekend)})-7000"
    else:
        is_early, later = "(_xlpm.internkimstart<61)*(_xlpm.internkimstart>=0)*(_xlpm.internkimend<61)*(_xlpm.internkimend>=0)", f"{call.name}(_xlpm.internkimstart+7000,_xlpm.internkimend+7000{''.join(weekend)})"
    return f"_xlfn.LET(_xlpm.internkimstart,{start},_xlpm.internkimend,{end},IF({is_early},{later},{call.name}({asked})))"


def is_array_expression(nodes: list) -> bool:
    significant = meaningful(nodes)
    if len(significant) != 1:
        return False
    node = significant[0]
    if isinstance(node, Group):
        return node.opening == "{"
    return isinstance(node, Call) and node.function in ARRAY_RESULT_FUNCTIONS


def array_size_call(call: Call) -> str:
    counted = stored_function_name(ARRAY_SIZE_FUNCTIONS[call.function])
    return f"COUNTA({counted}({render(call.arguments[0], evaluation_call)},1))"


def scaled_rounding(function: str, value: str, digits: str) -> str:
    return SCALED_ROUNDING.format(function=function, value=value, digits=digits)


def rounded_text_call(call: Call) -> str | None:
    number_format = text_literal(call.arguments[1])
    decimals = text_format_decimals(number_format)
    value = render(call.arguments[0], evaluation_call)
    format_argument = render(call.arguments[1], evaluation_call)
    if number_format is not None and DATE_TOKENS.search(QUOTED.sub("", format_sections(number_format)[0])):
        return TO_THE_MILLISECOND.format(function=call.name, value=value, format=format_argument)
    if decimals is None:
        return None
    if len(format_sections(number_format)) > 1:
        return f"{call.name}({scaled_rounding('ROUND', value, str(decimals))},{format_argument})"
    # IronCalc 0.8.3 TEXT drops the minus sign of -1 under a format without decimals
    # (base/src/formatter/format.rs is_negative), so a one-section format is applied to the magnitude
    rounded = scaled_rounding("ROUND", "_xlpm.internkimtext", str(decimals))
    return (
        f"_xlfn.LET(_xlpm.internkimtext,{value},IF(_xlpm.internkimtext<0,"
        f'"-"&{call.name}(-{rounded},{format_argument}),{call.name}({rounded},{format_argument})))'
    )


def is_text_computable(call: Call) -> bool:
    if call.function != "TEXT" or len(call.arguments) != 2:
        return True
    number_format = text_literal(call.arguments[1])
    return number_format is not None and not has_unsupported_format(number_format) and ironcalc_reads_format(number_format)


@lru_cache(maxsize=256)
def ironcalc_reads_format(number_format: str) -> bool:
    import ironcalc

    model = ironcalc.create("probe", "en", "UTC")
    escaped = number_format.replace('"', '""')
    samples = ("1234.5", "46085.75")
    for row, sample in enumerate(samples, 1):
        model.set_user_input(0, row, 1, f'=TEXT({sample},"{escaped}")')
    model.evaluate()
    return all(model.get_cell_type(0, row, 1) == ironcalc.CellType.Text for row in range(1, len(samples) + 1))


def format_sections(number_format: str) -> list[str]:
    return QUOTED.sub("", number_format).split(";")


def has_unsupported_format(number_format: str) -> bool:
    if re.search(r"\[[<>=]", number_format):
        return True
    sections = format_sections(number_format)
    if any("/" in section and "?" in section for section in sections):
        return True
    numeric = [section for section in sections if not DATE_TOKENS.search(section) and section.strip() not in ("", "@") and section.lower() != "general"]
    return len({section_decimals(section) for section in numeric}) > 1


def text_format_decimals(number_format: str | None) -> int | None:
    if number_format is None or has_unsupported_format(number_format):
        return None
    first = format_sections(number_format)[0]
    if DATE_TOKENS.search(first) or first.strip() in ("", "@") or first.lower() == "general" or re.search(r"[eE][+-]", first):
        return None
    return section_decimals(first)


def section_decimals(section: str) -> int:
    decimals = len(re.findall(r"[0#?]", section.split(".", 1)[1])) if "." in section else 0
    scaling = re.search(r"[0#?](,+)(?![0#?,])", section)
    return decimals + 2 * section.count("%") - (3 * len(scaling.group(1)) if scaling else 0)


def criteria_pairs(call: Call) -> list[CriteriaPair]:
    first = FIRST_CRITERIA_RANGE.get(call.function)
    if first is None or len(call.arguments) < first + 2:
        return []
    indexes = [first] if call.function in SINGLE_CRITERIA_FUNCTIONS else range(first, len(call.arguments) - 1, 2)
    return [criteria_pair(call.arguments[index], call.arguments[index + 1]) for index in indexes]


def criteria_pair(range_nodes: list, criteria_nodes: list) -> CriteriaPair:
    return CriteriaPair(render(range_nodes), render(criteria_nodes), text_literal(criteria_nodes))


def is_divergent_criteria(criteria: object) -> bool:
    # IronCalc 0.8.3 matches a "<>text" criterion without wildcards against text cells only; Excel also counts
    # numbers, logical values and blank cells as not equal
    if not isinstance(criteria, str) or not criteria.startswith("<>"):
        return False
    operand = criteria[2:]
    return bool(operand) and "*" not in operand and "?" not in operand and not NUMBER_TEXT.match(operand.strip())


def needs_criteria_probe(pair: CriteriaPair) -> bool:
    if pair.criteria_literal is not None:
        return is_divergent_criteria(pair.criteria_literal)
    return not NUMBER_TEXT.match(pair.criteria_text.strip())


# claimed functions whose errors have not been compared with Excel's; the conformance test holds this list to its cases
NOT_COMPARED = frozenset((
    "ANCHORARRAY AREAS ARRAYTOTEXT ASC BINOM.INV BYCOL BYROW CELL CHOOSECOLS CHOOSEROWS CRITBINOM DROP EXPAND FINDB FORMULATEXT GROWTH HSTACK "
    "IMCOSH IMCOT IMCSC IMCSCH IMLOG10 IMLOG2 IMSEC IMSECH IMSINH IMTAN INFO ISOMITTED LAMBDA LEFTB LENB LINEST LOGEST MAKEARRAY MAP "
    "DAVERAGE DCOUNT DCOUNTA DGET DMAX DMIN DPRODUCT DSTDEV DSTDEVP DSUM DVAR DVARP FILTER MDETERM MIDB MINVERSE MMULT MODE.MULT MUNIT ODDFYIELD ODDLYIELD PERCENTOF RANDARRAY REDUCE REGEXEXTRACT REGEXREPLACE REGEXTEST "
    "REPLACEB RIGHTB SCAN SEARCHB SINGLE SORT SORTBY TAKE TEXTAFTER TEXTBEFORE TEXTSPLIT TOCOL TOROW TRANSPOSE TREND TRIMRANGE "
    "VALUETOTEXT VSTACK WRAPCOLS WRAPROWS"
).split())


def trusts_error(formula: str, error: str, has_unknown_name: bool) -> bool:
    if error == "#NAME?":
        return has_unknown_name
    calls = list(calls_in(parse_formula(formula) or []))
    return not any(error in ERRORS_NOT_TRUSTED.get(call.function, ()) or call.function in NOT_COMPARED for call in calls)
