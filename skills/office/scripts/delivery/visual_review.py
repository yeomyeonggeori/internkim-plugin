from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
from pathlib import Path
import time
from typing import Callable, Protocol

from delivery.office_deck import OfficeDeck, RebuildError
from delivery.review_images import IMAGE_MEDIA_TYPE, fit_image
from delivery.review_manifest import Manifest, ManifestError, Slide
from host import script_host


QUESTION_KEY = "visual_defect"
MAXIMUM_PARALLEL_CALLS = 16
MAXIMUM_REFUSAL_CHARACTERS = 1500

CLEAN = "clean"
FIXED = "fixed"
LEFTOVERS = "leftovers"
REVIEW_FAILED = "review_failed"
UNAVAILABLE = "unavailable"

REPAIR_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["page", "change"], "properties": {"page": {"type": "string", "description": "the page's whole corrected outline entry, as JSON"}, "change": {"type": "string"}}}
KEPT_FIELDS = ("title", "table", "chart", "drawing", "photo")


class Deck(Protocol):
    def manifest(self) -> Manifest: ...

    def image(self, path: str) -> bytes: ...

    def rebuild(self, replacements: dict[int, str]) -> Manifest: ...


@dataclass
class Assessment:
    probabilities: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    measured: tuple = ()
    error: str = ""
    cost: float = 0.0
    is_asked: bool = False

    def is_flagged(self) -> bool:
        return bool(self.findings or self.measured)

    def kinds(self) -> list[str]:
        return [finding["kind"] for finding in self.findings]


@dataclass
class Attempt:
    page: str = ""
    change: str = ""
    problem: str = ""
    cost: float = 0.0
    is_asked: bool = False

    def is_accepted(self) -> bool:
        return not self.problem


@dataclass
class VisualReview:
    file: str
    rounds_used: int = 0
    fixed: list = field(default_factory=list)
    given_up: list = field(default_factory=list)
    leftovers: list = field(default_factory=list)
    text_changed: list = field(default_factory=list)
    cost: float = 0.0
    calls: int = 0
    outcome: str = ""
    detail: str = ""

    def to_json(self) -> dict:
        document = {"file": self.file, "roundsUsed": self.rounds_used, "costUSD": round(self.cost, 6), "calls": self.calls, "outcome": self.outcome}
        optional = {"fixed": self.fixed, "givenUp": self.given_up, "leftovers": self.leftovers, "textChanged": self.text_changed, "detail": self.detail}
        return document | {name: value for name, value in optional.items() if value}


def review_deck(file_path: Path, snapshot: dict, deadline: float) -> VisualReview:
    return run_review(OfficeDeck(Path(file_path), snapshot), Path(file_path).name, deadline)


def run_review(deck: Deck, file_name: str, deadline: float) -> VisualReview:
    review = VisualReview(file=file_name)
    loop = None
    try:
        loop = ReviewLoop(deck)
        loop.run(deadline)
    except script_host.HostUnavailable as unavailable:
        review.outcome, review.detail = UNAVAILABLE, str(unavailable)
        record_loop(review, loop)
        return review
    except (ManifestError, RebuildError, OSError) as failure:
        record_loop(review, loop)
        review.outcome, review.detail = REVIEW_FAILED, str(failure)
        return review
    record_loop(review, loop)
    review.outcome = LEFTOVERS if review.leftovers else FIXED if review.fixed else CLEAN
    return review


def record_loop(review: VisualReview, loop: "ReviewLoop | None") -> None:
    if loop is None:
        return
    report = loop.report()
    review.rounds_used = report["roundsUsed"]
    review.fixed = report["fixed"]
    review.given_up = report["givenUp"]
    review.text_changed = report["textChanged"]
    review.leftovers = report["leftovers"]
    review.cost, review.calls = loop.cost, loop.calls


