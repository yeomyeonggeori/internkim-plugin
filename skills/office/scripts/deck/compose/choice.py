from __future__ import annotations

from dataclasses import dataclass

from deck.compose.arrangements import ARRANGEMENTS
from deck.compose.measure import ROUNDING, MeasuredPage
from deck.compose.sections import Setting


STRETCHED_FILL = 0.9
PREFERENCE_STEP = 0.04
SETTING_COSTS = {"open": 0, "roomy": 0.01, "regular": 0.02, "large": 0.03, "compact": 0.08}
LOWER_PART, HOLLOW_PENALTY = 0.75, 0.3
WRAPPED_CELL_PENALTY, MOST_CELLS_COUNTED = 0.06, 4
NEIGHBOR_PENALTY, RECURRENCE_PENALTY = 0.3, 0.08
KEPT_SEQUENCES = 60
STATEMENT = "statement"


@dataclass(frozen=True)
class Candidate:
    setting: Setting
    place: int
    measured: MeasuredPage
    stretch: float = 0

    @property
    def family(self) -> str:
        return ARRANGEMENTS[self.setting.arrangement].family

    @property
    def fits(self) -> bool:
        return self.overflow <= 0 and self.stays_in_its_width

    @property
    def stays_in_its_width(self) -> bool:
        return self.measured.right <= self.measured.frame.right + ROUNDING and not self.faults

    @property
    def faults(self) -> int:
        return len(self.measured.broken_words) + len(self.measured.spilled_texts) + len(self.measured.collisions)

    @property
    def overflow(self) -> float:
        return self.measured.overflow

    @property
    def foot_line(self) -> float:
        return self.measured.frame.foot_line

    @property
    def reached(self) -> float:
        return min(self.foot_line, self.measured.bottom + self.stretch)

    @property
    def fill(self) -> float:
        top = self.measured.body_top
        filled = (self.reached - top) / (self.foot_line - top) if top < self.foot_line else 0.0
        return min(filled, STRETCHED_FILL) if self.stretch else filled

    @property
    def score(self) -> float:
        hollow = HOLLOW_PENALTY if self.reached < LOWER_PART * self.foot_line else 0
        wrapped = WRAPPED_CELL_PENALTY * min(self.measured.wrapped_cells, MOST_CELLS_COUNTED)
        return self.fill - hollow - wrapped - PREFERENCE_STEP * self.place - SETTING_COSTS[self.setting.size]


def rhythm_cost(families: list[str], family: str) -> float:
    return NEIGHBOR_PENALTY * (families[-1:] == [family]) + RECURRENCE_PENALTY * families.count(family)


def best_of_each_family(candidates: list[Candidate]) -> list[Candidate]:
    ranked = sorted(candidates, key=lambda candidate: candidate.score)
    return list({candidate.family: candidate for candidate in ranked}.values())


def is_a_sentence(candidates: list[Candidate]) -> bool:
    return all(candidate.setting.arrangement == STATEMENT for candidate in candidates)


def with_sentences_at_one_size(options: list[list[Candidate]]) -> list[list[Candidate]]:
    sizes = [{candidate.setting.size for candidate in candidates} for candidates in options if is_a_sentence(candidates)]
    shared = set.intersection(*sizes) if sizes else set()
    if not shared:
        return options
    return [[candidate for candidate in candidates if candidate.setting.size in shared] if is_a_sentence(candidates) else candidates for candidates in options]


def chosen_candidates(options: list[list[Candidate]]) -> list[Candidate]:
    sequences: list[tuple[float, tuple[Candidate, ...]]] = [(0.0, ())]
    for candidates in with_sentences_at_one_size(options):
        extended = [
            (total + candidate.score - rhythm_cost([earlier.family for earlier in chosen], candidate.family), (*chosen, candidate))
            for total, chosen in sequences
            for candidate in best_of_each_family(candidates)
        ]
        sequences = sorted(extended, key=lambda sequence: sequence[0], reverse=True)[:KEPT_SEQUENCES]
    return list(sequences[0][1])
