from __future__ import annotations

from dataclasses import dataclass

from delivery.claim_kinds import Claim, Contradiction, Sources, claim_key
from host import script_host
from schemas.claims import sentences


LINES_MAXIMUM = 250
NAMED_THRESHOLD = 0.5
NO_LINE = "none"
REQUEST = "the request"
COMPANY = "the company profile"
QUESTION = ("units.{key} is a statement of a document. Can one of lines not be true together with it, because it gives another value, name, date, status or condition for the very same thing? Choose that line. "
            "Choose none when every line can be true together with units.{key}: a line that says the same in other words, a line that covers more or less than it, "
            "a line that only gives figures it is worked out from, unless they come to another result, and a line on another thing.")


@dataclass(frozen=True)
class SourceLine:
    source: str
    text: str


def source_lines(sources: Sources) -> list[SourceLine]:
    company = [SourceLine(COMPANY, f"{name}: {value}") for profile in (sources.runtime_facts.get("company") or {}).values() for name, value in profile.items()]
    named = [(REQUEST, text) for text in sources.request] + [(attachment.name, attachment.text) for attachment in sources.attachments if not attachment.is_edited]
    return [SourceLine(source, line) for source, text in named for line in lines_of(text)] + company


def lines_of(text: str) -> list[str]:
    return [sentence for line in text.splitlines() for sentence in sentences(line)]


def lines_differing_from(sources: Sources, claims: list[Claim]) -> dict[Claim, Contradiction]:
    lines = {f"line{index}": line for index, line in enumerate(source_lines(sources))}
    if not claims or not 0 < len(lines) <= LINES_MAXIMUM:
        return {}
    state = {"lines": {key: {"source": line.source, "text": line.text} for key, line in lines.items()}, "units": {claim_key(index): {"at": claim.at, "text": claim.text} for index, claim in enumerate(claims)}}
    options = {key: key for key in (NO_LINE, *lines)}
    answers = script_host.decide(state, {claim_key(index): script_host.choice_question(QUESTION.format(key=claim_key(index)), options) for index in range(len(claims))}).get("answers") or {}
    named = {claim: named_line(answers.get(claim_key(index))) for index, claim in enumerate(claims)}
    return {claim: Contradiction(lines[key].text, lines[key].source) for claim, key in named.items() if key in lines}


def named_line(answer: object) -> str:
    given = answer if isinstance(answer, dict) else {}
    choice = str(given.get("choice") or "")
    return choice if float((given.get("probabilities") or {}).get(choice) or 0.0) >= NAMED_THRESHOLD else NO_LINE
