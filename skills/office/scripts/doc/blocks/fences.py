from __future__ import annotations

from core.office_result import Issue, OfficeFailure
from doc.blocks.charts import Chart
from doc.blocks.figures import Figures
from doc.blocks.steps import Steps
from doc.doc_definitions import CHART_BLOCK_INVALID, FIGURES_BLOCK_INVALID, STEPS_BLOCK_INVALID


INVALID_FENCES = {Chart: CHART_BLOCK_INVALID, Figures: FIGURES_BLOCK_INVALID, Steps: STEPS_BLOCK_INVALID}


def fence_issues(blocks: list, source_name: str) -> list[Issue]:
    return [
        INVALID_FENCES[type(block)].issue(f"{source_name} line {block.line}: {problem}", f"{source_name}:{block.line}")
        for block in blocks if type(block) in INVALID_FENCES for problem in block.problems
    ]


def require_valid_fences(blocks: list, source_name: str) -> None:
    issues = fence_issues(blocks, source_name)
    if issues:
        raise OfficeFailure(*issues)
