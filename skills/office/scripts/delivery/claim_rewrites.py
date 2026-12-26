from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
from typing import Callable

from delivery.claim_kinds import BLANK, COMPACT_PROFILE, CORRECT, DERIVED, ERROR, NARROW, REWRITE, Claim, Judgment, Profile, Sources, Verdict, batch_state, judge
from host import script_host


RECOMPUTE_SCHEMA = {
    "type": "object",
    "properties": {"checks": {"type": "array", "items": {"type": "object", "properties": {
        "key": {"type": "string"},
        "working": {"type": "string", "description": "the recomputation from the sources' values, step by step, ending in your result"},
        "isWrong": {"type": "boolean", "description": "true only when your result differs from the unit's stated value"},
    }, "required": ["key", "working", "isWrong"], "additionalProperties": False}}},
    "required": ["checks"],
    "additionalProperties": False,
}

REWRITE_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string", "description": "the rewritten unit, nothing else"}},
    "required": ["text"],
    "additionalProperties": False,
}

NARROWED_SCHEMA = {
    "type": "object",
    "properties": {"units": {"type": "array", "items": {"type": "object", "properties": {
        "key": {"type": "string"},
        "text": {"type": "string", "description": "the unit cut back to what the sources support, or empty when nothing of it is left"},
    }, "required": ["key", "text"], "additionalProperties": False}}},
    "required": ["units"],
    "additionalProperties": False,
}


Rewrite = tuple[Verdict, Claim]


@dataclass
class Outcome:
    blank: list = field(default_factory=list)
    replaced: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    kept: list = field(default_factory=list)
    corrected: list = field(default_factory=list)
    cost: float = 0.0
    calls: int = 0

    def leave(self, original: Verdict) -> None:
        (self.kept if original.treatment == REWRITE else self.blank).append(original)

    def changes_nothing(self) -> bool:
        return not (self.blank or self.removed or self.replaced)


