from __future__ import annotations

from dataclasses import replace

from delivery.claim_kinds import CLAIM, CLAIMS_PER_CALL, MISTAKE, SOURCE, Claim, Judgment, Sources, Verdict, copy_sources, is_copied_from, judge
from delivery.figure_check import CONTRADICTED, UNSETTLED, VERIFIED, FigureResult, check_figures
from delivery.second_look import looked_at_again
from delivery.table_kinds import RECORD
from delivery.units import Units
from host import script_host


CLAIMS_MAXIMUM = 120
TABLES_MAXIMUM = 12


def settled(sources: Sources, units: Units, known_kinds: dict[str, str], document: str = "") -> Judgment:
    copies = copy_sources(sources)
    copied, outside = parted(units.cells_of(""), copies, CLAIMS_MAXIMUM)
    unknown = [table for path, table in units.tables.items() if path not in known_kinds and parted(units.cells_of(path), copies, 1)[1]]
    first = judge(sources, outside[:CLAIMS_PER_CALL], unknown[:TABLES_MAXIMUM])
    records = [path for path, kind in (known_kinds | first.table_kinds).items() if kind == RECORD]
    copied_cells, cells = parted([cell for path in records for cell in units.cells_of(path)], copies, CLAIMS_MAXIMUM - len(outside))
    second = judge(sources, [*outside[CLAIMS_PER_CALL:], *cells])
    verdicts = settled_by_calculation(sources, looked_at_again(sources, first.verdicts + second.verdicts), document)
    return Judgment((*(Verdict(claim, SOURCE) for claim in (*copied, *copied_cells)), *verdicts), first.table_kinds)


def parted(claims: list[Claim], copies: list[str], own_maximum: int) -> tuple[list[Claim], list[Claim]]:
    copied, own = [], []
    for claim in claims:
        if len(own) == own_maximum:
            break
        (copied if is_copied_from(claim.text, copies) else own).append(claim)
    return copied, own


def settled_by_calculation(sources: Sources, verdicts: tuple[Verdict, ...], document: str) -> tuple[Verdict, ...]:
    try:
        figures = check_figures(sources, [verdict.claim for verdict in verdicts], document)
    except (script_host.HostFailure, script_host.HostUnavailable):
        return verdicts
    verdicts = tuple(verdict_with_figures(figures.get(verdict.claim.path), verdict) for verdict in verdicts)
    disputed = [verdict.claim for verdict in verdicts if verdict.claim.is_calculated and verdict.defect]
    judged_again = {verdict.claim.path: verdict for verdict in judge(sources, disputed).verdicts}
    return tuple(judged_again.get(verdict.claim.path, verdict) for verdict in verdicts)


def verdict_with_figures(figure: FigureResult | None, verdict: Verdict) -> Verdict:
    status = figure.status if figure else UNSETTLED
    if status == CONTRADICTED:
        return replace(verdict, defect=MISTAKE, contradiction=figure.contradiction_of(verdict.claim.text))
    if status != VERIFIED:
        return verdict
    calculated = replace(verdict, claim=replace(verdict.claim, is_calculated=True))
    return calculated if verdict.defect == CLAIM else replace(calculated, defect="")
