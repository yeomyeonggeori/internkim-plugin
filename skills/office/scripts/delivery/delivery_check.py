from __future__ import annotations

from pathlib import Path
import sys

from core.office_result import Result, run_command
from core.source_snapshot import DELIVERABLE_EXTENSIONS, read_source
from delivery.delivered_metadata import metadata_path_of, write_metadata
from delivery.file_doubts import standing_doubts
from delivery.finish import LEFTOVERS_KEY, is_as_made
from host import script_host
from host.task_context import load_task_context


def main() -> Result:
    file_path = Path(sys.argv[1]).expanduser()
    metadata_path_of(file_path).unlink(missing_ok=True)
    context = load_task_context()
    if file_path.suffix.lower() not in DELIVERABLE_EXTENSIONS or context is None or not script_host.is_present():
        return Result(summary=f"{file_path.name}: nothing to check")
    doubts = standing_doubts(file_path, context)
    snapshot = read_source(file_path)
    made = snapshot if is_as_made(file_path, snapshot) else {}
    write_metadata(file_path, made, doubts, made.get(LEFTOVERS_KEY) or [])
    return Result(summary=f"{file_path.name}: {len(doubts)} statements for the reply to name", output_path=str(file_path))


if __name__ == "__main__":
    raise SystemExit(run_command(main))
