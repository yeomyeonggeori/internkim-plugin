from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import sys
import time

from core.office_result import Result
from core.source_snapshot import DELIVERABLE_EXTENSIONS, WRITING_VERBS, file_digest, read_source, write_source
from delivery.nested_office import is_nested
from host import script_host
from host.task_context import TaskContext, load_task_context


DRAWING_VERBS = ("merge", "create")
MADE_KEY = "made"
LEFTOVERS_KEY = "reviewLeftovers"
REVIEW_BUDGET_SECONDS = 75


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
    review = reviewed_deck(file_path) if context else None
    snapshot = read_source(file_path) | {MADE_KEY: file_digest(file_path)}
    if review is not None:
        snapshot[LEFTOVERS_KEY] = review.leftovers
    write_source(file_path, snapshot)
    told = {"visualReview": review, "leftOut": facts_left_out(context, file_path, snapshot) if context else None}
    return {name: told_about.to_json() for name, told_about in told.items() if told_about is not None}


def reviewed_deck(file_path: Path):
    snapshot = read_source(file_path)
    if not snapshot.get("visualReview"):
        return None
    from delivery.visual_review import review_deck

    return review_deck(file_path, snapshot, time.monotonic() + REVIEW_BUDGET_SECONDS)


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
