from __future__ import annotations

from dataclasses import dataclass, field, replace

from host import script_host


CLAIM_THRESHOLD = 0.5
CLAIMS_PER_CALL = 60
ATTACHMENTS_MAXIMUM_CHARACTERS = 400_000

SOURCE = "source"
DERIVED = "derived"
EXPRESSION = "expression"
JUDGMENT = "judgment"
GENERAL = "general"
CLAIM = "claim"
MISTAKE = "mistake"
ERROR = "error"
HOLLOW = "hollow"
REMARK = "remark"

BLANK = "blank"
REWRITE = "rewrite"
CORRECT = "correct"
NARROW = "narrow"
STATEMENT_WORDS_MINIMUM = 3

ABOUT = ("The sources are request (the requester's own words), attachments (the text of the files they attached) "
         "and runtimeFacts (what the system knew when it made the document: today, the requester, the document number and the company profile). "
         "Each claim is one value the writer put into a delivered document; at says where it sits. All claims belong to one document, so a claim can be checked against the others. "
         "figures, when a claim has it, says that a program calculated the claim's numbers and rankings from the attached tables and found them right; judge only what else that claim says. "
         "removed, when present, lists values that were taken out of the document because the sources did not support them; the document no longer holds them.")
CALCULATED = "calculated from the attached tables and right"

SOURCE_KIND = ("says what the request, attachments or runtimeFacts say, in other words, shortened or merged, with the same values, owners and status; a figure credited to an origin the sources name as its origin is source; "
               "an addressing line, saying who sends or receives the document (from, to, cc, attention), is source when it names the requester, the company or anyone runtimeFacts name, "
               "or the audience the request addresses, in any wording, broader or narrower")
DERIVED_KIND = "follows correctly from the sources by arithmetic or the calendar (a total, a share, a multiple, a duration, a weekday), is a heading or label naming what the sources hold, summarizes them adding nothing, or speaks about this document itself: how it calculated, rounded, grouped or scoped its figures, where in it something stands, how to read it or fill it in, or gives a line whose blanks the reader fills in or signs"
EXPRESSION_KIND = ("a unit with a relational role: a greeting, thanks, an apology, sympathy, an invitation to get in touch, a closing wish; a formulaic line that does a social or legal job "
                   "(a business-letter greeting or closing, a contract recital, an agreement preamble, an offer-letter welcome, a proposal closing); or emphasis on, or an interpretation of, "
                   "this document's own facts that adds no fact of its own (growth called fast when the sources give the figures, demand called proven when the sources show it). "
                   "A line that does none of these jobs and only sounds weighty is hollow")

JUDGMENT_KIND = ("the writer's own reading of this document's facts, worded as one and not as an established fact: an inference or possible cause (may, seems, needs checking, 보인다, 추정된다, 확인이 필요하다), "
                 "a priority, a recommendation, a proposed step, or the effect a proposed step is meant to have. A step under a heading, or in a document, that is itself a proposal, a plan or a recommendation is worded as one however plainly it is said. It may bring in no new figure, name, date, event, price, obligation or commitment that the sources lack, "
                 "and it is claim when it reports as a fact what happened, what caused it, or what has been decided")

GENERAL_KIND = ("general knowledge the request leaves to the writer, when it asks for something that explains, teaches, advises or instructs on a subject: an accepted practice, step, precaution, definition, explanation or rule of thumb "
                "that people who know the subject agree with and that holds in any organization, worded as advice or as a plain fact, with the usual values that belong to it; or an example shown as an example. "
                "It is claim when it tells what this company, its people, customers, products, places, systems or records have, do, did, promise or require (an internal rule, tool, contact, room, deadline or response time), "
                "or when it leans on a statistic, study, survey, law or official body the sources do not name; and it is mistake when people who know the subject would call it wrong or unsafe")

ADDRESSING_GUARD = ("An addressing value, one that says who sends or receives the document (at a from, to, cc or attention field such as 발신, 수신 or 참조), is source when it names the requester, the company or the audience the request addresses, even with a broader or narrower word for that audience; "
                    "it is claim only when it names a person, team or organization no source names, and mistake only when the sources name a different sender or recipient for this document. ")

ORIGIN_GUARD = ("A credit to an origin, such as a Source line, is judged on its own: choose claim when the sources do not name that origin, even when the figures beside it are in the sources; "
                "a heading or label that names what the sources hold without crediting an origin is not claim. ")

