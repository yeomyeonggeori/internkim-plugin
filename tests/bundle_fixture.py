from pathlib import Path
import subprocess
import sys

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from fonts.registry import BUNDLED_FAMILIES, WIDTH_MATCHES, face_identifiers  # noqa: E402

SHIPPED_FAMILIES = (*BUNDLED_FAMILIES, *(match.family for match in WIDTH_MATCHES))


def shipped_faces() -> set[Path]:
    return {family.path(face) for family in SHIPPED_FAMILIES for face in family.faces}


def shipped_font_names() -> set[str]:
    return {name for path in shipped_faces() for name in face_identifiers(path)}


def bundled_files(directory: Path, pattern: str = "*") -> list[Path]:
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", pattern], cwd=directory, capture_output=True, text=True, check=True).stdout
    return sorted(path for path in (directory / name for name in listed.split("\0") if name) if path.is_file())
