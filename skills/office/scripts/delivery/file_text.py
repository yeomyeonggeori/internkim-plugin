from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from delivery.claim_kinds import Claim, is_statement
from schemas.claims import PLACE_SEPARATOR, cell_place, sentences
from schemas.typed_values import BLANK

OFFICE_ENTRY = Path(__file__).resolve().parents[1] / "office"
REMAKE_VARIABLE = "OFFICE_IS_REMAKE"
READ_LIMIT = "100000"
PIECE_MARK = "#"
FIELD_SEPARATORS = (":", "：")
FIELD_LABEL_LIMIT = 12
PAGE_PARTS = ("header", "footer")
CHART_PATHS = "docx/chart/"
SHEET_PATHS = "xlsx/"


def text_claims(file_path: Path) -> list[Claim]:
    reader = READERS.get(file_path.suffix.lower())
    return reader(file_path) if reader else []


def edit_in_place(file_path: Path, blanked: list[Claim], replaced: list[Claim]) -> bool:
    editor = EDITORS.get(file_path.suffix.lower())
    if editor is None:
        return False
    operations = editor(file_path, {claim.path: "" for claim in blanked} | {claim.path: claim.text for claim in replaced})
    return not operations or office_apply(file_path, operations)


def can_be_edited(file_path: Path) -> bool:
    return file_path.suffix.lower() in EDITORS


def can_be_reworded(claim: Claim) -> bool:
    if claim.path.startswith(SHEET_PATHS):
        return is_statement(claim.text)
    return not claim.path.startswith(CHART_PATHS)


def office(*words: str) -> dict:
    environment = {**os.environ, REMAKE_VARIABLE: "1"}
    completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), *words], capture_output=True, text=True, env=environment)
    return json.loads(completed.stdout or "{}")


def office_apply(file_path: Path, operations: list[dict]) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
        json.dump(operations, handle, ensure_ascii=False)
    try:
        return office("apply", str(file_path), handle.name, "--mode", "best-effort").get("status") != "error"
    finally:
        os.unlink(handle.name)


def pieces_of(text: str, path: str, at: str) -> list[Claim]:
    pieces = sentences(text)
    if len(pieces) <= 1:
        return [Claim(path=path, text=text.strip(), at=at)] if text.strip() else []
    return [Claim(path=f"{path}{PIECE_MARK}{index}", text=piece, at=at) for index, piece in enumerate(pieces)]


def changed_text(text: str, changes: dict[str, str], path: str) -> str:
    if path in changes:
        return changes[path]
    pieces = (changes.get(f"{path}{PIECE_MARK}{index}", piece) for index, piece in enumerate(sentences(text)))
    return " ".join(piece for piece in pieces if piece)


def field_label(text: str) -> str:
    for separator in FIELD_SEPARATORS:
        label, found, value = text.partition(separator)
        if found and value.strip() and 0 < len(label.strip()) <= FIELD_LABEL_LIMIT and "\n" not in label:
            return label.strip()
    return ""


def emptied_line(text: str) -> str:
    label = field_label(text)
    return f"{label}: {BLANK}" if label else ""


def cell_claims(rows: list, path: str, at: str) -> list[Claim]:
    return [claim for row_index, row in enumerate(rows) for column_index, cell in enumerate(row) if cell not in (None, "")
            for claim in pieces_of(str(cell), f"{path}/{row_index}/{column_index}", PLACE_SEPARATOR.join((at, *place_in_table(rows, row_index, column_index))))]


def place_in_table(rows: list, row_index: int, column_index: int) -> tuple:
    if row_index == 0:
        return ()
    header = rows[0][column_index] if column_index < len(rows[0]) else ""
    return cell_place(rows[row_index], column_index, {"name": header})


