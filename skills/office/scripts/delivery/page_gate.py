from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil

from core.source_snapshot import file_digest
from deck.deck_decisions import read_state, write_state
from delivery.drawn_file import DrawnFile, DrawnPage, drawn_file
from delivery.measured_defects import Defect, measured_defects
from delivery.page_scores import FlaggedPage, flagged_pages
from delivery.review_images import fitted_picture
from host import script_host
from host.task_context import TaskContext, state_directory


MEMORY_FILE = "drawn-pages.json"
DRAWN_DIRECTORY = "drawn-pages"
ORIGINALS_DIRECTORY = "original-pages"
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


@dataclass
class Memory:
    files: dict[str, dict] = field(default_factory=dict)
    seen: list[str] = field(default_factory=list)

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
    pages: tuple[DrawnPage, ...]

    @property
    def digests(self) -> frozenset:
        return frozenset(page.digest for page in self.pages)


def judged_file(file_path: Path, context: TaskContext) -> Outcome:
    if is_as_received(file_path, context):
        return Outcome()
    drawn = drawn_file(file_path, emptied(directory_for(file_path, DRAWN_DIRECTORY)))
    originals = originals_of(file_path, context)
    memory = Memory.read()
    judged = memory.of(file_path)
    defects = [defect for defect in measured_defects(file_path, drawn) if defect.known_as not in originals.known]
    if defects and judged.defect_refusals < DEFECT_REFUSALS_MAXIMUM:
        judged.defect_refusals += 1
        memory.keep(file_path, judged)
        return Outcome(defect_refusal(file_path, drawn, defects))
    unseen = [page for page in drawn.pages if page.digest not in originals.digests and page.digest not in memory.seen]
    flagged = doubted_pages(unseen, len(drawn.pages), originals, file_path, context) if judged.looks < LOOKS_MAXIMUM else []
    memory.seen += [page.digest for page in unseen]
    judged.looks += bool(flagged)
    memory.keep(file_path, judged)
    return Outcome(shown_refusal(file_path, flagged)) if flagged else Outcome(notes=remaining_notes(defects))


def is_as_received(file_path: Path, context: TaskContext) -> bool:
    digest = file_digest(file_path)
    return any(file_digest(path) == digest for path in attached_files(file_path, context))


def attached_files(file_path: Path, context: TaskContext) -> list[Path]:
    paths = [Path(attachment.path).expanduser() for attachment in context.attachments if attachment.path]
    return [path for path in paths if path.suffix.lower() == file_path.suffix.lower() and path.is_file()]


def originals_of(file_path: Path, context: TaskContext) -> Originals:
    drawn = {original: drawn_file(original, emptied(directory_for(original, ORIGINALS_DIRECTORY))) for original in attached_files(file_path, context)}
    known = frozenset(defect.known_as for original, pages in drawn.items() for defect in measured_defects(original, pages))
    return Originals(known, tuple(page for pages in drawn.values() for page in pages.pages))


def defect_refusal(file_path: Path, drawn: DrawnFile, defects: list[Defect]) -> Refusal:
    named = "; ".join(dict.fromkeys(f"{defect.place}: {defect.told}" for defect in defects[:DEFECTS_NAMED_MAXIMUM]))
    more = f"; and {len(defects) - DEFECTS_NAMED_MAXIMUM} more" if len(defects) > DEFECTS_NAMED_MAXIMUM else ""
    pages = [page for page in drawn.pages if page.number in {defect.page for defect in defects}]
    advice = "Correct it where the file is made and deliver again." if pages else f"Run check on {file_path.name}: its issues carry the operations that correct this. Then deliver again."
    return Refusal(f"{file_path.name} was not delivered, because part of it cannot be read. {named}{more}. {advice}{pictures_told(pages)}", kept_pictures(file_path, pages))


def doubted_pages(pages: list[DrawnPage], page_total: int, originals: Originals, file_path: Path, context: TaskContext) -> list[FlaggedPage]:
    request, extension = "\n".join(context.request), file_path.suffix.lower()
    try:
        flagged = flagged_pages(pages, page_total, request, extension)
        already = {kind for page in flagged_pages(list(originals.pages), len(originals.pages), request, extension) for kind in page.scores} if flagged else set()
    except script_host.HostUnavailable:
        return []
    kept = [page.without(already) for page in flagged]
    return sorted((page for page in kept if page.scores), key=lambda page: -page.highest)


def shown_refusal(file_path: Path, flagged: list[FlaggedPage]) -> Refusal:
    shown, others = flagged[:PICTURES_MAXIMUM], flagged[PICTURES_MAXIMUM:]
    pages = [found.page for found in shown]
    more = f" It doubts {len(others)} more pages the same way: {', '.join(str(found.page.number) for found in others)}." if others else ""
    text = (f"{file_path.name} was not delivered yet. A reviewer looked at its drawn pages and doubts these, with how sure it is: {'; '.join(found.told() for found in shown)}.{more}{pictures_told(pages)} "
            "Look at each picture. Where you see the problem, correct it where the file is made and deliver again. Where the page is right as it is, leave it. When none needs a change, deliver the same file again and it goes out.")
    return Refusal(text, kept_pictures(file_path, pages))


def pictures_told(pages: list[DrawnPage]) -> str:
    shown = pages[:PICTURES_MAXIMUM]
    return " Pictures, in order: " + ", ".join(f"page {page.number}" for page in shown) + "." if shown else ""


def kept_pictures(file_path: Path, pages: list[DrawnPage]) -> tuple[str, ...]:
    return tuple(str(fitted_picture(page.image)) for page in pages[:PICTURES_MAXIMUM])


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
