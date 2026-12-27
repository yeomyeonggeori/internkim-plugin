from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from delivery.nested_office import nested_result


PDF_EXTENSION = ".pdf"
PAGES_MAXIMUM = 60


class NotDrawn(Exception):
    pass


@dataclass(frozen=True)
class DrawnPage:
    number: int
    image: Path

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.image.read_bytes()).hexdigest()


@dataclass(frozen=True)
class DrawnFile:
    pdf: Path
    pages: tuple[DrawnPage, ...]


def drawn_file(file_path: Path, directory: Path) -> DrawnFile:
    is_pdf = file_path.suffix.lower() == PDF_EXTENSION
    result = nested_result("render", str(file_path), "--output-directory", str(directory), *(["--pages", f"1-{page_count(file_path)}"] if is_pdf else []))
    details = result.get("details") or {}
    images = [Path(page["path"] if isinstance(page, dict) else page) for page in details.get("pages") or ()]
    if not images:
        raise NotDrawn(f"{file_path.name} could not be drawn: {result.get('summary') or 'office render gave no pages'}")
    pdf_path = file_path if is_pdf else Path(details["pdf"])
    return DrawnFile(pdf_path, tuple(DrawnPage(number, image) for number, image in enumerate(images[:PAGES_MAXIMUM], start=1)))


def page_count(pdf_path: Path) -> int:
    import pypdfium2

    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return min(len(document), PAGES_MAXIMUM)
    finally:
        document.close()
