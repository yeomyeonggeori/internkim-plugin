from __future__ import annotations


SUMMED = "sum"
AVERAGED = "average"
COUNTED = "count"
COMBINED_BY = {
    SUMMED: ("SUM", "SUMIFS"),
    AVERAGED: ("AVERAGE", "AVERAGEIFS"),
    "minimum": ("MIN", "_xlfn.MINIFS"),
    "maximum": ("MAX", "_xlfn.MAXIFS"),
}
COMBINATIONS = (*COMBINED_BY, COUNTED)
PARTIAL_MARK = "*"
PERIOD = "period"
EXTREMES = {"lowest": "MIN", "highest": "MAX"}
FIRST = "first"
NOTICE = "notice"
PROBLEM = "problem"
MEANINGS = (NOTICE, PROBLEM)
CHART_OPERATIONS = {
    "line": {"type": "line"},
    "column": {"type": "bar"},
    "stacked": {"type": "bar", "stacked": "normal"},
    "bar": {"type": "bar", "horizontal": True},
    "pie": {"type": "pie"},
}
