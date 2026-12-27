from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import json
from pathlib import Path

from core.skill_paths import ASSETS_PATH
from delivery.drawn_file import DrawnFile, DrawnPage
from delivery.review_images import clear_image
from host import script_host
from pdf.place import Place


REVIEW = json.loads((ASSETS_PATH / "page-review.json").read_text(encoding="utf-8"))
KINDS, LIMIT, CORRECTION = REVIEW["kinds"], REVIEW["limit"], REVIEW["correction"]
WORSE = "worse"
PLACE_SUFFIX = ".place"
MAXIMUM_PARALLEL_CALLS = 8
QUOTE_LENGTH = 60
QUOTED_SHARE = 0.25
QUOTED_GAP = 0.02


@dataclass(frozen=True)
class Finding:
    kind: str
    told: str
    place: Place | None = None

    def is_at(self, other: "Finding") -> bool:
        return self.place is not None and other.place is not None and self.place.shared_area(other.place) > 0


@dataclass(frozen=True)
class PageQuestions:
    pictures: dict[str, DrawnPage]
    position: str
    questions: dict[str, dict]


@dataclass(frozen=True)
class JudgedPage:
    page: DrawnPage
    findings: tuple[Finding, ...]
    answers: dict[str, float]

    @property
    def kinds(self) -> set[str]:
        return {finding.kind for finding in self.findings}

    @property
    def highest(self) -> float:
        return max((self.answers.get(finding.kind, 1.0) for finding in self.findings), default=0.0)

    def without(self, kinds: set[str]) -> "JudgedPage":
        return replace(self, findings=tuple(finding for finding in self.findings if finding.kind not in kinds))

    def with_worse(self, findings: list[Finding]) -> "JudgedPage":
        return replace(self, findings=(*self.findings, *(worse for worse in findings if not any(worse.is_at(finding) for finding in self.findings))))


def judged_pages(drawn: DrawnFile, pages: list[DrawnPage], extension: str) -> list[JudgedPage]:
    questions = questions_for(extension)
    answered = answers_to([PageQuestions({"page": page}, position_of(page, drawn), questions) for page in pages])
    return [judged_page(drawn, page, answers) for page, answers in zip(pages, answered)]


def worse_pages(drawn: DrawnFile, pages: list[DrawnPage], before: dict[int, DrawnPage]) -> dict[int, list[Finding]]:
    questions, compared = asked_with_place(WORSE, CORRECTION), [page for page in pages if page.number in before]
    answered = answers_to([PageQuestions({"before": before[page.number], "after": page}, position_of(page, drawn), questions) for page in compared])
    return {page.number: [finding_from(drawn, page, answers, WORSE, CORRECTION["name"])] for page, answers in zip(compared, answered) if probability_of(answers, WORSE) >= CORRECTION["limit"]}


def questions_for(extension: str) -> dict[str, dict]:
    asked = {kind: entry for kind, entry in KINDS.items() if extension not in entry.get("notFor", ())}
    return {name: question for kind, entry in asked.items() for name, question in asked_with_place(kind, entry).items()}


def asked_with_place(kind: str, entry: dict) -> dict[str, dict]:
    question = {kind: script_host.yes_no_question(entry["instructions"], entry["yes"], entry["no"])}
    return question | ({kind + PLACE_SUFFIX: script_host.box_question(entry["where"])} if "where" in entry else {})


def judged_page(drawn: DrawnFile, page: DrawnPage, answers: dict) -> JudgedPage:
    probabilities = {kind: probability_of(answers, kind) for kind in KINDS if kind in answers}
    return JudgedPage(page, tuple(finding_from(drawn, page, answers, kind, KINDS[kind]["name"]) for kind, probability in probabilities.items() if probability >= LIMIT), probabilities)


def position_of(page: DrawnPage, drawn: DrawnFile) -> str:
    return f"{page.number} of {len(drawn.pages)}"


def answers_to(asked: list[PageQuestions]) -> list[dict]:
    with ThreadPoolExecutor(max_workers=MAXIMUM_PARALLEL_CALLS) as pool:
        return list(pool.map(answers_about, asked))


def answers_about(asked: PageQuestions) -> dict:
    images = [clear_image(page.image, name) for name, page in asked.pictures.items()]
    return script_host.decide({"page": asked.position}, asked.questions, images).get("answers") or {}


def probability_of(answers: dict, kind: str) -> float:
    return round(float((answers.get(kind) or {}).get("noul") or 0.0), 2)


def finding_from(drawn: DrawnFile, page: DrawnPage, answers: dict, kind: str, name: str) -> Finding:
    place = place_from((answers.get(kind + PLACE_SUFFIX) or {}).get("box"))
    quote = quoted_at(drawn.pdf, page.number, place) if place else ""
    return Finding(kind, f'{name}: "{quote}"' if quote else name, place)


def place_from(box: dict | None) -> Place | None:
    return Place(*(float(box[side]) for side in ("left", "top", "right", "bottom"))) if box else None


def quoted_at(pdf_path: Path, number: int, place: Place) -> str:
    from pdf.set_texts import set_texts

    texts = set_texts(pdf_path, number)
    under = [text for text in texts if text.place.shared_area(place) > QUOTED_SHARE * min(text.place.width * text.place.height, place.width * place.height)]
    beside = [text for text in texts if text.place.gap_to(place) <= QUOTED_GAP]
    quote = " ".join(text.text for text in under or sorted(beside, key=lambda text: text.place.gap_to(place))[:1])
    return quote if len(quote) <= QUOTE_LENGTH else quote[:QUOTE_LENGTH].rstrip() + "…"
