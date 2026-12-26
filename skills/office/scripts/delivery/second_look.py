from __future__ import annotations

from dataclasses import dataclass, replace

from delivery.claim_kinds import CLAIMS_PER_CALL, Claim, Sources, Verdict, batch_state, claim_key
from host import script_host


CLEARED_THRESHOLD = 0.65
UNITS = "units"


@dataclass(frozen=True)
class Look:
    name: str
    instructions: str
    answers: dict
    clearing: tuple[str, ...]


ADDED = Look(
    name="added",
    instructions=("What does {claim} tell its reader that the sources do not? Compare it with the sources part by part. "
                  "A change of tense, person, order, politeness or emphasis adds nothing. Judge only {claim}. The answers are defined in answers.added."),
    answers={
        "adds": ("at least one part is a fact, cause, effect, habit, difficulty, feeling, duty, number, date, name, condition, comparison or promise that no source gives, "
                 "or says who set, measured or provided something when no source says so"),
        "conflicts": "at least one part differs from what a source gives: another value, owner, time, scope or certainty",
        "nothing": ("every part of it is in the sources or follows from them: the same fact in other words, several of their facts joined, "
                    "a sum, share, rate, multiple or trend their figures give, or the plain use of a thing they describe, with no size claimed"),
        "courtesy": "it only greets, thanks, welcomes, invites or asks its reader to act on what the sources give",
    },
    clearing=("nothing", "courtesy"),
)
SIGNED = Look(
    name="signed",
    instructions=("A first reader doubted {claim}. Would the person who wrote the request agree, from the request, attachments and runtimeFacts alone, that everything it says is so? "
                  "Judge only {claim}. The answers are defined in answers.signed."),
    answers={
        "asks": "they would ask where some part of it comes from or who said so, since they never gave it and it does not follow from what they gave",
        "corrects": "they would correct it, since it differs from what they gave",
        "agrees": ("yes: it repeats, joins, shortens or works out what they gave, or it is a courtesy or an invitation, "
                   "and they would sign it without checking anything"),
    },
    clearing=("agrees",),
)
LOOKS = (ADDED, SIGNED)


def looked_at_again(sources: Sources, verdicts: tuple[Verdict, ...]) -> tuple[Verdict, ...]:
    doubted = [index for index, verdict in enumerate(verdicts) if verdict.defect]
    cleared = set()
    for start in range(0, len(doubted), CLAIMS_PER_CALL):
        batch = doubted[start:start + CLAIMS_PER_CALL]
        scores = clearing_scores(sources, [verdicts[index].claim for index in batch])
        cleared |= {index for index, score in zip(batch, scores) if score >= CLEARED_THRESHOLD}
    return tuple(replace(verdict, defect="") if index in cleared else verdict for index, verdict in enumerate(verdicts))


def clearing_scores(sources: Sources, claims: list[Claim]) -> list[float]:
    answers = script_host.decide(look_state(sources, claims), look_questions(len(claims))).get("answers") or {}
    return [sum(clearing_share(look, answers.get(look_key(index, look))) for look in LOOKS) / len(LOOKS) for index in range(len(claims))]


def look_state(sources: Sources, claims: list[Claim]) -> dict:
    state = batch_state(sources, claims)
    return state | {UNITS: state.pop("claims"), "answers": {look.name: look.answers for look in LOOKS}}


def look_questions(count: int) -> dict:
    return {
        look_key(index, look): script_host.choice_question(look.instructions.format(claim=f"{UNITS}.{claim_key(index)}"), {name: name for name in look.answers})
        for index in range(count) for look in LOOKS
    }


def look_key(index: int, look: Look) -> str:
    return f"{claim_key(index)}.{look.name}"


def clearing_share(look: Look, given: object) -> float:
    probabilities = given.get("probabilities") if isinstance(given, dict) else None
    return sum(float((probabilities or {}).get(name) or 0.0) for name in look.clearing)