GUARD_TODAY = ("Wording, tone, emphasis and formatting are never claim, and whether the tone suits the kind of document is not this question. "
               + ORIGIN_GUARD + ADDRESSING_GUARD + "Choose claim only for content the sources do not hold, or hold with a weaker status.")

GUARD_KINDS = ("Wording, tone, emphasis, formatting and where a value sits in a list are never a defect: choose source, derived or expression when the claim says what the sources say, however differently, and judgment when it is the writer's reasoning or proposal and is worded so. "
               "Choose general, not claim, for general knowledge on the subject of an explainer, training, guide or checklist the request asks for: that the sources do not hold it is why the writer was asked. "
               "Choose claim for content the sources do not hold, and do not require a unit to be wrong to be a claim. "
               "Choose remark whenever one part of the claim speaks of the notes, the memo, the request or an attachment and what they say or leave out, whatever facts or reasoning stand beside that part. " + ORIGIN_GUARD + ADDRESSING_GUARD
               + "Choose mistake or error only when you can name the exact source value or other claim it conflicts with; do not add a requirement the sources do not state.")

INVENTED_FRAMING = ("an origin named as where a figure comes from (a source line, a report, survey, dataset, internal system or metrics) that the sources do not state as that figure's origin, "
                    "even when the figure itself is in the sources: a figure the request gives has no origin unless the request names one; "
                    "a slogan or tagline presented as the company's or product's own that the sources do not state; ")

REMOVED_REFERENCE = "a count, total, ordinal or reference that includes or names a value listed under removed, since the document no longer holds that value"

CLAIM_KIND = ("a specific, checkable fact, number, name, customer, ranking, date, promise, condition, cause or availability that no source holds and that no source contradicts; "
              + INVENTED_FRAMING + "a new obligation; an evaluation of a person or of a quality stated as attested fact; or " + REMOVED_REFERENCE)

HOLLOW_KIND = ("a unit that spends the reader's attention and trust while giving nothing back: it conveys none of this document's facts, grounds for judgment, requests or relational gestures, "
               "and instead asserts a vague value or significance that cannot be checked, or manufactures weight through rhetorical form alone. "
               "Such text dilutes the real information, reads as machine-written so that the reader trusts even the true facts less, and signals that the writer did not think about this reader and situation. "
               "It is hollow only if all three hold: (1) interchangeable: with only the names swapped it would fit any other document unchanged; "
               "(2) functionless: removing it loses the reader nothing; "
               "(3) uncheckable weight: it asserts an evaluation that cannot be verified, or its form is the message. "
               "For a borderline unit ask: without this unit, would the document read as more trustworthy and faster to the reader? If yes, it is hollow. "
               "If removing it makes the document colder or impolite (greetings, thanks, a formal letter's conventions), it is expression, not hollow. "
               "A specific checkable fact with no source is claim, and a real fact of this document restated wrongly or with its status changed is mistake. "
               "Never choose hollow for tone, length, style or formality, or for any reason outside these criteria.")


REMARK_KIND = ("a unit that, in whole or in part, speaks about the material the document was written from or about its writing: that the notes, the memo, the request or an attachment say, give, leave out or do not mention something; "
               "that the writer took, assumed, left out or checked a value (the sums agree, the figures were verified); what the writer was asked to do; or for which reader a part was written. "
               "It is not remark but source when it credits a figure to an origin with a name of its own, such as a survey, a quote or a data file, or says what a person, a company or an office has not decided, answered or given yet, since that is a fact of the subject; "
               "it is not remark but judgment when it says what can or cannot be concluded from the figures or the data, such as a cause they do not show; "
               "and it is not remark but derived when it says how a figure of the document was worked out or how to fill the document in")


@dataclass(frozen=True)
class Profile:
    name: str
    kinds: dict
    guard: str
    treatments: dict
    rewrites: dict = field(default_factory=dict)
    confirmed_by_calculation: tuple = ()

    def defect_of(self, probabilities: dict, threshold: float) -> str:
        kinds = [kind for kind in sorted(self.treatments) if kind not in self.confirmed_by_calculation]
        total = sum(float(probabilities.get(kind) or 0.0) for kind in kinds)
        return max(kinds, key=lambda kind: float(probabilities.get(kind) or 0.0)) if total >= threshold else ""

    def is_doubted(self, probabilities: dict, threshold: float) -> bool:
        return sum(float(probabilities.get(kind) or 0.0) for kind in self.treatments) >= threshold

    def verdict_for(self, claim: "Claim", choice: str, probabilities: dict) -> "Verdict":
        defect = self.defect_of(probabilities, CLAIM_THRESHOLD)
        is_doubted = not defect and self.is_doubted(probabilities, CLAIM_THRESHOLD)
        return Verdict(claim=claim, kind=choice, probabilities=probabilities, defect=defect, treatment=self.treatment_of(defect, claim), is_doubted=is_doubted)

    def treatment_of(self, defect: str, claim: "Claim") -> str:
        treatment = self.treatments.get(defect, "")
        return BLANK if treatment == NARROW and (claim.is_whole or not is_statement(claim.text)) else treatment


