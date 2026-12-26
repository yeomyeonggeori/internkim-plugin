from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys


OFFICE_ENTRY = Path(__file__).resolve().parents[1] / "office"
NESTED_VARIABLE = "OFFICE_IS_NESTED"


def is_nested() -> bool:
    return os.environ.get(NESTED_VARIABLE) == "1"


def run_nested(words: list[str], office_entry: Path = OFFICE_ENTRY, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(office_entry), *words], capture_output=True, text=True, env={**os.environ, NESTED_VARIABLE: "1"}, timeout=timeout)


def nested_result(*words: str) -> dict:
    return json.loads(run_nested(list(words)).stdout or "{}")
