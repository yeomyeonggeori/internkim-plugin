from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.source_snapshot import CLAIMS_DIGEST_KEY, RAISED_KEY, file_digest, read_source, write_source
from delivery.claim_sources import EditedFile
from delivery.doubts import Doubt, Doubts, Memory, doubts_about
from delivery.file_units import read_units
from delivery.units import Units
from delivery.written_units import TEMPLATE_ROUTES, carried_units, units_in, written_units
from host import script_host
from host.task_context import Attachment, TaskContext


JUDGED_KEY = "isJudged"
EDITED_KEY = "editedAttachment"


@dataclass(frozen=True)
class Written:
    route: str
    arguments: list[str]
    texts_before: tuple[str, ...] = ()

    @property
    def origin(self) -> Path:
        return Path(self.arguments[0]).expanduser()

    @property
    def texts_it_had(self) -> tuple[str, ...]:
        return tuple(read_units(self.origin).texts) if self.route in TEMPLATE_ROUTES else self.texts_before


def raise_doubts(file_path: Path, context: TaskContext, written: Written) -> Doubts:
    snapshot = read_source(file_path)
    carried, texts_before = carried_units(written.route, file_path, snapshot), written.texts_it_had
    units = written_units(written.route, written.arguments, file_path, texts_before, context)
    edited = edited_file(written.origin, texts_before, carried, snapshot, context) if texts_before else None
    try:
        doubts, is_judged = doubts_about(context, units, carried, snapshot, edited), True
    except (script_host.HostFailure, script_host.HostUnavailable):
        doubts, is_judged = Doubts(), False
    keep_judged(file_path, snapshot | ({EDITED_KEY: edited.attachment_path} if edited else {}), Units.joined([carried, units]), doubts, is_judged)
    return doubts


def edited_file(origin: Path, texts_before: tuple[str, ...], carried: Units, snapshot: dict, context: TaskContext) -> EditedFile:
    copied = next((attachment.path for attachment in context.attachments if attachment.is_at(origin) or holds_texts(attachment, origin, texts_before)), "")
    if copied:
        return EditedFile(origin.name, attachment_path=copied)
    doubted = {doubt.text for doubt in Memory.read().standing_in(carried)}
    return EditedFile(origin.name, "\n".join(text for text in texts_before if text not in doubted), str(snapshot.get(EDITED_KEY) or ""))


def holds_texts(attachment: Attachment, origin: Path, texts: tuple[str, ...]) -> bool:
    path = Path(attachment.path)
    return path.suffix.lower() == origin.suffix.lower() and path.is_file() and tuple(read_units(path).texts) == texts


def keep_judged(file_path: Path, snapshot: dict, units: Units, doubts: Doubts, is_judged: bool) -> None:
    raised = dict.fromkeys([*(snapshot.get(RAISED_KEY) or ()), *(doubt.statement for doubt in doubts.raised)])
    write_source(file_path, snapshot | units.to_json() | {CLAIMS_DIGEST_KEY: file_digest(file_path), JUDGED_KEY: is_judged, RAISED_KEY: list(raised)})


def standing_doubts(file_path: Path, context: TaskContext) -> tuple[Doubt, ...]:
    snapshot = read_source(file_path)
    is_described = snapshot.get(CLAIMS_DIGEST_KEY) == file_digest(file_path)
    units = units_in(snapshot) if is_described else read_units(file_path)
    if is_described and snapshot.get(JUDGED_KEY):
        return Memory.read().standing_in(units)
    try:
        return doubts_about(context, units, Units(), snapshot, None).standing
    except (script_host.HostFailure, script_host.HostUnavailable):
        return ()