def changed_cells(rows: list, changes: dict[str, str], path: str) -> list[tuple[int, int, str]]:
    after = [[changed_text(str(cell or ""), changes, f"{path}/{row}/{column}") for column, cell in enumerate(cells)] for row, cells in enumerate(rows)]
    return [(row, column, after[row][column] or ("" if has_other_values(after, column) else BLANK))
            for row, cells in enumerate(rows) for column in range(len(cells)) if touches(changes, f"{path}/{row}/{column}")]


def has_other_values(rows: list[list[str]], column: int) -> bool:
    return any(column < len(row) and row[column].strip() for row in rows[1:])


def read_docx(file_path: Path) -> dict:
    return office("read", str(file_path), "--limit", READ_LIMIT).get("details", {})


def docx_claims(file_path: Path) -> list[Claim]:
    details = read_docx(file_path)
    claims, at = [], ""
    for block in details.get("blocks", []):
        if block.get("kind") == "heading":
            at = block.get("text") or at
        if block.get("kind") == "table":
            claims += cell_claims(block.get("cells") or [], f"docx/{block['index']}", at or "table")
        elif block.get("text"):
            claims += pieces_of(block["text"], f"docx/{block['index']}", at or block["text"])
    for section in owned_page_parts(details):
        claims += pieces_of(section["text"], section["path"], section["part"])
    for chart in details.get("charts") or []:
        claims += [Claim(path=f"{chart_path(chart)}/{index}", text=value, at=chart.get("title") or "chart") for index, value in enumerate(chart_values(chart))]
    return claims


def owned_page_parts(details: dict) -> list[dict]:
    parts = []
    for section in details.get("sections") or []:
        for part in PAGE_PARTS:
            is_own = section["index"] == 0 or not section.get(f"{part}LinkedToPrevious")
            if is_own and section.get(part):
                parts.append({"part": part, "section": section["index"], "text": section[part], "path": f"docx/{part}/{section['index']}"})
    return parts


def chart_path(chart: dict) -> str:
    return f"{CHART_PATHS}{chart['chart']}"


def chart_values(chart: dict) -> list[str]:
    categories = chart.get("categories") or []
    return [" ".join(str(part) for part in (category, series.get("name"), value) if part not in (None, "")) for series in chart.get("series") or [] for category, value in zip(categories, series.get("values") or [])]


def docx_operations(file_path: Path, changes: dict[str, str]) -> list[dict]:
    details = read_docx(file_path)
    operations = body_operations(details.get("blocks", []), changes)
    operations += [{"op": f"set_{part['part']}", "section": part["section"], "text": changed_text(part["text"], changes, part["path"])} for part in owned_page_parts(details) if touches(changes, part["path"])]
    operations += [{"op": "delete_chart", "chart": chart["chart"]} for chart in details.get("charts") or [] if touches(changes, chart_path(chart))]
    return operations


def body_operations(blocks: list[dict], changes: dict[str, str]) -> list[dict]:
    operations, texts = [], {}
    for block in blocks:
        path = f"docx/{block['index']}"
        if block.get("kind") == "table":
            operations += [{"op": "set_cell", "block": block["index"], "row": row, "column": column, "text": text} for row, column, text in changed_cells(block.get("cells") or [], changes, path)]
        elif block.get("text") and touches(changes, path):
            texts[block["index"]] = changed_text(block["text"], changes, path) or ("" if block.get("kind") == "heading" else emptied_line(block["text"]))
    for slot in fill_slots(blocks, texts):
        texts[slot] = BLANK
    operations += [{"op": "set_text", "block": index, "text": text} for index, text in texts.items() if text]
    operations += [{"op": "delete_block", "block": index} for index, text in texts.items() if not text]
    return operations


def fill_slots(blocks: list[dict], texts: dict[int, str]) -> list[int]:
    slots = []
    for heading, body in sections_of(blocks):
        if texts.get(heading["index"], heading.get("text")) and body and all(texts.get(block["index"], block.get("text") or "x") == "" for block in body if is_text_block(block)) and any(block["index"] in texts for block in body):
            slots.append(next(block["index"] for block in body if block["index"] in texts))
    return slots


