from __future__ import annotations

from dataclasses import dataclass, field

from delivery.data_gaps import gaps_in
from delivery.table_kinds import answered_kinds, table_questions, table_state
from host import script_host
from schemas.claims import table_of


CLAIM_THRESHOLD = 0.7
CLAIMS_PER_CALL = 60
ATTACHMENTS_MAXIMUM_CHARACTERS = 400_000

SOURCE = "source"
DERIVED = "derived"
EXPRESSION = "expression"
JUDGMENT = "judgment"
GENERAL = "general"
CLAIM = "claim"
MISTAKE = "mistake"
DEFECTS = (CLAIM, MISTAKE)

ABOUT = ("The sources are request (the requester's own words), attachments (the text of the files they attached) "
         "and runtimeFacts (what the system knew when it made the document: today, the requester, the document number and the company profile). "
         "missing, when an attachment has it, lists the values its tables lack, as a program found them; a claim that says so, or that says those rows are left out, agrees with the sources. "
         "Each claim is one value the writer put into a delivered document; at says where it sits. All claims belong to one document, so a claim can be checked against the others. "
         "figures, when a claim has it, says that a program calculated the claim's numbers and rankings from the attached tables and found them right; judge only what else that claim says.")
CALCULATED = "calculated from the attached tables and right"
EDITED = "this is the file the writer was asked to change, as it was before; a claim that differs from it is no mistake for that, only when it differs from the request or another source"

SOURCE_KIND = ("says what the request, attachments or runtimeFacts say, in other words or in another language, shortened or merged, with the same values, owners and status; a figure credited to an origin the sources name as its origin is source; "
               "a line that cites the request, the notes or an attachment, or says what they give, leave open or do not hold, is source when that is so; "
               "an addressing line, saying who sends or receives the document (from, to, cc, attention), is source when it names the requester, the company or anyone runtimeFacts name, "
               "or the audience the request addresses, in any wording, broader or narrower")
DERIVED_KIND = "follows correctly from the sources by arithmetic or the calendar (a total, a share, a multiple, a duration, a weekday), is a heading or label naming what the sources hold, summarizes them adding nothing, or speaks about this document itself: how it calculated, rounded, grouped or scoped its figures, where in it something stands, how to read it or fill it in, or gives a line whose blanks the reader fills in or signs"
EXPRESSION_KIND = ("a unit with a relational role: a greeting, thanks, an apology, sympathy, an invitation to get in touch, a closing wish; a formulaic line that does a social or legal job "
                   "(a business-letter greeting or closing, a contract recital, an agreement preamble, an offer-letter welcome, a proposal closing); or emphasis on, or an interpretation of, "
                   "this document's own facts that adds no fact of its own (growth called fast when the sources give the figures, demand called proven when the sources show it)")
JUDGMENT_KIND = ("the writer's own reading of this document's facts, worded as one and not as an established fact: an inference or possible cause (may, seems, needs checking, 보인다, 추정된다, 확인이 필요하다), "
                 "a priority, a recommendation, a proposed step, or the effect a proposed step is meant to have. A step under a heading, or in a document, that is itself a proposal, a plan or a recommendation is worded as one however plainly it is said. It may bring in no new figure, name, date, event, price, obligation or commitment that the sources lack, "
                 "and it is claim when it reports as a fact what happened, what caused it, or what has been decided")
GENERAL_KIND = ("general knowledge the request leaves to the writer, when it asks for something that explains, teaches, advises or instructs on a subject: an accepted practice, step, precaution, definition, explanation or rule of thumb "
                "that people who know the subject agree with and that holds in any organization, worded as advice or as a plain fact, with the usual values that belong to it; or an example shown as an example. "
                "It is claim when it tells what this company, its people, customers, products, places, systems or records have, do, did, promise or require (an internal rule, tool, contact, room, deadline or response time), "
                "or when it leans on a statistic, study, survey, law or official body the sources do not name; and it is mistake when people who know the subject would call it wrong or unsafe")