class ReviewLoop:
    def __init__(self, deck: Deck):
        self.deck = deck
        self.manifest = deck.manifest()
        self.first_pages = self.manifest.pages_by_number()
        self.assessments: dict[int, Assessment] = {}
        self.fix_problems: dict[int, str] = {}
        self.changes: dict[int, str] = {}
        self.given_up: set[int] = set()
        self.refusals: dict[int, str] = {}
        self.rounds_used = 0
        self.cost = 0.0
        self.calls = 0

    def run(self, deadline: float) -> None:
        self.record_reviews(review_slides(self.deck, self.manifest, list(self.manifest.slides)))
        while self.rounds_used < self.manifest.rounds and self.candidates() and time.monotonic() <= deadline:
            self.fix_round()

    def count(self, cost: float) -> None:
        self.cost += cost
        self.calls += 1

    def record_reviews(self, reviews: dict[int, Assessment]) -> None:
        for number, assessment in reviews.items():
            self.count_assessment(assessment)
            self.assessments[number] = assessment

    def count_assessment(self, assessment: Assessment) -> None:
        if assessment.is_asked:
            self.count(assessment.cost)

    def candidates(self) -> list[Slide]:
        return [slide for slide in self.manifest.slides if self.assessment(slide.number).is_flagged() and slide.number not in self.given_up]

    def assessment(self, number: int) -> Assessment:
        return self.assessments.get(number) or Assessment()

    def fix_round(self) -> None:
        self.rounds_used += 1
        candidates = self.candidates()
        attempts = in_parallel(candidates, lambda slide: fix_slide(self.deck, self.manifest.fixer_instructions, slide, self.assessment(slide.number), self.refusals.get(slide.number, "")))
        replacements = self.accepted_replacements(candidates, attempts)
        if not replacements:
            return
        previous = self.manifest
        rebuilt, applied = self.rebuilt_with(replacements)
        if not applied:
            return
        self.manifest = rebuilt
        reviews = review_slides(self.deck, rebuilt, rebuilt.slides_numbered(applied))
        self.settle(previous, attempts, candidates, reviews)

    def accepted_replacements(self, candidates: list[Slide], attempts: list[Attempt]) -> dict[int, str]:
        replacements = {}
        for slide, attempt in zip(candidates, attempts):
            if attempt.is_asked:
                self.count(attempt.cost)
            self.fix_problems[slide.number] = attempt.problem
            if attempt.is_accepted():
                replacements[slide.number] = attempt.page
        return replacements

    def rebuilt_with(self, replacements: dict[int, str]) -> tuple[Manifest, dict[int, str]]:
        try:
            return self.deck.rebuild(replacements), replacements
        except RebuildError as refusal:
            if len(replacements) == 1:
                self.refuse(replacements, refusal)
                return self.manifest, {}
        applied, rebuilt = {}, self.manifest
        for number in sorted(replacements):
            single = {number: replacements[number]}
            try:
                rebuilt = self.deck.rebuild(single)
            except RebuildError as refusal:
                self.refuse(single, refusal)
                continue
            applied[number] = replacements[number]
        return rebuilt, applied

    def refuse(self, replacements: dict[int, str], refusal: Exception) -> None:
        text = str(refusal)[:MAXIMUM_REFUSAL_CHARACTERS]
        for number in replacements:
            self.fix_problems[number] = "the deck rebuild refused the rewrite: " + text
            self.refusals[number] = text

    def settle(self, previous: Manifest, attempts: list[Attempt], candidates: list[Slide], reviews: dict[int, Assessment]) -> None:
        changes = {slide.number: attempt.change for slide, attempt in zip(candidates, attempts)}
        previous_pages = previous.pages_by_number()
        restorations = {}
        for number, review in reviews.items():
            self.count_assessment(review)
            if is_improved(self.assessment(number), review):
                self.assessments[number] = review
                self.changes[number] = changes.get(number, "")
                continue
            restorations[number] = previous_pages[number]
            self.given_up.add(number)
        if not restorations:
            return
        try:
            self.manifest = self.deck.rebuild(restorations)
        except RebuildError as failure:
            raise RebuildError(f"restore the slides whose fix did not help: {failure}") from failure

    def report(self) -> dict:
        report = {"roundsUsed": self.rounds_used, "slides": [], "fixed": [], "givenUp": [], "leftovers": [], "textChanged": []}
        for slide in self.manifest.slides:
            assessment = self.assessment(slide.number)
            report["slides"].append(slide_report(slide.number, assessment, self.fix_problems.get(slide.number, "")))
            if assessment.is_flagged():
                report["leftovers"].append(leftover_of(slide.number, assessment))
            if slide.number in self.given_up:
                report["givenUp"].append(slide.number)
            if slide.number in self.changes:
                report["fixed"].append({"number": slide.number, "change": self.changes[slide.number]})
            if self.first_pages.get(slide.number, "") != slide.page:
                report["textChanged"].append(slide.number)
        return report


def slide_report(number: int, assessment: Assessment, fix_problem: str) -> dict:
    return {"number": number, "findings": assessment.findings, "measured": [defect.get("code", "") for defect in assessment.measured], "error": assessment.error or fix_problem}


def leftover_of(number: int, assessment: Assessment) -> dict:
    leftover = {"number": number}
    kinds = assessment.kinds()
    codes = [defect.get("code", "") for defect in assessment.measured]
    return leftover | ({"findings": kinds} if kinds else {}) | ({"measured": codes} if codes else {})


def is_improved(before: Assessment, after: Assessment) -> bool:
    if after.error or len(after.measured) > len(before.measured):
        return False
    if not before.findings:
        return len(after.measured) < len(before.measured)
    kinds = before.kinds()
    if has_new_kind(before, after):
        return False
    after_probability, before_probability = highest_probability(after.probabilities, kinds), highest_probability(before.probabilities, kinds)
    return after_probability < before_probability or len(after.measured) < len(before.measured) and after_probability <= before_probability


def has_new_kind(before: Assessment, after: Assessment) -> bool:
    previous = set(before.kinds())
    return any(kind not in previous for kind in after.kinds())


def highest_probability(probabilities: dict, kinds: list[str]) -> float:
    return max((float(probabilities.get(kind) or 0.0) for kind in kinds), default=0.0)


