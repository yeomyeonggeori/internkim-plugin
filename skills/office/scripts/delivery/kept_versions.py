from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
import os
from pathlib import Path
import shutil
import stat

from core.source_snapshot import file_digest, read_source, source_path_of


VERSIONS_PARENT = Path("/tmp")
VERSIONS_KEPT_MAXIMUM = 20
TIME_FORMAT = "%Y%m%d-%H%M%S"
SOURCE_SUFFIXES = (".json", ".html", ".htm", ".md", ".markdown", ".csv", ".tsv")
SOURCE_KEYS = ("page", "declaration")


def keep_version(file_path: Path) -> Path:
    directory = own_directory(VERSIONS_PARENT / f"office-versions-{os.getuid()}")
    latest = next((version for version in reversed(versions_in(directory)) if (version / file_path.name).is_file()), None)
    if latest and file_digest(latest / file_path.name) == file_digest(file_path):
        return latest
    version = directory / f"{datetime.now():{TIME_FORMAT}}-{file_path.name}"
    version.mkdir(exist_ok=True)
    for path in dict.fromkeys([file_path, *sources_of(file_path)]):
        shutil.copy2(path, version / path.name)
    for outdated in versions_in(directory)[:-VERSIONS_KEPT_MAXIMUM]:
        shutil.rmtree(outdated, ignore_errors=True)
    return version


def own_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, exist_ok=True)
    found = path.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() or stat.S_IMODE(found.st_mode) & 0o077:
        raise PermissionError(f"{path} is not a directory only this user can open")
    return path


def versions_in(directory: Path) -> list[Path]:
    return sorted(path for path in directory.iterdir() if path.is_dir())


def sources_of(file_path: Path) -> Iterator[Path]:
    snapshot = read_source(file_path)
    started_in = Path(snapshot.get("directory") or file_path.parent)
    named = [*(snapshot.get("arguments") or ()), *(snapshot[key] for key in SOURCE_KEYS if key in snapshot)]
    candidates = [source_path_of(file_path), file_path.with_name(f"{file_path.stem}.look.json"), *(started_in / Path(str(name)).expanduser() for name in named)]
    for path in candidates:
        if path.is_dir():
            yield from sorted(path.glob("*.json"))
        elif path.is_file() and path.suffix.lower() in SOURCE_SUFFIXES:
            yield path
