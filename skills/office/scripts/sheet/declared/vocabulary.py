from __future__ import annotations


SUMMED = "sum"
AVERAGED = "average"
COUNTED = "count"
STATED = "stated"
COMBINED_BY = {
    SUMMED: ("SUM", "SUMIFS"),
    AVERAGED: ("AVERAGE", "AVERAGEIFS"),
    "minimum": ("MIN", "_xlfn.MINIFS"),
    "maximum": ("MAX", "_xlfn.MAXIFS"),
}
COMBINATIONS = (*COMBINED_BY, COUNTED)
ADDS_UP = "adds up"
RATIO = "ratio"
STANDS_ALONE = "stands alone"
FIXED = "fixed"
EXTREMES = {"lowest": ("MIN", min), "highest": ("MAX", max)}
PARTIAL_MARK = "*"
PERIOD = "period"
MOMENT_TYPES = ("date", "time")
CELLS = "cells"
LATEST = "latest"
LONGEST = "longest"
FOLLOWS = "follows"
MOST_PER_WEEK = "mostPerWeek"
PLACE_FROM = {"highest": "placeFromHighest", "lowest": "placeFromLowest"}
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
