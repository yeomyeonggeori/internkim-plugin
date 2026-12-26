from __future__ import annotations


IN_POINTS, BY_FACTOR = "points", "factor"
# PowerPoint for Mac draws the baseline of a line with exact spacing at 0.88 / 1.2 of its height in every font: probe decks of 36 to 120 pt, GenOffice packages/pptx-render/src/text-layout.ts
EXACT_BASELINE_SHARE = 0.88 / 1.2


def exact_baseline(line_height: float) -> float:
    return EXACT_BASELINE_SHARE * line_height


def centred_baseline(line_height: float, lift: float) -> float:
    return line_height / 2 + lift


def baseline_depth(spacing_mode: str, line_height: float, lift: float) -> float:
    return exact_baseline(line_height) if spacing_mode == IN_POINTS else centred_baseline(line_height, lift)
