from __future__ import annotations

from pathlib import Path

from core.office_inputs import read_text_input
from core.office_result import read_json_file
from core.source_snapshot import CLAIMS_DIGEST_KEY, file_digest, read_source
from delivery.block_units import units_of_blocks
from delivery.file_units import html_units, read_units
from delivery.units import Units, text_units
from host.task_context import TaskContext


SNAPSHOT_ROUTES = ("merge schema", "create xlsx", "create slides")
TEMPLATE_ROUTES = ("merge docx", "merge xlsx", "merge pptx")
FORM_NAME_FIELD = "form"


def written_units(route: str, arguments: list[str], file_path: Path, texts_before: tuple[str, ...], context: TaskContext) -> Units:
    if route in SNAPSHOT_ROUTES:
        return units_in(read_source(file_path))
    if route.startswith("apply ") or route in TEMPLATE_ROUTES:
        return read_units(file_path).without(texts_before)
    if route == "convert":
        return units_of(Path(arguments[0]).expanduser(), context)
    reader = SOURCE_READERS.get(route)
    return reader(Path(arguments[1]).expanduser()) if reader else Units()


def carried_units(route: str, file_path: Path, snapshot: dict) -> Units:
    earlier = units_in(snapshot)
    return earlier.with_texts(read_units(file_path).texts) if route.startswith("apply ") and earlier.claims else Units()


def units_in(snapshot: dict) -> Units:
    return Units.of(snapshot.get("claims") or (), snapshot.get("claimTables") or ())


def units_of(file_path: Path, context: TaskContext) -> Units:
    if context.is_attached(file_path):
        return Units()
    snapshot = read_source(file_path)
    return units_in(snapshot) if snapshot.get(CLAIMS_DIGEST_KEY) == file_digest(file_path) else read_units(file_path)


def markdown_units(source: Path) -> Units:
    from doc.blocks.markdown import parse_markdown

    return units_of_blocks(parse_markdown(read_text_input(str(source))))


def docx_specification_units(source: Path) -> Units:
    from doc.create_docx import specification_blocks

    return units_of_blocks(specification_blocks(read_json_file(str(source))))


def pdf_specification_units(source: Path) -> Units:
    from pdf.create_pdf import specification_blocks

    return units_of_blocks(specification_blocks(read_json_file(str(source))))


def form_units(values_path: Path) -> Units:
    values = read_json_file(str(values_path))
    return Units.joined(value_units(value, name, name) for name, value in values.items() if name != FORM_NAME_FIELD)


def value_units(value: object, path: str, at: str) -> Units:
    if isinstance(value, dict):
        return Units.joined(value_units(part, f"{path}.{name}", f"{at}.{name}") for name, part in value.items())
    if isinstance(value, list):
        return Units.joined(value_units(part, f"{path}[{index}]", at) for index, part in enumerate(value))
    return Units() if value is None or isinstance(value, bool) else text_units(str(value), path, at)


SOURCE_READERS = {
    "create md": markdown_units,
    "create docx": docx_specification_units,
    "create pdf": pdf_specification_units,
    "create page": html_units,
    "merge form": form_units,
}
