#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from core.office_arguments import route_arguments
from core.office_result import Result, run_command
from look.derive import Look
from look.seeds import read_seeds


def main() -> Result:
    path = Path(route_arguments("check", "look").file).expanduser()
    seeds, issues = read_seeds(path)
    if seeds is None:
        return Result(summary=f"{path.name} has {len(issues)} problems to fix: {'; '.join(issue.message for issue in issues)}", output_path=str(path), issues=tuple(issues))
    return Result(summary=f"{path.name} reads", output_path=str(path), details=shown_look(Look(seeds)))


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
