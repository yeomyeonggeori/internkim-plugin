from __future__ import annotations

from collections.abc import Iterator
import datetime
import re

from lxml import etree
from openpyxl.utils.datetime import to_excel

from sheet.preview.charts import category_levels, reference_values
from sheet.workbook.access import open_workbook
from sheet.workbook.package import Package, read_package, write_package


CHART_NAMESPACE = "http://schemas.openxmlformats.org/drawingml/2006/chart"
CHART_PART_START = "xl/charts/chart"
CELL_RANGE = re.compile(r"(?:.*!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?")


def chart_tag(name: str) -> str:
    return f"{{{CHART_NAMESPACE}}}{name}"


def store_chart_values(path: str) -> None:
    package = read_package(path)
    charts = dict(chart_roots(package))
    if not charts:
        return
    workbook = open_workbook(path, data_only=True)
    for part, root in charts.items():
        for reference in list(cell_references(root)):
            store_reference_values(reference, workbook)
        for reference in root.iter(chart_tag("multiLvlStrRef")):
            store_levels(reference, workbook)
        package.set_xml(part, root)
    write_package(package, path)


def chart_roots(package: Package) -> Iterator[tuple[str, object]]:
    return ((part, package.xml(part)) for part in package.entries if part.startswith(CHART_PART_START) and part.endswith(".xml"))


def cell_references(root) -> Iterator:
    return (reference for kind in ("numRef", "strRef") for reference in root.iter(chart_tag(kind)) if CELL_RANGE.fullmatch(reference.findtext(chart_tag("f")) or ""))


def store_reference_values(reference, workbook) -> None:
    values = [stored_number(value) for value in reference_values(reference.findtext(chart_tag("f")), workbook)]
    holds_text = reference.tag == chart_tag("strRef") or reference.getparent().tag == chart_tag("cat") and any(isinstance(value, str) for value in values)
    earlier = [cache for kind in ("numCache", "strCache") for cache in reference.findall(chart_tag(kind))]
    cache = etree.Element(chart_tag("strCache" if holds_text else "numCache"))
    cache.extend([] if holds_text else [shown_as for cache_before in earlier for shown_as in cache_before.findall(chart_tag("formatCode"))])
    etree.SubElement(cache, chart_tag("ptCount")).set("val", str(len(values)))
    for index, value in enumerate(values):
        if value is not None and (holds_text or not isinstance(value, str)):
            point = etree.SubElement(cache, chart_tag("pt"), idx=str(index))
            etree.SubElement(point, chart_tag("v")).text = str(value)
    for cache_before in earlier:
        reference.remove(cache_before)
    reference.tag = chart_tag("strRef" if holds_text else "numRef")
    reference.find(chart_tag("f")).addnext(cache)


def store_levels(reference, workbook) -> None:
    formula = reference.find(chart_tag("f"))
    levels = category_levels(formula.text, workbook)
    for earlier in reference.findall(chart_tag("multiLvlStrCache")):
        reference.remove(earlier)
    cache = etree.Element(chart_tag("multiLvlStrCache"))
    etree.SubElement(cache, chart_tag("ptCount")).set("val", str(len(levels[0])))
    for values in reversed(levels):
        level = etree.SubElement(cache, chart_tag("lvl"))
        for index, value in enumerate(values):
            if value is not None:
                etree.SubElement(etree.SubElement(level, chart_tag("pt"), idx=str(index)), chart_tag("v")).text = str(value)
    formula.addnext(cache)


def stored_number(value: object) -> object:
    return to_excel(value) if isinstance(value, (datetime.date, datetime.datetime)) else value
