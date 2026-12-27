from __future__ import annotations

from pathlib import Path
import shutil

from delivery.drawn_file import DrawnFile, DrawnPage
from delivery.page_findings import WORSE, Finding
from delivery.review_images import ground_lightness


KEPT_PDF = "drawn.pdf"
KEPT_PAGES = "page-*.png"
SHARED_TEXT_MINIMUM = 0.5


def kept_drawing(drawn: DrawnFile, directory: Path) -> None:
    shutil.copyfile(drawn.pdf, directory / KEPT_PDF)
    for page in drawn.pages:
        shutil.copyfile(page.image, directory / KEPT_PAGES.replace("*", f"{page.number:03d}"))


def earlier_drawing(directory: Path) -> DrawnFile | None:
    images = sorted(directory.glob(KEPT_PAGES))
    return DrawnFile(directory / KEPT_PDF, tuple(DrawnPage(number, image) for number, image in enumerate(images, start=1))) if images else None


def counterparts(earlier: DrawnFile, drawn: DrawnFile) -> dict[int, DrawnPage]:
    if len(earlier.pages) == len(drawn.pages):
        return {page.number: before for before, page in zip(earlier.pages, drawn.pages)}
    before_letters = {page: letters_on(earlier, page) for page in earlier.pages}
    found = {page.number: nearest_page(letters_on(drawn, page), before_letters) for page in drawn.pages}
    return {number: before for number, before in found.items() if before}


def nearest_page(letters: set[str], before_letters: dict[DrawnPage, set[str]]) -> DrawnPage | None:
    nearest = max(before_letters, key=lambda page: len(letters & before_letters[page]))
    return nearest if len(letters & before_letters[nearest]) > SHARED_TEXT_MINIMUM * max(len(letters), len(before_letters[nearest])) else None


def letters_on(drawn: DrawnFile, page: DrawnPage) -> set[str]:
    from pdf.set_texts import set_texts

    return {text.letters for text in set_texts(drawn.pdf, page.number)}


def sizes_overturned(earlier: DrawnFile, before: DrawnPage, drawn: DrawnFile, page: DrawnPage) -> list[Finding]:
    from pdf.set_texts import set_texts
    from pdf.size_order import overtaken_texts

    overtaken = overtaken_texts(set_texts(earlier.pdf, before.number), set_texts(drawn.pdf, page.number), ground_lightness(page.image))
    return [Finding(WORSE, f"worse than before the correction: {found.told()}", found.place) for found in overtaken]
