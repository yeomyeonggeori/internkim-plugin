from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil

from core.source_snapshot import file_digest
from deck.deck_decisions import read_state, write_state
from delivery.drawn_file import DrawnFile, DrawnPage, drawn_file
from delivery.measured_defects import WORKBOOK_EXTENSION, Defect, measured_defects
from delivery.page_changes import counterparts, earlier_drawing, kept_drawing, sizes_overturned
from delivery.page_findings import KINDS, WORSE, JudgedPage, judged_pages, worse_pages
from delivery.review_images import fitted_picture
from host import script_host
from host.task_context import TaskContext, state_directory


MEMORY_FILE = "drawn-pages.json"
DRAWN_DIRECTORY = "drawn-pages"
ORIGINALS_DIRECTORY = "original-pages"
REFUSED_DIRECTORY = "refused-pages"
DEFECT_REFUSALS_MAXIMUM = 3
LOOKS_MAXIMUM = 2
DEFECTS_NAMED_MAXIMUM = 8
PICTURES_MAXIMUM = 6


@dataclass(frozen=True)
class Refusal:
    text: str
    pictures: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcome:
    refusal: Refusal | None = None
    notes: tuple[str, ...] = ()


@dataclass
class FileMemory:
    defect_refusals: int = 0
    looks: int = 0
    told: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Memory:
    files: dict[str, dict] = field(default_factory=dict)
    seen: dict[str, dict[str, float]] = field(default_factory=dict)

    @staticmethod
    def read() -> "Memory":
        return Memory(**(read_state(MEMORY_FILE) or {}))

    def of(self, file_path: Path) -> FileMemory:
        return FileMemory(**(self.files.get(str(file_path.resolve())) or {}))

    def keep(self, file_path: Path, file_memory: FileMemory) -> None:
        self.files[str(file_path.resolve())] = vars(file_memory)
        write_state(MEMORY_FILE, vars(self))


@dataclass(frozen=True)
class Originals:
    known: frozenset
    drawings: tuple[DrawnFile, ...]

    @property
    def digests(self) -> frozenset:
        return frozenset(page.digest for drawn in self.drawings for page in drawn.pages)

    def kinds(self, extension: str) -> set[str]:
        return {kind for drawn in self.drawings for page in judged_pages(drawn, list(drawn.pages), extension) for kind in page.kinds}


@dataclass(frozen=True)
class Correction:
    earlier: DrawnFile | None
    before: dict[int, DrawnPage]
    told: dict[str, list[str]]

    @staticmethod
    def since(directory: Path, drawn: DrawnFile, told: dict[str, list[str]]) -> "Correction":
        earlier = earlier_drawing(directory)
        return Correction(earlier, counterparts(earlier, drawn) if earlier else {}, told)

    def kinds_told(self, page: DrawnPage) -> list[str]:
        return self.told.get(str(self.before[page.number].number), []) if page.number in self.before else []


def judged_file(file_path: Path, context: TaskContext) -> Outcome:
    if is_as_received(file_path, context):
        return Outcome()
    drawn = drawn_file(file_path, emptied(directory_for(file_path, DRAWN_DIRECTORY)))
    originals = originals_of(file_path, context)
    memory = Memory.read()
    judged = memory.of(file_path)
    defects = [defect for defect in measured_defects(file_path, drawn) if defect.known_as not in originals.known]
    if defects and judged.defect_refusals < DEFECT_REFUSALS_MAXIMUM:
        judged.defect_refusals, judged.told = judged.defect_refusals + 1, {}
        refusal = defect_refusal(file_path, drawn, defects)
    else:
        refusal = page_refusal(file_path, drawn, originals, memory, judged) if judged.looks < LOOKS_MAXIMUM else None
    memory.keep(file_path, judged)
    if refusal is None:
        return Outcome(notes=remaining_notes(defects))
    kept_drawing(drawn, emptied(directory_for(file_path, REFUSED_DIRECTORY)))
    return Outcome(refusal)


def page_refusal(file_path: Path, drawn: DrawnFile, originals: Originals, memory: Memory, judged: FileMemory) -> Refusal | None:
    unseen = [page for page in drawn.pages if page.digest not in originals.digests and page.digest not in memory.seen]
    correction = Correction.since(directory_for(file_path, REFUSED_DIRECTORY), drawn, judged.told)
    looked_at = reviewed_pages(drawn, unseen, correction, originals, file_path.suffix.lower())
    memory.seen |= {page.page.digest: page.answers for page in looked_at}
    doubted = sorted((page for page in looked_at if page.findings), key=lambda page: -page.highest)
    if not doubted:
        return None
    judged.looks, judged.told = judged.looks + 1, {str(page.page.number): sorted(page.kinds) for page in doubted}
    return shown_refusal(file_path, doubted, correction, corrected_since(looked_at, correction))


def is_as_received(file_path: Path, context: TaskContext) -> bool:
    digest = file_digest(file_path)
    return any(file_digest(path) == digest for path in attached_files(file_path, context))