def in_parallel(items: list, work: Callable) -> list:
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=MAXIMUM_PARALLEL_CALLS) as pool:
        return list(pool.map(work, items))


def review_slides(deck: Deck, manifest: Manifest, slides: list[Slide]) -> dict[int, Assessment]:
    assessments = in_parallel(slides, lambda slide: review_slide(deck, manifest, slide))
    return {slide.number: assessment for slide, assessment in zip(slides, assessments)}


def review_slide(deck: Deck, manifest: Manifest, slide: Slide) -> Assessment:
    try:
        image = fitted_render(deck, slide.image)
    except (OSError, ValueError) as failure:
        return Assessment(measured=slide.measured, error=str(failure))
    question = {QUESTION_KEY: manifest.question.asked()}
    try:
        response = script_host.decide(slide.state, question, [image])
    except script_host.HostFailure as failure:
        return Assessment(measured=slide.measured, error=f"decision model: {failure}", is_asked=True)
    answer = (response.get("answers") or {}).get(QUESTION_KEY)
    if not isinstance(answer, dict):
        return Assessment(measured=slide.measured, error=f"the decision model gave no answer for {QUESTION_KEY}", cost=script_host.cost_of(response), is_asked=True)
    probabilities = answer.get("probabilities") or {}
    return Assessment(probabilities=probabilities, findings=flagged_findings(manifest, probabilities), measured=slide.measured, cost=script_host.cost_of(response), is_asked=True)


def flagged_findings(manifest: Manifest, probabilities: dict) -> list[dict]:
    findings = []
    for kind, meaning in manifest.question.options.items():
        probability = float(probabilities.get(kind) or 0.0)
        if kind != manifest.question.clean_option and probability >= manifest.threshold_for(kind):
            findings.append({"kind": kind, "probability": probability, "meaning": meaning})
    return sorted(findings, key=lambda finding: (-finding["probability"], finding["kind"]))


def fix_slide(deck: Deck, instructions: str, slide: Slide, assessment: Assessment, refusal: str) -> Attempt:
    try:
        render = deck.image(slide.image)
    except OSError as failure:
        return Attempt(problem=f"read the render: {failure}")
    try:
        response = script_host.generate(repair_prompt(slide, assessment, refusal), REPAIR_SCHEMA, system=instructions, images=[script_host.Image(IMAGE_MEDIA_TYPE, render)])
    except (script_host.HostFailure, script_host.HostUnavailable) as failure:
        return Attempt(problem=f"language model: {failure}", is_asked=True)
    repair = response.get("answer")
    cost = script_host.cost_of(response)
    if not isinstance(repair, dict) or not isinstance(repair.get("page"), str) or not isinstance(repair.get("change"), str):
        return Attempt(problem=f"the repair is not the requested JSON: {repair!r}", cost=cost, is_asked=True)
    return Attempt(page=repair["page"], change=repair["change"], problem=rejection_reason(slide.page, repair["page"]), cost=cost, is_asked=True)


def repair_prompt(slide: Slide, assessment: Assessment, refusal: str) -> str:
    payload = {"facts": slide.state, "reviewerFindings": assessment.findings, "measuredDefects": list(assessment.measured), "page": slide.page}
    if refusal:
        payload["refusedLastTime"] = refusal
    return json.dumps(payload, ensure_ascii=False)


def rejection_reason(original: str, rewrite: str) -> str:
    before, after = json.loads(original), page_entry(rewrite)
    if after is None:
        return "the rewrite is not one JSON object"
    if after == before:
        return "the rewrite changes nothing"
    changed = [name for name in KEPT_FIELDS if without_reading(before.get(name)) != without_reading(after.get(name))]
    if changed:
        return f"the rewrite changes {', '.join(changed)}, which only the request may change"
    added = [name for name, value in after.items() if name not in before or not is_cut_from(before[name], value)]
    return f"the rewrite adds, rewords or moves words in {', '.join(added)}, and it may only take words out" if added else ""


def page_entry(text: str) -> dict | None:
    try:
        entry = json.loads(text)
    except json.JSONDecodeError:
        return None
    return entry if isinstance(entry, dict) else None


def without_reading(value: object) -> object:
    return {name: part for name, part in value.items() if name != "reading"} if isinstance(value, dict) else value


def is_cut_from(whole: object, kept: object) -> bool:
    if isinstance(whole, dict) and isinstance(kept, dict):
        return all(name in whole and is_cut_from(whole[name], part) for name, part in kept.items())
    if isinstance(whole, list) and isinstance(kept, list):
        remaining = iter(whole)
        return all(any(is_cut_from(part, one) for part in remaining) for one in kept)
    return isinstance(whole, str) and isinstance(kept, str) and collapsed(kept) in collapsed(whole)


def collapsed(text: str) -> str:
    return " ".join(text.split())


def fitted_render(deck: Deck, path: str) -> script_host.Image:
    try:
        render = deck.image(path)
    except OSError as failure:
        raise OSError(f"read the render: {failure}") from failure
    try:
        return fit_image(render)
    except ValueError as failure:
        raise ValueError(f"fit the render: {failure}") from failure
