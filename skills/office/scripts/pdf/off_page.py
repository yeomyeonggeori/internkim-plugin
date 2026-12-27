from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path

import pypdfium2
import pypdfium2.raw as pdfium


TOLERANCE_POINTS = 2
LINE_POINTS = 3
SHOWN_TEXT_LENGTH = 40
SIDES = ("left", "right", "bottom", "top")


@dataclass(frozen=True)
class OffPage:
    page: int
    what: str
    points_past: tuple[tuple[str, int], ...]

    def told(self) -> str:
        past = " and ".join(f"{points} pt past the {side} edge" for side, points in self.points_past)
        return f"{self.what} runs {past}"


def off_page_objects(pdf_path: Path) -> list[OffPage]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return [found for number in range(1, len(document) + 1) for found in page_objects_past_its_edges(document[number - 1], number)]
    finally:
        document.close()


def page_objects_past_its_edges(page, number: int) -> list[OffPage]:
    edges, text_page = page.get_cropbox(), page.get_textpage()
    found = []
    for index in range(pdfium.FPDFPage_CountObjects(page.raw)):
        drawn = pdfium.FPDFPage_GetObject(page.raw, index)
        points = points_past(bounds_of(drawn), edges)
        what = named_object(drawn, text_page) if points else ""
        if what:
            found.append(OffPage(number, what, points))
    return found


def page_texts(page) -> list[tuple[str, tuple[float, ...]]]:
    text_page = page.get_textpage()
    drawn = [pdfium.FPDFPage_GetObject(page.raw, index) for index in range(pdfium.FPDFPage_CountObjects(page.raw))]
    texts = [(shown_text(one, text_page), bounds_of(one)) for one in drawn if pdfium.FPDFPageObj_GetType(one) == pdfium.FPDF_PAGEOBJ_TEXT]
    return [(text, bounds) for text, bounds in texts if text and bounds and bounds[0] < bounds[2] and bounds[1] < bounds[3]]


def bounds_of(drawn) -> tuple[float, ...]:
    box = [ctypes.c_float() for _ in range(4)]
    return tuple(side.value for side in box) if pdfium.FPDFPageObj_GetBounds(drawn, *box) else ()


def points_past(bounds: tuple[float, ...], edges: tuple[float, ...]) -> tuple[tuple[str, int], ...]:
    if not bounds:
        return ()
    (left, bottom, right, top), (page_left, page_bottom, page_right, page_top) = bounds, edges
    past = zip(SIDES, (page_left - left, right - page_right, page_bottom - bottom, top - page_top))
    return tuple((side, round(points)) for side, points in past if points > TOLERANCE_POINTS)


def named_object(drawn, text_page) -> str:
    kind = pdfium.FPDFPageObj_GetType(drawn)
    if kind == pdfium.FPDF_PAGEOBJ_TEXT:
        text = shown_text(drawn, text_page)
        return f'the text "{text[:SHOWN_TEXT_LENGTH]}"' if text else ""
    if kind == pdfium.FPDF_PAGEOBJ_PATH and is_line(bounds_of(drawn)):
        return "a line"
    return ""


def shown_text(drawn, text_page) -> str:
    return " ".join(text_of(drawn, text_page).split())


def text_of(drawn, text_page) -> str:
    length = pdfium.FPDFTextObj_GetText(drawn, text_page.raw, None, 0)
    buffer = ctypes.create_string_buffer(length)
    pdfium.FPDFTextObj_GetText(drawn, text_page.raw, ctypes.cast(buffer, ctypes.POINTER(pdfium.FPDF_WCHAR)), length)
    return buffer.raw.decode("utf-16-le", errors="ignore").rstrip("\0")


def is_line(bounds: tuple[float, ...]) -> bool:
    left, bottom, right, top = bounds
    return min(right - left, top - bottom) <= LINE_POINTS