def attached_files(file_path: Path, context: TaskContext) -> list[Path]:
    paths = [Path(attachment.path).expanduser() for attachment in context.attachments if attachment.path]
    return [path for path in paths if path.suffix.lower() == file_path.suffix.lower() and path.is_file()]


def originals_of(file_path: Path, context: TaskContext) -> Originals:
    drawn = {original: drawn_file(original, emptied(directory_for(original, ORIGINALS_DIRECTORY))) for original in attached_files(file_path, context)}
    known = frozenset(defect.known_as for original, pages in drawn.items() for defect in measured_defects(original, pages))
    return Originals(known, tuple(drawn.values()))


def defect_refusal(file_path: Path, drawn: DrawnFile, defects: list[Defect]) -> Refusal:
    named = "; ".join(dict.fromkeys(f"{defect.place}: {defect.told}" for defect in defects[:DEFECTS_NAMED_MAXIMUM]))
    more = f"; and {len(defects) - DEFECTS_NAMED_MAXIMUM} more" if len(defects) > DEFECTS_NAMED_MAXIMUM else ""
    pages = [page for page in drawn.pages if page.number in {defect.page for defect in defects}]
    advice = "Correct it where the file is made and deliver again." if pages else f"Run check on {file_path.name}: its issues carry the operations that correct this. Then deliver again."
    return Refusal(f"{file_path.name} was not delivered, because part of it cannot be read. {named}{more}. {advice}{pictures_told(pages)}", tuple(str(fitted_picture(page.image, [])) for page in pages[:PICTURES_MAXIMUM]))


def reviewed_pages(drawn: DrawnFile, pages: list[DrawnPage], correction: Correction, originals: Originals, extension: str) -> list[JudgedPage]:
    compared = [page for page in pages if page.number in correction.before and extension != WORKBOOK_EXTENSION]
    overturned = {page.number: sizes_overturned(correction.earlier, correction.before[page.number], drawn, page) for page in compared}
    return [page.with_worse(overturned.get(page.page.number, [])) for page in pages_asked_about(drawn, pages, correction, originals, extension)]


def pages_asked_about(drawn: DrawnFile, pages: list[DrawnPage], correction: Correction, originals: Originals, extension: str) -> list[JudgedPage]:
    try:
        judged = judged_pages(drawn, pages, extension)
        already = originals.kinds(extension) if any(page.findings for page in judged) else set()
        worse = worse_pages(drawn, pages, correction.before)
    except (script_host.HostFailure, script_host.HostUnavailable):
        return [JudgedPage(page, (), {}) for page in pages]
    return [page.without(already).with_worse(worse.get(page.page.number, [])) for page in judged]


def corrected_since(looked_at: list[JudgedPage], correction: Correction) -> list[str]:
    gone = [(page.page.number, [KINDS[kind]["name"] for kind in correction.kinds_told(page.page) if kind in KINDS and kind not in page.kinds]) for page in looked_at]
    return [f"page {number}: {', '.join(names)}" for number, names in gone if names]


def shown_refusal(file_path: Path, doubted: list[JudgedPage], correction: Correction, corrected: list[str]) -> Refusal:
    shown, others = doubted[:PICTURES_MAXIMUM], doubted[PICTURES_MAXIMUM:]
    told = "; ".join(told_page(page, correction) for page in shown)
    more = f" It doubts {len(others)} more pages the same way: {', '.join(str(page.page.number) for page in others)}." if others else ""
    since = f" Your last correction settled {'; '.join(corrected)}." if corrected else ""
    text = (f"{file_path.name} was not delivered yet. A reviewer looked at its drawn pages and doubts these: {told}.{more}{since}{pictures_told([page.page for page in shown])} "
            "A red outline on a picture marks the place and is not in the file. Look at each picture. Where you see the problem, correct it where the file is made and deliver again. "
            "Correct how the page is laid out, set or spaced, and add no text that nobody gave: open space is better than a sentence made up to fill it. "
            "Where the page is right as it is, leave it. When none needs a change, deliver the same file again and it goes out.")
    return Refusal(text, tuple(str(fitted_picture(page.page.image, [finding.place for finding in page.findings if finding.place])) for page in shown))


def told_page(page: JudgedPage, correction: Correction) -> str:
    before = correction.kinds_told(page.page)
    return f"page {page.page.number}: " + ", ".join(f"still {finding.told}" if finding.kind in before and finding.kind != WORSE else finding.told for finding in page.findings)


def pictures_told(pages: list[DrawnPage]) -> str:
    shown = pages[:PICTURES_MAXIMUM]
    return " Pictures, in order: " + ", ".join(f"page {page.number}" for page in shown) + "." if shown else ""


def remaining_notes(defects: list[Defect]) -> tuple[str, ...]:
    if not defects:
        return ()
    named = "; ".join(dict.fromkeys(f"{defect.place}: {defect.told}" for defect in defects[:DEFECTS_NAMED_MAXIMUM]))
    return (f"this still cannot be read in the file after {DEFECT_REFUSALS_MAXIMUM} corrections, so the reply says so: {named}",)


def directory_for(file_path: Path, part: str) -> Path:
    return (state_directory() or file_path.parent) / part / file_path.name


def emptied(directory: Path) -> Path:
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    return directory