CLAIM_KIND = ("a specific, checkable fact, number, name, customer, ranking, date, promise, condition, cause or availability that no source holds and that no source contradicts; "
              "an origin named as where a figure comes from (a source line, a report, survey, dataset, internal system or metrics) that the sources do not state as that figure's origin, "
              "even when the figure itself is in the sources: a figure the request gives has no origin unless the request names one; "
              "a slogan or tagline presented as the company's or product's own that the sources do not state; "
              "a new obligation; or an evaluation of a person or of a quality stated as attested fact")
MISTAKE_KIND = ("restates something the sources give but gets it wrong: a number, date, name, amount, owner or party that differs from the source, "
                "or a status or scope the source does not give (a forecast stated as fact, a plan as done, some as all, an estimate as exact); "
                "or gives general advice or an explanation that people who know the subject would call wrong or unsafe")
KINDS = {SOURCE: SOURCE_KIND, DERIVED: DERIVED_KIND, EXPRESSION: EXPRESSION_KIND, JUDGMENT: JUDGMENT_KIND, GENERAL: GENERAL_KIND, CLAIM: CLAIM_KIND, MISTAKE: MISTAKE_KIND}

ORIGIN_GUARD = ("A credit to an origin, such as a Source line, is judged on its own: choose claim when the sources do not name that origin, even when the figures beside it are in the sources; "
                "a heading or label that names what the sources hold without crediting an origin is not claim. ")
ADDRESSING_GUARD = ("An addressing value, one that says who sends or receives the document (at a from, to, cc or attention field such as 발신, 수신 or 참조), is source when it names the requester, the company or the audience the request addresses, even with a broader or narrower word for that audience; "
                    "it is claim only when it names a person, team or organization no source names, and mistake only when the sources name a different sender or recipient for this document. ")
GUARD = ("Wording, tone, emphasis, formatting and where a value sits in a list are never a defect: choose source, derived or expression when the claim says what the sources say, however differently, and judgment when it is the writer's reasoning or proposal and is worded so. "
         "Choose general, not claim, for general knowledge on the subject of an explainer, training, guide or checklist the request asks for: that the sources do not hold it is why the writer was asked. "
         "Choose claim for content the sources do not hold, and do not require a unit to be wrong to be a claim. " + ORIGIN_GUARD + ADDRESSING_GUARD
         + "Choose mistake only when you can name the exact source value it conflicts with; do not add a requirement the sources do not state.")


@dataclass(frozen=True)
class Claim:
    path: str
    text: str
    at: str = ""
    is_calculated: bool = False

    @property
    def table(self) -> str:
        return table_of(self.path)

    def to_json(self) -> dict:
        return {"path": self.path, "at": self.at, "text": self.text}

    @staticmethod
    def from_json(document: dict) -> "Claim":
        return Claim(path=str(document.get("path") or ""), text=str(document.get("text") or ""), at=str(document.get("at") or ""))


@dataclass(frozen=True)
class Contradiction:
    given: str
    source: str


@dataclass(frozen=True)
class Verdict:
    claim: Claim
    kind: str
    probabilities: dict = field(default_factory=dict)
    defect: str = ""
    contradiction: Contradiction | None = None

    @property
    def doubt(self) -> float:
        return sum(float(self.probabilities.get(kind) or 0.0) for kind in DEFECTS)


@dataclass(frozen=True)
class AttachmentText:
    name: str
    text: str
    tables: tuple = ()
    is_edited: bool = False

    def to_json(self) -> dict:
        missing = list(map(str, gaps_in(self.tables)))
        return {"name": self.name, "text": self.text} | ({"missing": missing} if missing else {}) | ({"edited": EDITED} if self.is_edited else {})


