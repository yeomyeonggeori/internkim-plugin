from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from deck.deck_decisions import read_state, write_state
from delivery.attachment_text import attachment_tables, attachment_text
from delivery.claim_kinds import collapsed_space, is_copied_from
from delivery.delivered_metadata import holds_of
from delivery.file_text import text_claims
from host import script_host
from host.task_context import TaskContext
from schemas.claims import sentences


TOLD_FILE = "left-out-told.json"
LINES_MINIMUM, LINES_MAXIMUM = 3, 120
FILE_CHARACTERS_MAXIMUM = 60_000
FACTS_MAXIMUM = 6
LEFT_OUT_THRESHOLD = 0.6

HELD, LEFT_OUT, NO_FACT = "held", "leftOut", "noFact"
ABOUT = "lines are the sentences and lines a person gave for a file: their request and the text of what they attached, in order. file is what the file made from them holds: its text and, in values, the values it was made from, charts included."
KINDS = {
    HELD: "every figure, time, date and name the line states about the subject stands in the file, in any wording, order, unit or rounding, or inside a total, a difference or a period worked out from it",
    LEFT_OUT: "the line states a figure, a time, a date or a name about the subject that the file gives nowhere",
    NO_FACT: "the line states no figure, time, date or name about the subject: it says what to make, for whom, how long, in what form, language or tone, when to hand it over or what not to do, or it greets, or it only heads the notes: what they are about, who wrote them and when",
}
ADVICE = "the file gives these nowhere; put in what this reader would miss, and leave out the rest"


@dataclass(frozen=True)
class LeftOut:
    facts: tuple[str, ...]

    def to_json(self) -> dict:
        return {"facts": list(self.facts), "advice": ADVICE}


def left_out(context: TaskContext, file_path: Path, snapshot: dict) -> LeftOut | None:
    lines = source_lines(context)
    told = read_state(TOLD_FILE) or {}
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    if not LINES_MINIMUM <= len(lines) <= LINES_MAXIMUM or told.get(str(file_path)) == digest:
        return None
    held = held_by(file_path, snapshot)
    if not held["text"] or len(json.dumps(held, ensure_ascii=False)) > FILE_CHARACTERS_MAXIMUM:
        return None
    facts = facts_missing(lines, held)
    if not facts:
        return None
    write_state(TOLD_FILE, told | {str(file_path): digest})
    return LeftOut(facts)


def held_by(file_path: Path, snapshot: dict) -> dict:
    return {"text": "\n".join(claim.text for claim in text_claims(file_path)), "values": holds_of(snapshot)}


def source_lines(context: TaskContext) -> list[str]:
    attached = [attachment_text(attachment) for attachment in context.attachments if attachment.is_current and not attachment_tables(attachment)]
    return list(dict.fromkeys(sentence for text in (*context.request, *attached) for line in text.splitlines() for sentence in sentences(line)))


def facts_missing(lines: list[str], held: dict) -> tuple[str, ...]:
    asked = [line for line in lines if not is_copied_from(line, [held["text"]])]
    if not asked:
        return ()
    answers = script_host.decide(
        {"about": ABOUT, "kinds": KINDS, "lines": {f"line{index}": line for index, line in enumerate(asked)}, "file": held},
        {f"line{index}": script_host.choice_question(f"Which kind is lines.line{index}? The kinds are defined in kinds.", {kind: kind for kind in KINDS}) for index in range(len(asked))},
    ).get("answers") or {}
    given = [answers.get(f"line{index}") or {} for index in range(len(asked))]
    kept = len(lines) - len(asked) + sum(answer.get("choice") == HELD for answer in given)
    missing = [collapsed_space(line) for line, answer in zip(asked, given) if float((answer.get("probabilities") or {}).get(LEFT_OUT) or 0.0) >= LEFT_OUT_THRESHOLD]
    return tuple(missing[:FACTS_MAXIMUM]) if len(missing) < kept else ()
