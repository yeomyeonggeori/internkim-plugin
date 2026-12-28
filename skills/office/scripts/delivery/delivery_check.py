from __future__ import annotations

from pathlib import Path
import sys

from core.office_result import Result, run_command
from core.source_snapshot import DELIVERABLE_EXTENSIONS, read_source
from delivery.delivered_metadata import holds_of, metadata_path_of, write_metadata, write_refusal
from delivery.file_doubts import standing_doubts
from delivery.finish import is_as_made
from delivery.kept_versions import keep_version
from delivery.page_gate import judged_file
from delivery.version_comparison import compared_with, held_before_task
from host import script_host
from host.task_context import load_task_context


def main() -> Result:
    file_path = Path(sys.argv[1]).expanduser()
    held_before = held_before_task(file_path)
    metadata_path_of(file_path).unlink(missing_ok=True)
    context = load_task_context()
    if file_path.suffix.lower() not in DELIVERABLE_EXTENSIONS or context is None or not script_host.is_present():
        return Result(summary=f"{file_path.name}: nothing to check")
    doubts = standing_doubts(file_path, context)
    snapshot = read_source(file_path)
    made = snapshot if is_as_made(file_path, snapshot) else {}
    comparison = compared_with(held_before, holds_of(made))
    write_metadata(file_path, made, comparison, doubts)
    outcome = judged_file(file_path, context)
    if outcome.refusal:
        write_refusal(file_path, outcome.refusal.text, outcome.refusal.pictures)
        return Result(summary=outcome.refusal.text, output_path=str(file_path))
    if outcome.notes:
        write_metadata(file_path, made, comparison, doubts, outcome.notes)
    return Result(summary=f"{file_path.name}: {len(doubts)} statements for the reply to name; {kept_note(file_path)}", output_path=str(file_path))


def kept_note(file_path: Path) -> str:
    try:
        return f"this version is kept in {keep_version(file_path)}"
    except OSError as error:
        return f"this version could not be kept: {error}"


if __name__ == "__main__":
    raise SystemExit(run_command(main))