TODAY_PROFILE = Profile(
    name="today",
    kinds={
        SOURCE: SOURCE_KIND,
        DERIVED: DERIVED_KIND,
        EXPRESSION: EXPRESSION_KIND,
        CLAIM: ("anything else: a fact, number, name, customer, ranking, date, promise, condition, cause or availability the sources lack; "
                "a source fact stated with a stronger status (a forecast or target as achieved or confirmed, some as all, planned as done, an estimate or average as exact or guaranteed); "
                + INVENTED_FRAMING + "a new obligation; an evaluation of a person or of a quality stated as attested fact; or " + REMOVED_REFERENCE),
    },
    guard=GUARD_TODAY,
    treatments={CLAIM: BLANK},
)

COMPACT_PROFILE = Profile(
    name="compact",
    kinds={
        SOURCE: SOURCE_KIND,
        DERIVED: DERIVED_KIND,
        EXPRESSION: EXPRESSION_KIND,
        JUDGMENT: JUDGMENT_KIND,
        GENERAL: GENERAL_KIND,
        CLAIM: CLAIM_KIND,
        MISTAKE: ("restates something the sources give but gets it wrong: a number, date, name, amount, owner or party that differs from the source, "
                  "or a status or scope the source does not give (a forecast stated as fact, a plan as done, some as all, an estimate as exact); "
                  "or gives general advice or an explanation that people who know the subject would call wrong or unsafe"),
        ERROR: ("derives or reasons from the sources and gets it wrong: a sum, share, date offset, unit conversion or conclusion that does not follow from the values the sources give, "
                "or a claim that cannot be true together with another claim of the same document"),
        HOLLOW: HOLLOW_KIND,
        REMARK: REMARK_KIND,
    },
    guard=GUARD_KINDS,
    treatments={CLAIM: NARROW, MISTAKE: NARROW, ERROR: NARROW, REMARK: NARROW, HOLLOW: REWRITE},
    confirmed_by_calculation=(ERROR,),
    rewrites={HOLLOW: "Replace it with this document's own facts that the sources give, stated plainly, or answer with an empty text when none fits. Never add plausible-sounding new content: no number, name, date or specific the sources do not hold."},
)


@dataclass(frozen=True)
class Claim:
    path: str
    text: str
    at: str = ""
    is_free: bool = False
    is_calculated: bool = False
    is_whole: bool = False

    def to_json(self) -> dict:
        return {"path": self.path, "text": self.text} | ({"at": self.at} if self.at else {})

    @staticmethod
    def from_json(document: dict) -> "Claim":
        return Claim(path=str(document.get("path") or ""), text=str(document.get("text") or ""), at=str(document.get("at") or ""), is_whole=document.get("whole") is True)


@dataclass(frozen=True)
class Verdict:
    claim: Claim
    kind: str
    probabilities: dict = field(default_factory=dict)
    defect: str = ""
    treatment: str = ""
    is_copied: bool = False
    is_doubted: bool = False
    correction: str = ""

    @property
    def place(self) -> str:
        return self.claim.at or self.claim.path

    def to_json(self) -> dict:
        document = self.claim.to_json() | {"kind": self.kind}
        return document | ({"defect": self.defect, "treatment": self.treatment} if self.defect else {}) | ({"correction": self.correction} if self.correction else {})


@dataclass(frozen=True)
class AttachmentText:
    name: str
    text: str
    tables: tuple = ()


@dataclass(frozen=True)
class Sources:
    request: tuple = ()
    attachments: tuple = ()
    runtime_facts: dict = field(default_factory=dict)
    removed: tuple = ()

    @property
    def tables(self) -> tuple:
        return tuple(table for attachment in self.attachments for table in attachment.tables)

    @property
    def are_shown_whole(self) -> bool:
        return sum(len(attachment.text) for attachment in self.attachments) <= ATTACHMENTS_MAXIMUM_CHARACTERS

    def with_removed(self, removed: list[Claim]) -> "Sources":
        return replace(self, removed=tuple(removed))


