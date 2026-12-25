#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from core.office_arguments import route_arguments
from core.office_result import Result, run_command
from core.office_routing import LOOK_FILE_NAME, OUTLINE_FILE_NAME
from look.common_looks import common_look_issues, paper_issues
from look.derive import Look
from look.requested_look import read_requested_look


def main() -> Result:
    path = Path(route_arguments("check", "look").file).expanduser()
    look, issues = read_requested_look(path)
    if look is None:
        return Result(summary=f"{path.name} has {len(issues)} problems to fix: {'; '.join(issue.message for issue in issues)}", output_path=str(path), issues=tuple(issues))
    issues += common_look_issues(look.seeds, path.name) + paper_issues(look.seeds, path.name)
    following = f": write {OUTLINE_FILE_NAME} next, then run office check {OUTLINE_FILE_NAME}" if path.name == LOOK_FILE_NAME else ""
    return Result(summary=f"{'; '.join([f'{path.name} reads', *(issue.message for issue in issues)])}{following}", output_path=str(path), issues=tuple(issues), details=shown_look(look))


def shown_look(look: Look) -> dict:
    return {
        "colors": {name: f"#{value}" for name, value in look.screen.items()},
        "slideSizes": {name.replace("_", "-"): value for name, value in vars(look.slide_sizes).items()},
        "display": f"{look.seeds.display} {look.display_weight}",
        "text": look.seeds.text,
        "figures": f"{look.seeds.figures} {look.figure_weight}",
    }


if __name__ == "__main__":
    raise SystemExit(run_command(main))
