from __future__ import annotations

from dataclasses import dataclass

from core.css_color import hex_oklch
from core.office_result import ERROR, WARNING, Issue, IssueKind
from look.seeds import Seeds


LOOK_COMMON = IssueKind("LOOK_COMMON", WARNING, "the look is one that turns up whatever the subject is, so the file reads as nobody's choice", "take paper and accent from other things the subject names and check again; keep these only when the person or their brand asked for them")

PAPER_VIVID = IssueKind("PAPER_VIVID", ERROR, "the paper is a vivid color, and text is read on it page after page", "keep its hue and take it lighter or darker until it is quiet; the full color is the accent's, or that of one page set to fill")


@dataclass(frozen=True)
class Range:
    lightness: tuple[float, float] = (0.0, 1.0)
    chroma: tuple[float, float] = (0.0, 1.0)
    hue: tuple[float, float] = (0.0, 360.0)

    def holds(self, color: str) -> bool:
        return all(lowest <= value <= highest for value, (lowest, highest) in zip(hex_oklch(color), (self.lightness, self.chroma, self.hue)))


COMMON_LOOKS = (
    ("white with a corporate blue or teal", Range(lightness=(0.975, 1.0), chroma=(0.0, 0.012)), Range(chroma=(0.05, 1.0), hue=(165.0, 285.0))),
    ("a pale paper with brick red or terracotta", Range(lightness=(0.85, 1.0), chroma=(0.0, 0.05)), Range(lightness=(0.4, 0.68), chroma=(0.1, 1.0), hue=(25.0, 55.0))),
    ("near-black with one bright accent", Range(lightness=(0.0, 0.27)), Range(lightness=(0.65, 1.0), chroma=(0.14, 1.0))),
)

VIVID_PAPER = Range(lightness=(0.3, 0.97), chroma=(0.12, 1.0))


def paper_issues(seeds: Seeds, name: str) -> list[Issue]:
    return [PAPER_VIVID.issue(f"{name}: paper #{seeds.paper} is a vivid color", name)] if VIVID_PAPER.holds(seeds.paper) else []


def common_look_issues(seeds: Seeds, name: str) -> list[Issue]:
    return [LOOK_COMMON.issue(f"{name}: paper #{seeds.paper} with accent #{seeds.accent} is {described}", name) for described, paper, accent in COMMON_LOOKS if paper.holds(seeds.paper) and accent.holds(seeds.accent)]