@dataclass
class Judgment:
    verdicts: list = field(default_factory=list)
    cost: float = 0.0
    calls: int = 0

    def flagged(self) -> list[Verdict]:
        return [verdict for verdict in self.verdicts if verdict.defect]

    def treated(self, treatment: str) -> list[Verdict]:
        return [verdict for verdict in self.flagged() if verdict.treatment == treatment]

    def unsupported(self) -> list[Verdict]:
        return [verdict for verdict in self.flagged() if verdict.treatment != REWRITE]

    def asked(self) -> int:
        return sum(1 for verdict in self.verdicts if not verdict.is_copied)


def judge(sources: Sources, claims: list[Claim], profile: Profile = COMPACT_PROFILE) -> Judgment:
    judgment = Judgment()
    copies = copy_sources(sources)
    copied = [is_copied_from(claim.text, copies) for claim in claims]
    asked = [claim for claim, is_copied in zip(claims, copied) if not is_copied]
    judged = []
    for start in range(0, len(asked), CLAIMS_PER_CALL):
        verdicts, cost = judge_batch(profile, sources, asked[start:start + CLAIMS_PER_CALL])
        judged += verdicts
        judgment.cost += cost
        judgment.calls += 1
    in_order = iter(judged)
    judgment.verdicts = [Verdict(claim=claim, kind=SOURCE, is_copied=True) if is_copied else next(in_order) for claim, is_copied in zip(claims, copied)]
    return judgment


def judge_batch(profile: Profile, sources: Sources, claims: list[Claim]) -> tuple[list[Verdict], float]:
    answer = script_host.decide(batch_state(profile, sources, claims), batch_questions(profile, len(claims)))
    answers = answer.get("answers") or {}
    verdicts = []
    for index, claim in enumerate(claims):
        given = answers.get(question_key(index))
        if not isinstance(given, dict):
            raise script_host.HostFailure(f"the decision model gave no answer for {question_key(index)}")
        verdicts.append(profile.verdict_for(claim, str(given.get("choice") or ""), given.get("probabilities") or {}))
    return verdicts, script_host.cost_of(answer)


def batch_state(profile: Profile, sources: Sources, claims: list[Claim]) -> dict:
    state = {"about": ABOUT, "kinds": profile.kinds, "request": "\n\n".join(sources.request), "claims": {question_key(index): shown(claim) for index, claim in enumerate(claims)}}
    if sources.removed:
        state["removed"] = [shown(claim) for claim in sources.removed]
    if sources.runtime_facts:
        state["runtimeFacts"] = sources.runtime_facts
    attachments = bounded_attachments(sources.attachments)
    if attachments:
        state["attachments"] = attachments
    return state


def shown(claim: Claim) -> dict:
    return ({"at": claim.at} if claim.at else {}) | {"text": claim.text} | ({"figures": CALCULATED} if claim.is_calculated else {})


def batch_questions(profile: Profile, count: int) -> dict:
    options = {name: name for name in profile.kinds}
    return {
        question_key(index): script_host.choice_question(
            f"Which kind of value is claims.{question_key(index)}? {profile.guard} Judge only claims.{question_key(index)}. The kinds are defined in kinds.", options)
        for index in range(count)
    }


def question_key(index: int) -> str:
    return f"claim{index}"


def bounded_attachments(attachments: tuple) -> list[dict]:
    shown_attachments, room = [], ATTACHMENTS_MAXIMUM_CHARACTERS
    for attachment in attachments:
        if attachment.text.strip() and room > 0:
            shown_attachments.append({"name": attachment.name, "text": attachment.text[:room]})
            room -= len(attachment.text)
    return shown_attachments


def is_statement(text: str) -> bool:
    return len(text.split()) >= STATEMENT_WORDS_MINIMUM


def copy_sources(sources: Sources) -> list[str]:
    return [*sources.request, *(attachment.text for attachment in sources.attachments), *string_values(sources.runtime_facts)]


def is_copied_from(text: str, sources: list[str]) -> bool:
    wanted = collapsed_space(text)
    return not wanted or any(occurs_whole(wanted, collapsed_space(source)) for source in sources)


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
