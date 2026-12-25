from __future__ import annotations

import json

from host.task_context import load_task_context, state_directory


def request_wordings() -> list[str]:
    context = load_task_context()
    return list(context.request) if context else []


def read_state(name: str) -> dict | None:
    directory = state_directory()
    path = directory / name if directory else None
    if path is None or not path.is_file():
        return None
    document = json.loads(path.read_text(encoding="utf-8"))
    return document if isinstance(document, dict) else None


def write_state(name: str, document: dict) -> None:
    directory = state_directory()
    if directory is not None:
        (directory / name).write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
