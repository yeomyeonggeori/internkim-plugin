from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import sys

from core.office_result import Result
from core.source_snapshot import DELIVERABLE_EXTENSIONS, WRITING_VERBS, file_digest, read_source, write_source
from delivery.nested_office import is_nested
from host import script_host
from host.task_context import TaskContext, load_task_context


DRAWING_VERBS = ("merge", "create")
MADE_KEY = "made"


def finished(result: Result) -> Result:
    file_path = written_path(result)
    if file_path is None:
        return result
    context = None if is_nested() or not script_host.is_present() else load_task_context()
    learned = drawn_details(file_path, context) if verb_run() in DRAWING_VERBS else {}
    learned |= doubted_details(file_path, context, result.texts_before) if context else {}
    return replace(result, details=dict(result.details or {}) | learned) if learned else result


def verb_run() -> str:
    return os.environ.get("OFFICE_COMMAND", "").removeprefix("office ").strip()


def written_path(result: Result) -> Path | None:
    if result.status == "error" or verb_run() not in WRITING_VERBS or not result.output_path:
        return None
    file_path = Path(result.output_path).expanduser()
    return file_path if file_path.suffix.lower() in DELIVERABLE_EXTENSIONS and read_source(file_path) else None


def drawn_details(file_path: Path, context: TaskContext | None) -> dict:
    snapshot = read_source(file_path) | {MADE_KEY: file_digest(file_path)}
    write_source(file_path, snapshot)
    missing = facts_left_out(context, file_path, snapshot) if context else None
    return {"leftOut": missing.to_json()} if missing is not None else {}


def facts_left_out(context: TaskContext, file_path: Path, snapshot: dict):
    from delivery.left_out import left_out

    try:
        return left_out(context, file_path, snapshot)
    except (script_host.HostFailure, script_host.HostUnavailable):
        return None


def doubted_details(file_path: Path, context: TaskContext, texts_before: tuple[str, ...]) -> dict:
    from core.office_routing import positional_arguments
    from delivery.file_doubts import Written, raise_doubts

    return raise_doubts(file_path, context, Written(os.environ.get("OFFICE_ROUTE", ""), positional_arguments(sys.argv[1:]), texts_before)).details()


def is_as_made(file_path: Path, snapshot: dict) -> bool:
    return bool(snapshot.get(MADE_KEY)) and snapshot[MADE_KEY] == file_digest(file_path)
