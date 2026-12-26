from __future__ import annotations

import pathlib

from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from core.units import pixels_to_points


def cut_to_page_sizes(pdf_path: pathlib.Path, page_sizes: list[tuple[float, float]]) -> None:
    writer = PdfWriter(clone_from=PdfReader(pdf_path))
    for page, (width, height) in zip(writer.pages, page_sizes, strict=True):
        page.mediabox = RectangleObject((0, 0, pixels_to_points(width), pixels_to_points(height)))
    writer.write(pdf_path)
