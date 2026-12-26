from __future__ import annotations

from functools import lru_cache


EVEN_SHARE = 0.02
NARROWNESS_COST = 1000


def spans_fitting(needed: list[float], widths: list[float]) -> list[tuple[int, int]]:
    count, even = len(widths), sum(widths) / len(needed)

    @lru_cache(maxsize=None)
    def best(part: int, start: int) -> tuple[float, tuple[tuple[int, int], ...]]:
        if part == len(needed):
            return (0.0, ()) if start == count else (float("inf"), ())
        candidates = []
        for end in range(start + 1, count - (len(needed) - part - 1) + 1):
            room = sum(widths[start:end])
            missing = max(needed[part] - room, 0)
            rest, following = best(part + 1, end)
            candidates.append((NARROWNESS_COST * missing + EVEN_SHARE * (room - max(even, needed[part])) ** 2 + rest, ((start, end - 1), *following)))
        return min(candidates, default=(float("inf"), ()))

    return list(best(0, 0)[1])


def leading_spans(needed: list[float], widths: list[float]) -> list[tuple[int, int]]:
    spans, start = [], 0
    for index, wanted in enumerate(needed):
        last_start = len(widths) - (len(needed) - index)
        end = next((end for end in range(start, last_start + 1) if sum(widths[start:end + 1]) >= wanted), last_start)
        spans.append((start, end))
        start = end + 1
    return spans


def widths_filling(natural: list[float], is_text: list[bool], room: float) -> list[float]:
    fixed = sum(width for width, stretches in zip(natural, is_text) if not stretches)
    texts = [width for width, stretches in zip(natural, is_text) if stretches]
    if not texts:
        return [width * room / fixed for width in natural]
    spare = room - fixed - sum(texts)
    if spare < 0:
        cap = widest_allowed(texts, room - fixed)
        return [min(width, cap) if stretches else width for width, stretches in zip(natural, is_text)]
    leading = [width if width >= max(texts) / 2 else 0 for width in texts]
    grown = iter([width + spare * lead / sum(leading) for width, lead in zip(texts, leading)])
    return [next(grown) if stretches else width for width, stretches in zip(natural, is_text)]


def widest_allowed(widths: list[float], room: float) -> float:
    taken, remaining = 0.0, sorted(widths)
    while remaining:
        share = (room - taken) / len(remaining)
        if remaining[0] >= share:
            return share
        taken += remaining.pop(0)
    return max(widths)
