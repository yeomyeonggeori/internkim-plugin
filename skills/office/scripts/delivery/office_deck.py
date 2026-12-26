from __future__ import annotations

import json
from pathlib import Path
import subprocess

from core.source_snapshot import SOURCE_SUFFIX
from delivery.nested_office import OFFICE_ENTRY, run_nested
from delivery.review_manifest import Manifest, ManifestError, parse_manifest


REBUILD_TIMEOUT_SECONDS = 180


class RebuildError(Exception):
    pass


class OfficeDeck:
    def __init__(self, file_path: Path, snapshot: dict, office_entry: Path = OFFICE_ENTRY):
        self.file_path = file_path
        self.snapshot = snapshot
        self.office_entry = office_entry

    def manifest(self) -> Manifest:
        return parse_manifest(Path(self.snapshot["visualReview"]).read_text(encoding="utf-8"))

    def image(self, path: str) -> bytes:
        return Path(path).read_bytes()

    def rebuild(self, replacements: dict[int, str]) -> Manifest:
        try:
            return self.rebuilt_with(replacements)
        except (ManifestError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as failure:
            raise RebuildError(str(failure)) from failure

    def rebuilt_with(self, replacements: dict[int, str]) -> Manifest:
        words = rebuild_words(self.snapshot)
        outline_path = Path(self.manifest().source)
        original = outline_path.read_bytes()
        outline_path.write_text(with_pages(original, replacements), encoding="utf-8")
        try:
            failure = self.run_office(words)
        except subprocess.TimeoutExpired:
            outline_path.write_bytes(original)
            raise
        if failure:
            outline_path.write_bytes(original)
            raise RebuildError("the deck rebuild failed: " + failure)
        return self.rebuilt_manifest()

    def run_office(self, words: list[str]) -> str:
        completed = run_nested(words, self.office_entry, REBUILD_TIMEOUT_SECONDS)
        return "" if completed.returncode == 0 else rebuild_failure(completed)

    def rebuilt_manifest(self) -> Manifest:
        snapshot_path = self.file_path.with_name(self.file_path.name + SOURCE_SUFFIX)
        rebuilt = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if not rebuilt.get("visualReview"):
            raise RebuildError("the rebuilt deck names no visual review")
        self.snapshot = rebuilt
        return self.manifest()


def rebuild_failure(completed: subprocess.CompletedProcess) -> str:
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return (completed.stderr or completed.stdout or "the office command failed").strip()
    issues = result.get("issues") or []
    return "; ".join(str(issue.get("message")) for issue in issues if issue.get("severity") == "error") or str(result.get("summary") or "the office command failed")


def with_pages(outline: bytes, replacements: dict[int, str]) -> str:
    document = json.loads(outline)
    for number, page in replacements.items():
        document["pages"][number - 1] = json.loads(page)
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def rebuild_words(snapshot: dict) -> list[str]:
    command = str(snapshot.get("command") or "").split()
    arguments = [str(argument) for argument in snapshot.get("arguments") or ()]
    if len(command) < 2 or command[0] != "office" or not arguments:
        raise RebuildError("the snapshot records no office command to rebuild the deck with")
    return [*command[1:], *arguments]
