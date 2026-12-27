from __future__ import annotations

import ctypes
from dataclasses import dataclass, replace
import math
from pathlib import Path

import pypdfium2
import pypdfium2.raw as pdfium

from pdf.off_page import bounds_of, shown_text
from pdf.place import Place


RED_SHARE, GREEN_SHARE, BLUE_SHARE = 0.299, 0.587, 0.114
JOINED_GAP, SPACE_GAP = 0.4, 0.12


@dataclass(frozen=True)
class SetText:
    text: str
    place: Place
    size: float
    lightness: float
    em: float

    @property
    def letters(self) -> str:
        return "".join(self.text.split())

    def goes_on_with(self, following: "SetText") -> bool:
        is_same_line = abs(self.place.bottom + self.place.top - following.place.bottom - following.place.top) < max(self.place.height, following.place.height)
        is_same_face = (self.size, self.lightness) == (following.size, following.lightness)
        return is_same_line and is_same_face and abs(following.place.left - self.place.right) <= JOINED_GAP * self.em

    def joined_to(self, following: "SetText") -> "SetText":
        space = " " if following.place.left - self.place.right > SPACE_GAP * self.em else ""
        here, there = self.place, following.place
        return replace(self, text=self.text + space + following.text, place=Place(min(here.left, there.left), min(here.top, there.top), max(here.right, there.right), max(here.bottom, there.bottom)))


def set_texts(pdf_path: Path, number: int) -> list[SetText]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return texts_set_on(document[number - 1])
    finally:
        document.close()


def texts_set_on(page) -> list[SetText]:
    text_page, edges = page.get_textpage(), page.get_cropbox()
    drawn = [pdfium.FPDFPage_GetObject(page.raw, index) for index in range(pdfium.FPDFPage_CountObjects(page.raw))]
    texts = [(one, shown_text(one, text_page), bounds_of(one)) for one in drawn if pdfium.FPDFPageObj_GetType(one) == pdfium.FPDF_PAGEOBJ_TEXT]
    page_width = edges[2] - edges[0]
    return joined_lines([SetText(text, place_on(edges, bounds), size_of(one), lightness_of(one), size_of(one) / page_width) for one, text, bounds in texts if text and bounds])


def joined_lines(texts: list[SetText]) -> list[SetText]:
    lines = []
    for text in texts:
        if lines and lines[-1].goes_on_with(text):
            lines[-1] = lines[-1].joined_to(text)
        else:
            lines.append(text)
    return lines


def place_on(edges: tuple[float, ...], bounds: tuple[float, ...]) -> Place:
    (page_left, page_bottom, page_right, page_top), (left, bottom, right, top) = edges, bounds
    width, height = page_right - page_left, page_top - page_bottom
    return Place((left - page_left) / width, (page_top - top) / height, (right - page_left) / width, (page_top - bottom) / height)


def size_of(drawn) -> float:
    size, matrix = ctypes.c_float(), pdfium.FS_MATRIX()
    pdfium.FPDFTextObj_GetFontSize(drawn, size)
    pdfium.FPDFPageObj_GetMatrix(drawn, matrix)
    return round(size.value * math.hypot(matrix.c, matrix.d), 1)


def lightness_of(drawn) -> float:
    red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
    pdfium.FPDFPageObj_GetFillColor(drawn, red, green, blue, alpha)
    return (RED_SHARE * red.value + GREEN_SHARE * green.value + BLUE_SHARE * blue.value) / 255