def sources_state(sources: Sources) -> str:
    state = batch_state(COMPACT_PROFILE, sources, [])
    del state["claims"], state["kinds"]
    return json.dumps(state, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def recompute(sources: Sources, judgment: Judgment, profile: Profile = COMPACT_PROFILE) -> Judgment:
    derived = derived_units(judgment)
    if not derived:
        return judgment
    answer = script_host.generate(recompute_prompt(sources, derived), RECOMPUTE_SCHEMA)
    verdicts = with_wrong_derivations(judgment.verdicts, derived, wrong_keys(answer.get("answer")), profile)
    return Judgment(verdicts=verdicts, cost=judgment.cost + script_host.cost_of(answer), calls=judgment.calls + 1)


def with_wrong_derivations(verdicts: list[Verdict], derived: dict[str, Verdict], wrong: set[str], profile: Profile) -> list[Verdict]:
    rechecked = list(verdicts)
    for index, verdict in enumerate(rechecked):
        key = verdict_key(index)
        if key in wrong and key in derived and derived[key].claim.text == verdict.claim.text:
            rechecked[index] = replace(verdict, defect=ERROR, treatment=profile.treatment_of(ERROR, verdict.claim))
    return rechecked


def verdict_key(index: int) -> str:
    return f"claim{index}"


def derived_units(judgment: Judgment) -> dict[str, Verdict]:
    return {verdict_key(index): verdict for index, verdict in enumerate(judgment.verdicts) if (verdict.kind == DERIVED or verdict.is_doubted) and not verdict.defect and not verdict.is_copied and not verdict.claim.is_calculated}


def wrong_keys(answer: object) -> set[str]:
    if not isinstance(answer, dict) or not isinstance(answer.get("checks"), list):
        raise script_host.HostFailure(f"recompute: the answer {answer!r} does not fit the schema")
    return {str(check.get("key")) for check in answer["checks"] if isinstance(check, dict) and check.get("isWrong") is True}


def recompute_prompt(sources: Sources, derived: dict[str, Verdict]) -> str:
    units = json.dumps({key: ({"at": verdict.claim.at} if verdict.claim.at else {}) | {"text": verdict.claim.text} for key, verdict in derived.items()}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return ("Each unit below was written into a business document as following from the sources by arithmetic, the calendar or plain reasoning. "
            "Recompute each one from the values the sources give, step by step in your head, and mark a unit wrong only when your result differs from its stated figure, date or conclusion. "
            "Do not mark a unit wrong because it is brief, incomplete or worded differently, or because you cannot find its inputs. "
            "Never count or add up the rows of an attached table: a unit that needs that is not wrong here. "
            "Check every unit in checks, with your working before your verdict.\nSources: " + sources_state(sources) + "\nUnits: " + units)


def treat(sources: Sources, judgment: Judgment, profile: Profile = COMPACT_PROFILE, recheck: Callable[[Sources, list[Claim]], Judgment] = judge) -> Outcome:
    outcome = Outcome(blank=judgment.treated(BLANK))
    alone = rewritten_units(outcome, profile, sources, judgment.treated(REWRITE) + judgment.treated(CORRECT))
    first = rechecked_units(outcome, sources, narrowed_units(outcome, sources, judgment.treated(NARROW)) + alone, recheck)
    still_flagged = {original.claim.path: rewrite.claim.text for original, rewrite in first if original.treatment == NARROW and rewrite.defect}
    second = rechecked_units(outcome, sources, narrowed_units(outcome, sources, [original for original, _ in first if original.claim.path in still_flagged], still_flagged), recheck)
    for original, rewrite in [*(pair for pair in first if pair[0].claim.path not in still_flagged), *second]:
        place(outcome, original, rewrite)
    return outcome


def rechecked_units(outcome: Outcome, sources: Sources, rewrites: list[Rewrite], recheck: Callable[[Sources, list[Claim]], Judgment]) -> list[tuple[Verdict, Verdict]]:
    if not rewrites:
        return []
    rechecked = recheck(sources, [claim for _, claim in rewrites])
    outcome.cost += rechecked.cost
    outcome.calls += rechecked.calls
    return [(original, rewrite) for (original, _), rewrite in zip(rewrites, rechecked.verdicts)]


def place(outcome: Outcome, original: Verdict, rewrite: Verdict) -> None:
    if rewrite.defect:
        outcome.leave(original)
    elif rewrite.claim.text.strip():
        outcome.replaced.append(rewrite.claim)
        outcome.corrected += [replace(original, claim=rewrite.claim)] if original.treatment != REWRITE else []
    elif original.claim.is_free and original.treatment == REWRITE:
        outcome.removed.append(original)
    else:
        outcome.leave(original)


def narrowed_units(outcome: Outcome, sources: Sources, verdicts: list[Verdict], still_flagged: dict[str, str] | None = None) -> list[Rewrite]:
    units = {verdict_key(index): verdict for index, verdict in enumerate(verdicts)}
    if not units:
        return []
    try:
        answer = script_host.generate(narrowing_prompt(sources, units, still_flagged or {}), NARROWED_SCHEMA)
    except script_host.HostFailure:
        outcome.blank += verdicts
        return []
    outcome.cost += script_host.cost_of(answer)
    outcome.calls += 1
    texts = narrowed_texts(answer.get("answer"))
    outcome.blank += [verdict for key, verdict in units.items() if not texts.get(key)]
    return [(verdict, replace(verdict.claim, text=texts[key])) for key, verdict in units.items() if texts.get(key)]


def narrowed_texts(answer: object) -> dict[str, str]:
    units = answer.get("units") if isinstance(answer, dict) else None
    return {str(unit.get("key")): str(unit.get("text") or "").strip() for unit in units or () if isinstance(unit, dict)}


def narrowing_prompt(sources: Sources, units: dict[str, Verdict], still_flagged: dict[str, str]) -> str:
    shown = json.dumps({key: narrowed_state(verdict, still_flagged) for key, verdict in units.items()}, ensure_ascii=False, separators=(",", ":"))
    further = "The cut in tried still says something no source holds: cut further, to what a source says in so many words. " if still_flagged else ""
    return ("Each unit below was written into a business document and says something its sources do not support. Cut each one back to what the sources support. "
            "Take out the part no source holds; general knowledge on the subject the request asks to have explained, taught or advised on may stay, and where it is wrong or unsafe, give the accepted advice instead; where a source says otherwise, say what the source says; where a person or this company is given a task, a rule, a tool or a place that no source gives them, say the step itself without them; where a cause, a result or a decision is stated and no source knows it, take it out; where it speaks of the request, the notes, an attachment or its own writing, say only the fact that is left without them. "
            "Say what is left as plainly as before: a part without a source goes, it is never kept behind may, might, could, would, seems, 'it is proposed that' or the like in the unit's language, such as 수 있습니다 or 방안을 제안합니다; only general knowledge keeps the can, often or most that makes it true. "
            "Keep the supported part, the language, the tone and the kind of unit, so a table cell stays a cell and a sentence stays a sentence. Add no fact. "
            "Answer with an empty text when nothing supported is left, or when what is left gives the reader nothing to know or do; never write that something is missing, unknown or to be confirmed. "
            f"{further}Answer for every unit in units.\nSources: {sources_state(sources)}\nUnits: {shown}")


def narrowed_state(verdict: Verdict, still_flagged: dict[str, str]) -> dict[str, str]:
    tried = still_flagged.get(verdict.claim.path)
    return {"at": verdict.place, "text": verdict.claim.text} | ({"tried": tried} if tried else {})


def rewritten_units(outcome: Outcome, profile: Profile, sources: Sources, verdicts: list[Verdict]) -> list[Rewrite]:
    rewrites = []
    for verdict in verdicts:
        try:
            answer = script_host.generate(rewrite_prompt(profile, sources, verdict), REWRITE_SCHEMA)
        except script_host.HostFailure:
            outcome.leave(verdict)
            continue
        outcome.cost += script_host.cost_of(answer)
        outcome.calls += 1
        text = (answer.get("answer") or {}).get("text") if isinstance(answer.get("answer"), dict) else None
        if not isinstance(text, str):
            outcome.leave(verdict)
            continue
        rewrites.append((verdict, Claim(path=verdict.claim.path, at=verdict.claim.at, text=text.strip(), is_free=verdict.claim.is_free)))
    return rewrites


def rewrite_prompt(profile: Profile, sources: Sources, verdict: Verdict) -> str:
    if verdict.treatment == CORRECT:
        return correction_prompt(verdict)
    return (f"You rewrite one unit of a business document. {profile.rewrites.get(verdict.defect, '')}\nSources: {sources_state(sources)}\nUnit: {verdict.claim.text}\n"
            "Answer with the rewritten unit as the text field. Keep every fact, number and name the unit already has, and add none.")


def correction_prompt(verdict: Verdict) -> str:
    return ("You correct one unit of a business document. A program calculated its figures and rankings from the attached tables, and these differ: "
            f"{verdict.correction}.\nPlace: {verdict.claim.at}\nUnit: {verdict.claim.text}\n"
            "Answer with the corrected unit as the text field, in the same language, tone and length. Use the calculated values, change nothing that did not differ, and add no fact. "
            "Where a ranking was wrong, name the group the calculation found or say only what still holds.")
