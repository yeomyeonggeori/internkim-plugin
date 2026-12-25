from __future__ import annotations

from core.office_result import ERROR, Issue, IssueKind
from deck.compose.claims import page_index
from deck.compose.outline import page_place
from deck.deck_decisions import read_state, write_state
from delivery.claim_check import claim_sources, is_remake
from delivery.claim_kinds import Claim
from delivery.settled_claims import settled
from host import script_host
from host.task_context import load_task_context
from schemas.claims import PLACE_SEPARATOR


UNSUPPORTED_CLAIM = IssueKind("UNSUPPORTED_CLAIM", ERROR, "the draft holds a statement that neither the request, its attachments nor the facts the system knows support", "take it from what the request or its attachments say, or work it out from their figures; where they say nothing more on that point, leave the point out, or every text of its page")
JUDGED_FILE = "draft-claims.json"
REPORTED_FILE = "draft-claims-reported.json"


def draft_claim_issues(claims: list[dict], may_ask: bool) -> list[Issue]:
    if not script_host.is_present() or load_task_context() is None or is_remake():
        return []
    units = unsupported_units(claims) if may_ask else last_unsupported_units()
    flagged = {statement(unit): str(unit.get("correction") or "") for unit in units if unit.get("text")}
    refusable = unreported([claim for claim in claims if statement(claim) in flagged])
    remember(refusable)
    return [UNSUPPORTED_CLAIM.issue(problem_with(claim, flagged[statement(claim)]), location_of(claim["path"])) for claim in refusable]


def statement(claim: dict) -> str:
    names = str(claim.get("at") or "").partition(PLACE_SEPARATOR)[2]
    return f"{names}: {claim['text']}" if names else claim["text"]


def problem_with(claim: dict, correction: str) -> str:
    said = f'{claim["at"]}: "{claim["text"]}"'
    return f"{said} differs from the attached table: {correction}" if correction else f"{said} is not supported by the request or its attachments"


def unsupported_units(claims: list[dict]) -> list[dict]:
    judged = read_state(JUDGED_FILE) or {}
    settled_statements = set(judged.get("statements") or ())
    unasked = [claim for claim in claims if statement(claim) not in settled_statements]
    found = judged_unsupported(unasked)
    if found is None:
        return last_unsupported_units()
    unsupported = last_unsupported_units() + found
    write_state(JUDGED_FILE, {"statements": sorted(settled_statements | set(map(statement, claims))), "unsupported": unsupported})
    return unsupported


def last_unsupported_units() -> list[dict]:
    return (read_state(JUDGED_FILE) or {}).get("unsupported") or []


def judged_unsupported(claims: list[dict]) -> list[dict] | None:
    sources, is_every_source_read = claim_sources(load_task_context(), {})
    if not claims or not is_every_source_read:
        return []
    try:
        judgment, _ = settled(sources, [Claim.from_json(claim) for claim in claims])
    except (script_host.HostFailure, script_host.HostUnavailable):
        return None
    return [verdict.claim.to_json() | {"correction": verdict.correction} for verdict in judgment.unsupported()]


def reported_texts() -> set[str]:
    reported = read_state(REPORTED_FILE)
    return set(reported.get("texts") or []) if isinstance(reported, dict) else set()


def unreported(claims: list[dict]) -> list[dict]:
    reported = reported_texts()
    return [claim for claim in claims if statement(claim) not in reported]


def remember(claims: list[dict]) -> None:
    if claims:
        write_state(REPORTED_FILE, {"texts": sorted(reported_texts() | {statement(claim) for claim in claims})})


def location_of(path: str) -> str | None:
    index = page_index(path)
    return page_place(index + 1) if index is not None else None