def sections_of(blocks: list[dict]) -> list[tuple[dict, list[dict]]]:
    sections = []
    for block in blocks:
        if block.get("kind") == "heading":
            sections.append((block, []))
        elif sections and block.get("kind") != "table":
            sections[-1][1].append(block)
        elif sections:
            sections[-1][1].append(block | {"isTable": True})
    return [(heading, body) for heading, body in sections if not any(block.get("isTable") for block in body)]


def is_text_block(block: dict) -> bool:
    return bool(block.get("text"))


def touches(changes: dict[str, str], path: str) -> bool:
    return path in changes or any(item.startswith(path + PIECE_MARK) or item.startswith(path + "/") for item in changes)


def pptx_shapes(file_path: Path):
    for slide in office("read", str(file_path)).get("details", {}).get("slides", []):
        yield from flattened(slide["slide"], slide.get("shapes") or [])


def flattened(slide: int, shapes: list):
    for shape in shapes:
        yield slide, shape
        yield from flattened(slide, shape.get("shapes") or [])


def pptx_claims(file_path: Path) -> list[Claim]:
    claims = []
    for slide, shape in pptx_shapes(file_path):
        path, at = f"pptx/{slide}/{shape['index']}", f"slide {slide}"
        claims += cell_claims(shape.get("rows") or [], path, at) + (pieces_of(shape["text"], path, at) if shape.get("text") else [])
    return claims


def pptx_operations(file_path: Path, changes: dict[str, str]) -> list[dict]:
    operations = []
    for slide, shape in pptx_shapes(file_path):
        path = f"pptx/{slide}/{shape['index']}"
        operations += [{"op": "set_table_cell", "slide": slide, "shape": str(shape["index"]), "row": row, "column": column, "text": text} for row, column, text in changed_cells(shape.get("rows") or [], changes, path)]
        if shape.get("text") and touches(changes, path):
            text = changed_text(shape["text"], changes, path) or emptied_line(shape["text"])
            operations.append({"op": "set_text", "slide": slide, "shape": str(shape["index"]), "text": text} if text else {"op": "delete_shape", "slide": slide, "shape": str(shape["index"])})
    return operations


def xlsx_cells(file_path: Path):
    for sheet in office("read", str(file_path)).get("details", {}).get("sheets", []):
        for kind in ("text", "number"):
            for cell in office("read", str(file_path), "--sheet", sheet["name"], "--where", kind, "--limit", READ_LIMIT).get("details", {}).get("range", {}).get("cells", []):
                if not cell.get("formula"):
                    yield sheet["name"], cell


def xlsx_claims(file_path: Path) -> list[Claim]:
    return [Claim(path=f"xlsx/{sheet}/{cell['cell']}", text=str(cell["value"]), at=f"{sheet} {cell['cell']}") for sheet, cell in xlsx_cells(file_path)]


def xlsx_operations(file_path: Path, changes: dict[str, str]) -> list[dict]:
    places = {path: path.split("/", 2)[1:] for path in changes}
    return [{"op": "set_cell", "sheet": sheet, "cell": cell, "value": changes[path] or None} for path, (sheet, cell) in places.items()]


def pdf_claims(file_path: Path) -> list[Claim]:
    claims = []
    for page in office("read", str(file_path), "--limit", READ_LIMIT).get("details", {}).get("pages", []):
        lines = [line.strip() for line in (page.get("text") or "").splitlines() if line.strip()]
        claims += [Claim(path=f"pdf/{page['page']}/{index}", text=line, at=f"page {page['page']}") for index, line in enumerate(lines)]
    return claims


READERS = {".docx": docx_claims, ".pptx": pptx_claims, ".xlsx": xlsx_claims, ".pdf": pdf_claims}
EDITORS = {".docx": docx_operations, ".pptx": pptx_operations, ".xlsx": xlsx_operations}
