from __future__ import annotations

from dataclasses import replace

from delivery.claim_kinds import CLAIM, CORRECT, ERROR, Claim, Judgment, Sources, Verdict, judge
from delivery.claim_rewrites import recompute
from delivery.figure_check import CONTRADICTED, VERIFIED, FigureCheck, check_figures
from delivery.second_look import looked_at_again
from host import script_host


def settled(sources: Sources, claims: list[Claim]) -> tuple[Judgment, str]:
    judgment = judge(sources, claims)
    problems = []
    for settle in (looked_at_again, settled_by_calculation, recompute):
        try:
            judgment = settle(sources, judgment)
        except script_host.HostUnavailable:
            continue
        except script_host.HostFailure as failure:
            problems.append(f"{settle.__name__}_failed: {failure}")
    return judgment, "; ".join(problems)


def settled_by_calculation(sources: Sources, judgment: Judgment) -> Judgment:
    figures = check_figures(sources, [verdict.claim for verdict in judgment.verdicts if not verdict.is_copied])
    verdicts = [verdict_with_figures(figures, verdict) for verdict in judgment.verdicts]
    disputed = [verdict.claim for verdict in verdicts if verdict.claim.is_calculated and verdict.defect]
    rejudged = judge(sources, disputed) if disputed else Judgment()
    second = {verdict.claim.path: verdict for verdict in rejudged.verdicts}
    return Judgment(
        verdicts=[second.get(verdict.claim.path, verdict) for verdict in verdicts],
        cost=judgment.cost + figures.cost + rejudged.cost,
        calls=judgment.calls + figures.calls + rejudged.calls,
    )


def verdict_with_figures(figures: FigureCheck, verdict: Verdict) -> Verdict:
    status = figures.status(verdict.claim)
    if status == CONTRADICTED:
        return replace(verdict, defect=ERROR, treatment=CORRECT, correction=figures.correction(verdict.claim))
    if status != VERIFIED:
        return verdict
    calculated = replace(verdict, claim=replace(verdict.claim, is_calculated=True), is_doubted=False)
    return calculated if verdict.defect == CLAIM else replace(calculated, defect="", treatment="")
