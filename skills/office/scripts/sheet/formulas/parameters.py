from __future__ import annotations

from sheet.formulas.tree import Call


# Token classes of function parameters, [MS-XLS] 2.2.2.1 and the OpenOffice "Excel File Format" 3.2: a value
# parameter takes one cell of a range, a reference parameter takes the range, an array parameter takes every
# value of an expression over ranges. "*" repeats the last class or the group in brackets.
VALUE, REFERENCE, ARRAY = "V", "R", "A"
AGGREGATES = (
    "SUM AVERAGE AVERAGEA COUNT COUNTA MAX MAXA MIN MINA PRODUCT SUMSQ STDEV STDEV.P STDEV.S STDEVA STDEVP STDEVPA "
    "VAR VAR.P VAR.S VARA VARP VARPA AVEDEV DEVSQ GEOMEAN HARMEAN KURT SKEW SKEW.P MEDIAN MODE MODE.MULT MODE.SNGL "
    "AND OR XOR CONCAT GCD LCM MULTINOMIAL IMSUM IMPRODUCT HSTACK VSTACK LET LAMBDA MAP"
)
PARAMETERS = {
    **dict.fromkeys(AGGREGATES.split(), "R*"),
    **dict.fromkeys("COUNTBLANK ROWS COLUMNS ROW COLUMN AREAS ISREF TYPE SHEET SHEETS ISFORMULA FORMULATEXT T N SINGLE ANCHORARRAY".split(), "R*"),
    **dict.fromkeys("SUMX2MY2 SUMX2PY2 SUMXMY2 CORREL PEARSON RSQ SLOPE INTERCEPT STEYX COVAR COVARIANCE.P COVARIANCE.S F.TEST FTEST CHISQ.TEST CHITEST FREQUENCY MMULT MINVERSE MDETERM TRANSPOSE SUMPRODUCT PERCENTOF".split(), "A*"),
    **dict.fromkeys("LARGE SMALL PERCENTILE PERCENTILE.EXC PERCENTILE.INC QUARTILE QUARTILE.EXC QUARTILE.INC TRIMMEAN PERCENTRANK PERCENTRANK.EXC PERCENTRANK.INC IRR MIRR".split(), "RV*"),
    **dict.fromkeys("LINEST LOGEST PROB T.TEST TTEST".split(), "AAV*"),
    **dict.fromkeys("TREND GROWTH".split(), "AAAV"),
    **dict.fromkeys("Z.TEST ZTEST".split(), "AV*"),
    **dict.fromkeys("FORECAST FORECAST.LINEAR XNPV".split(), "VAA"),
    **dict.fromkeys("RANK RANK.AVG RANK.EQ MATCH".split(), "VRV"),
    **dict.fromkeys("VLOOKUP HLOOKUP".split(), "VRV*"),
    **dict.fromkeys("DAVERAGE DCOUNT DCOUNTA DGET DMAX DMIN DPRODUCT DSTDEV DSTDEVP DSUM DVAR DVARP".split(), "RVR"),
    **dict.fromkeys("SUMIF AVERAGEIF".split(), "RVR"),
    **dict.fromkeys("SUMIFS AVERAGEIFS MAXIFS MINIFS".split(), "R(RV)*"),
    **dict.fromkeys("NPV SUBTOTAL CHOOSE FVSCHEDULE CELL".split(), "VR*"),
    **dict.fromkeys("WORKDAY NETWORKDAYS".split(), "VVR"),
    **dict.fromkeys("WORKDAY.INTL NETWORKDAYS.INTL SERIESSUM".split(), "VVVR"),
    **dict.fromkeys("SORT UNIQUE TAKE DROP EXPAND CHOOSECOLS CHOOSEROWS TOCOL TOROW WRAPCOLS WRAPROWS TRIMRANGE ARRAYTOTEXT BYROW BYCOL".split(), "AV*"),
    **dict.fromkeys("REDUCE SCAN".split(), "VAV"),
    "COUNTIF": "RV",
    "COUNTIFS": "(RV)*",
    "XIRR": "AAV",
    "LOOKUP": "VAA",
    "XLOOKUP": "VAAV*",
    "XMATCH": "VAV*",
    "INDEX": "AV*",
    "OFFSET": "RV*",
    "IF": "VRR",
    "TEXTJOIN": "VVR*",
    "FILTER": "AAV",
    "SORTBY": "A(AV)*",
}


def parameter_class(call: Call, position: int) -> str:
    fixed, repeated = split_classes(PARAMETERS.get(call.function, "V*"))
    if position < len(fixed):
        return fixed[position]
    return repeated[(position - len(fixed)) % len(repeated)] if repeated else fixed[-1]


def split_classes(classes: str) -> tuple[str, str]:
    if not classes.endswith("*"):
        return classes, ""
    if classes.endswith(")*"):
        fixed, _, repeated = classes[:-2].partition("(")
        return fixed, repeated
    return classes[:-2], classes[-2]
