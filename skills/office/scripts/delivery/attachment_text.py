from __future__ import annotations

from pathlib import Path
import tempfile

from core.office_commands import find_conversion, normalized_extension
from core.office_inputs import read_text_input
from core.office_result import OfficeFailure
from delivery.data_tables import DataTable, parsed_table
from delivery.file_units import read_units
from delivery.nested_office import nested_result
from host.task_context import Attachment


PLAIN_TEXT_EXTENSIONS = ("txt", "md", "csv", "tsv", "json")
TEXT_TARGETS = ("md", "csv")
SLIDE_EXTENSIONS = ("pptx",)
DELIMITERS = {"csv": ",", "tsv": "\t"}


def attachment_text(attachment: Attachment) -> str:
    if attachment.text.strip():
        return attachment.text
    path = Path(attachment.path)
    if not attachment.path or not path.is_file():
        return ""
    extension = normalized_extension(path.suffix)
    if extension in PLAIN_TEXT_EXTENSIONS:
        return plain_text(path)
    if extension in SLIDE_EXTENSIONS:
        return slide_text(path)
    target = next((target for target in TEXT_TARGETS if find_conversion(extension, target)), None)
    return converted_text(path, target) if target else ""


def attachment_tables(attachment: Attachment) -> tuple[DataTable, ...]:
    path = Path(attachment.path or attachment.name)
    extension = normalized_extension(path.suffix)
    if extension in DELIMITERS:
        return listed_tables([(attachment.name, attachment_text(attachment))], DELIMITERS[extension])
    if not path.is_file() or not find_conversion(extension, "csv"):
        return ()
    with tempfile.TemporaryDirectory() as directory:
        return listed_tables([(file.stem, file.read_text(encoding="utf-8-sig")) for file in converted_files(path, "csv", directory)], DELIMITERS["csv"])


def listed_tables(named_texts: list[tuple[str, str]], delimiter: str) -> tuple[DataTable, ...]:
    return tuple(table for name, text in named_texts if (table := parsed_table(name, text, delimiter)))


def plain_text(path: Path) -> str:
    try:
        return read_text_input(str(path))
    except OfficeFailure:
        return ""


def slide_text(path: Path) -> str:
    return "\n".join(f"{claim.at}: {claim.text}" for claim in read_units(path).claims)


def converted_text(path: Path, target: str) -> str:
    with tempfile.TemporaryDirectory() as directory:
        files = converted_files(path, target, directory)
        return "\n\n".join(labelled_text(file, len(files) > 1) for file in files)


def converted_files(path: Path, target: str, directory: str) -> list[Path]:
    result = nested_result("convert", str(path), str(Path(directory) / f"{path.stem}.{target}"))
    if result.get("status") == "error":
        return []
    return [Path(file) for file in (result.get("details") or {}).get("files") or () if Path(file).is_file()]


def labelled_text(file: Path, is_one_of_several: bool) -> str:
    text = file.read_text(encoding="utf-8-sig").strip()
    return f"{file.stem}:\n{text}" if is_one_of_several else text
