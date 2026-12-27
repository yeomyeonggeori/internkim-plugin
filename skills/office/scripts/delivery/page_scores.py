from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path

from core.skill_paths import ASSETS_PATH
from delivery.drawn_file import DrawnPage
from delivery.review_images import fit_image
from host import script_host


KINDS = json.loads((ASSETS_PATH / "page-review.json").read_text(encoding="utf-8"))
MAXIMUM_PARALLEL_CALLS = 8
REQUEST_MAXIMUM_CHARACTERS = 1200


@dataclass(frozen=True)
class FlaggedPage:
    page: DrawnPage
    scores: dict[str, float]

    @property
    def highest(self) -> float:
        return max(self.scores.values())

    def without(self, kinds: set[str]) -> "FlaggedPage":
        return FlaggedPage(self.page, {kind: score for kind, score in self.scores.items() if kind not in kinds})

    def told(self) -> str:
        kinds = sorted(self.scores, key=lambda kind: -self.scores[kind])
        return f"page {self.page.number}: " + ", ".join(f"{KINDS[kind]['name']} ({self.scores[kind]:.2f})" for kind in kinds)


def questions_for(extension: str) -> dict[str, dict]:
    return {kind: script_host.yes_no_question(entry["instructions"], entry["yes"], entry["no"]) for kind, entry in KINDS.items() if extension not in entry.get("notFor", ())}


def flagged_pages(pages: list[DrawnPage], page_total: int, request: str, extension: str) -> list[FlaggedPage]:
    questions = questions_for(extension)
    with ThreadPoolExecutor(max_workers=MAXIMUM_PARALLEL_CALLS) as pool:
        scored = list(pool.map(lambda page: FlaggedPage(page, scores_past_their_limits(page, page_total, request, questions)), pages))
    return [flagged for flagged in scored if flagged.scores]


def scores_past_their_limits(page: DrawnPage, page_total: int, request: str, questions: dict[str, dict]) -> dict[str, float]:
    state = {"page": f"{page.number} of {page_total}", "request": request[:REQUEST_MAXIMUM_CHARACTERS]}
    answers = script_host.decide(state, questions, [fit_image(page.image.read_bytes())]).get("answers") or {}
    scores = {kind: float((answers.get(kind) or {}).get("noul") or 0.0) for kind in questions}
    return {kind: score for kind, score in scores.items() if score >= KINDS[kind]["limit"]}
