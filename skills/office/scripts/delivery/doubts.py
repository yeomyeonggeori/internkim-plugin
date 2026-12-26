from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
import hashlib
import json

from core.source_snapshot import RAISED_KEY
from deck.deck_decisions import read_state, write_state
from delivery.claim_kinds import MISTAKE, Claim, Judgment, Verdict
from delivery.claim_sources import EditedFile, claim_sources
from delivery.settled_claims import settled
from delivery.source_lines import lines_differing_from
from delivery.table_kinds import RECORD
from delivery.units import Units
from host import script_host
from host.task_context import TaskContext, load_task_context
from schemas.claims import PLACE_SEPARATOR


MEMORY_FILE = "doubts.json"
DOUBTS_MAXIMUM = 5
HEADER = "Raised once. Any of these may be wrong; the file is delivered either way."


@dataclass(frozen=True)
class Doubt:
    statement: str
    place: str
    text: str
    given: str = ""
    source: str = ""

    def told(self) -> str:
        if self.given:
            return f'{self.place}: the file says "{self.text}"; {self.source} gives "{self.given}". Correct it, or keep yours if it is the value meant.'
        return (f'{self.place}: "{self.text}". I do not find this in the request or the attachments. Keep it if you worked it out or it is common knowledge the person asked for. '
                "If you cannot say where it comes from, take that part out and keep the rest.")


@dataclass(frozen=True)
class Doubts:
    raised: tuple[Doubt, ...] = ()
    standing: tuple[Doubt, ...] = ()
    not_raised: int = 0

    def details(self) -> dict:
        told = {"doubts": [HEADER, *(doubt.told() for doubt in self.raised)]} if self.raised else {}
        return told | ({"doubtsNotRaised": self.not_raised} if self.not_raised else {})


@dataclass
class Memory:
    judged: dict = field(default_factory=dict)
    table_kinds: dict = field(default_factory=dict)

    @staticmethod
    def read() -> "Memory":
        document = read_state(MEMORY_FILE) or {}
        return Memory(document.get("judged") or {}, document.get("tableKinds") or {})

    def write(self) -> None:
        write_state(MEMORY_FILE, {"judged": self.judged, "tableKinds": self.table_kinds})

    def standing_in(self, units: Units) -> tuple[Doubt, ...]:
        found = (self.judged.get(statement) for statement in dict.fromkeys(map(statement_of, units.claims)))
        return tuple(Doubt(**doubt) for doubt in found if doubt)

    def kinds_of(self, units: Units) -> dict[str, str]:
        digests = {path: digest_of(table) for path, table in units.tables.items()}
        return {path: self.table_kinds[digest] for path, digest in digests.items() if digest in self.table_kinds}

    def unjudged(self, units: Units, kinds: dict[str, str], raised_before: Iterable[str]) -> Units:
        settled_statements = {*self.judged, *raised_before}
        fresh = {statement: claim for claim in units.claims if (statement := statement_of(claim)) not in settled_statements and kinds.get(claim.table, RECORD) == RECORD}
        return Units(tuple(fresh.values()), units.tables)

    def remember(self, units: Units, judgment: Judgment, raised: list[Doubt]) -> None:
        self.table_kinds |= {digest_of(units.tables[path]): kind for path, kind in judgment.table_kinds.items()}
        self.judged |= dict.fromkeys((statement_of(verdict.claim) for verdict in judgment.verdicts), None)
        self.judged |= {doubt.statement: asdict(doubt) for doubt in raised}


def doubts_about(context: TaskContext, units: Units, carried: Units, snapshot: dict, edited: EditedFile | None) -> Doubts:
    memory = Memory.read()
    earlier, kinds = memory.standing_in(Units.joined([carried, units])), memory.kinds_of(units)
    fresh = memory.unjudged(units, kinds, snapshot.get(RAISED_KEY) or ())
    sources = claim_sources(context, snapshot.get("known") or {}, edited) if fresh.claims else None
    if sources is None:
        return Doubts(standing=earlier)
    judgment = settled(sources, fresh, kinds, units.prose)
    found = sorted(judgment.doubted(), key=urgency)
    chosen = found[:max(0, DOUBTS_MAXIMUM - len(earlier))]
    named = lines_differing_from(sources, [verdict.claim for verdict in chosen if verdict.defect == MISTAKE and not verdict.contradiction])
    raised = [doubt_of(verdict, named) for verdict in chosen]
    memory.remember(units, judgment, raised)
    memory.write()
    return Doubts(tuple(raised), (*earlier, *raised), len(found) - len(chosen))


def doubts_in_draft(units: Units) -> dict:
    context = load_task_context() if script_host.is_present() else None
    if context is None:
        return {}
    try:
        return doubts_about(context, units, Units(), {}, None).details()
    except (script_host.HostFailure, script_host.HostUnavailable):
        return {}


def urgency(verdict: Verdict) -> tuple[bool, bool, float]:
    return verdict.contradiction is None, verdict.defect != MISTAKE, -verdict.doubt


def doubt_of(verdict: Verdict, named: dict) -> Doubt:
    contradiction = verdict.contradiction or named.get(verdict.claim)
    doubt = Doubt(statement_of(verdict.claim), verdict.claim.at or verdict.claim.path, verdict.claim.text)
    return replace(doubt, given=contradiction.given, source=contradiction.source) if contradiction else doubt


def statement_of(claim: Claim) -> str:
    names = claim.at.partition(PLACE_SEPARATOR)[2]
    return f"{names}: {claim.text}" if names else claim.text


def digest_of(table: dict) -> str:
    shown = {name: value for name, value in table.items() if name != "path"}
    return hashlib.sha256(json.dumps(shown, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
