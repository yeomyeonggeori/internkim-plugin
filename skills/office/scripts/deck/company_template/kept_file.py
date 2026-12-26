from __future__ import annotations

from pathlib import Path
import zipfile

from core.office_result import ERROR, IssueKind, OfficeFailure


TEMPLATE_FILE_NAME = "template.pptx"
CONTENT_TYPES = "[Content_Types].xml"
TEMPLATE_CONTENT_TYPE = b"application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
PRESENTATION_CONTENT_TYPE = b"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"

TEMPLATE_UNREADABLE = IssueKind("TEMPLATE_UNREADABLE", ERROR, "the template is not a PowerPoint file the skill can open", "give the path of a .pptx or .potx file; an older .ppt has to be saved as .pptx first")


def kept_template(directory: Path) -> Path | None:
    path = directory / TEMPLATE_FILE_NAME
    return path if path.is_file() else None


def keep_template(given: str | None, directory: Path) -> None:
    if given is None:
        return
    source, kept = Path(given).expanduser().resolve(), directory / TEMPLATE_FILE_NAME
    if not is_presentation(source):
        raise OfficeFailure(TEMPLATE_UNREADABLE.issue(f"{given} is not a .pptx or .potx file", given))
    if source != kept.resolve():
        copy_as_presentation(source, kept)


def is_presentation(source: Path) -> bool:
    if not zipfile.is_zipfile(source):
        return False
    with zipfile.ZipFile(source) as package:
        described = package.read(CONTENT_TYPES) if CONTENT_TYPES in package.namelist() else b""
    return TEMPLATE_CONTENT_TYPE in described or PRESENTATION_CONTENT_TYPE in described


def copy_as_presentation(source: Path, kept: Path) -> None:
    with zipfile.ZipFile(source) as package, zipfile.ZipFile(kept, "w", zipfile.ZIP_DEFLATED) as copy:
        for entry in package.infolist():
            content = package.read(entry)
            copy.writestr(entry.filename, content.replace(TEMPLATE_CONTENT_TYPE, PRESENTATION_CONTENT_TYPE) if entry.filename == CONTENT_TYPES else content)