@dataclass(frozen=True)
class Sources:
    request: tuple = ()
    attachments: tuple = ()
    runtime_facts: dict = field(default_factory=dict)

    @property
    def tables(self) -> tuple:
        return tuple(table for attachment in self.attachments for table in attachment.tables)

    @property
    def are_shown_whole(self) -> bool:
        return sum(len(attachment.text) for attachment in self.attachments) <= ATTACHMENTS_MAXIMUM_CHARACTERS


@dataclass(frozen=True)
class Judgment:
    verdicts: tuple = ()
    table_kinds: dict = field(default_factory=dict)

    def doubted(self) -> list[Verdict]:
        return [verdict for verdict in self.verdicts if verdict.defect]


def judge(sources: Sources, claims: list[Claim], tables: list[dict] = ()) -> Judgment:
    verdicts, table_kinds = [], {}
    for start in range(0, max(len(claims), bool(tables)), CLAIMS_PER_CALL):
        batch = claims[start:start + CLAIMS_PER_CALL]
        asked_tables = [] if start else list(tables)
        answers = script_host.decide(batch_state(sources, batch) | {"kinds": KINDS} | table_state(asked_tables), claim_questions(len(batch)) | table_questions(asked_tables)).get("answers") or {}
        verdicts += [verdict_of(claim, answers.get(claim_key(index)), claim_key(index)) for index, claim in enumerate(batch)]
        table_kinds |= answered_kinds(asked_tables, answers)
    return Judgment(tuple(verdicts), table_kinds)


def verdict_of(claim: Claim, given: object, key: str) -> Verdict:
    if not isinstance(given, dict):
        raise script_host.HostFailure(f"the decision model gave no answer for {key}")
    verdict = Verdict(claim, str(given.get("choice") or ""), given.get("probabilities") or {})
    if verdict.doubt < CLAIM_THRESHOLD:
        return verdict
    return Verdict(claim, verdict.kind, verdict.probabilities, max(DEFECTS, key=lambda kind: float(verdict.probabilities.get(kind) or 0.0)))


def batch_state(sources: Sources, claims: list[Claim]) -> dict:
    state = {"about": ABOUT, "request": "\n\n".join(sources.request), "claims": {claim_key(index): shown(claim) for index, claim in enumerate(claims)}}
    if sources.runtime_facts:
        state["runtimeFacts"] = sources.runtime_facts
    attachments = [attachment.to_json() for attachment in sources.attachments if attachment.text.strip()]
    return state | ({"attachments": attachments} if attachments else {})


def shown(claim: Claim) -> dict:
    return ({"at": claim.at} if claim.at else {}) | {"text": claim.text} | ({"figures": CALCULATED} if claim.is_calculated else {})


def claim_questions(count: int) -> dict:
    options = {name: name for name in KINDS}
    return {
        claim_key(index): script_host.choice_question(
            f"Which kind of value is claims.{claim_key(index)}? {GUARD} Judge only claims.{claim_key(index)}. The kinds are defined in kinds.", options)
        for index in range(count)
    }


def claim_key(index: int) -> str:
    return f"claim{index}"


def copy_sources(sources: Sources) -> list[str]:
    return [collapsed_space(text) for text in (*sources.request, *(attachment.text for attachment in sources.attachments), *string_values(sources.runtime_facts))]


def is_copied_from(text: str, collapsed_sources: list[str]) -> bool:
    wanted = collapsed_space(text)
    return not wanted or any(occurs_whole(wanted, source) for source in collapsed_sources)


def occurs_whole(wanted: str, source: str) -> bool:
    start = source.find(wanted)
    while start >= 0:
        end = start + len(wanted)
        if not (wanted[0].isdigit() and start > 0 and source[start - 1].isdigit()) and not (wanted[-1].isdigit() and end < len(source) and source[end].isdigit()):
            return True
        start = source.find(wanted, start + 1)
    return False


def collapsed_space(text: str) -> str:
    return " ".join(text.split())


def string_values(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in string_values(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in string_values(item)]
    return []
