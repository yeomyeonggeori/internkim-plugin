#!/usr/bin/env python3
from __future__ import annotations

import functools
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


REPOSITORY_PATH = Path(__file__).resolve().parents[1]
SKILLS_PATH = REPOSITORY_PATH / "skills"
CLAUDE_MANIFEST_PATH = REPOSITORY_PATH / ".claude-plugin" / "plugin.json"
ICON_PATH = REPOSITORY_PATH / ".claude-plugin" / "icon.png"
SERVER_FILE_PATH = REPOSITORY_PATH / "mcp.json"
REGISTRY_LISTING_PATH = REPOSITORY_PATH / "server.json"
LICENSE_PATH = REPOSITORY_PATH / "LICENSE"
SERVED_TOOL_CATALOG_URL = "https://raw.githubusercontent.com/yeomyeonggeori/internkim/main/pkg/capabilityprotocol/generated/capability-tools.json"
BUSY_SERVER_STATUSES = {429, 500, 502, 503, 504}
WAITS_BETWEEN_FETCHES = (2, 10, 30)
TOOL_REFERENCES_KEY = "kim.intern.tool-references"

TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico"}
SUFFIXLESS_TEXT_NAMES = {"LICENSE"}
REFUSED_NAMES = {
    "claude.md",
    "agents.md",
    "requirements.txt",
    "constraints.txt",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "composer.json",
    "deno.json",
    "tsconfig.json",
    "environment.yml",
    "environment.yaml",
}
REFUSED_FOLDERS = {".claude", ".claude-plugin", "node_modules"}
REFUSED_JSON_KEYS = {"hooks", "env", "permissions", "command"}
LARGEST_JSON_BYTES = 1024 * 1024

MANIFEST_FIELDS = ("name", "version", "description", "author", "homepage", "repository", "license", "privacyPolicyUrl")
REMOTE_SERVER_TYPES = {"streamable-http": "http", "http": "http", "sse": "sse"}
REMOTE_SERVER_FIELDS = ("headers", "timeout", "alwaysLoad", "oauth", "name", "title", "displayName", "description")

INTERPRETERS = (
    "python", "python3", "node", "bun", "bunx", "deno", "npx", "npm", "pnpm", "yarn", "pip", "pip3", "uv", "uvx",
    "bash", "sh", "zsh", "ruby", "perl", "php", "gem", "cargo", "composer", "brew", "apt", "apt-get",
)
SHELL_COMMANDS = INTERPRETERS + (
    "curl", "wget", "git", "gh", "sudo", "chmod", "chown", "cd", "rm", "cp", "mv", "mkdir", "cat", "echo",
    "export", "source", "ssh", "scp", "tar", "unzip", "docker", "make", "claude", "codex",
)
INTERPRETER_PATTERN = re.compile(r"(?<![\w./<-])(" + "|".join(map(re.escape, INTERPRETERS)) + r")(?=\s)")
SCRIPT_PATTERN = re.compile(r"(?<![\w-])[\w./<>-]*\.(?:py|sh|js|mjs|cjs|ts|rb|pl|ps1)(?![\w])|(?<![\w-])scripts/")
FENCE_PATTERN = re.compile(r"^\s*(\x60\x60\x60|~~~)")
INLINE_CODE_PATTERN = re.compile(r"\x60([^\x60\n]+)\x60")

FRONT_MATTER_KEY_PATTERN = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*):(?: (.*))?$")
NESTED_KEY_PATTERN = re.compile(r"^  ([A-Za-z0-9_][A-Za-z0-9_.-]*): (.+)$")
PLAIN_SCALAR_SPECIALS = set(":#[]{}\"'")
PLAIN_SCALAR_STARTS = set("&*!%@\x60|>-?,")

EDITION_SUMMARY = "Intern Kim's workspace tools for Claude, answered as the signed-in member of a company, with the skills that use them."


@dataclass(frozen=True)
class SkillVerdict:
    name: str
    files: tuple[Path, ...]
    refusals: tuple[str, ...]

    @property
    def is_admitted(self) -> bool:
        return not self.refusals


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def listed_files(directory: Path) -> tuple[Path, ...]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
        cwd=directory,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return tuple(sorted(path for path in (directory / name for name in listed.split("\0") if name) if path.is_file()))


def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_SUFFIXES


def is_accepted_type(path: Path) -> bool:
    return path.suffix.lower() in TEXT_SUFFIXES | IMAGE_SUFFIXES or path.name in SUFFIXLESS_TEXT_NAMES


def front_matter_lines(text: str) -> list[str]:
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return []
    return lines[1 : lines.index("---", 1)]


def scalar_refusal(value: str) -> str | None:
    if value.startswith('"'):
        inner = value[1:-1] if len(value) > 1 and value.endswith('"') else None
        return None if inner is not None and '"' not in inner and "\\" not in inner else "a double-quoted value that is not one plain quoted string"
    if value.startswith("[") and value.endswith("]"):
        items = [item.strip() for item in value[1:-1].split(",")]
        return next((refusal for refusal in map(scalar_refusal, items) if refusal), None)
    if value[:1] in PLAIN_SCALAR_STARTS:
        return f"a plain value starting with {value[0]!r}"
    specials = sorted(PLAIN_SCALAR_SPECIALS & set(value))
    return f"an unquoted value holding {' '.join(specials)}" if specials else None


def front_matter_refusals(text: str) -> list[str]:
    lines = front_matter_lines(text)
    if not lines:
        return ["it has no front matter between two --- lines"]
    refusals = []
    block = None
    for number, line in enumerate(lines, start=2):
        if "\t" in line:
            refusals.append(f"front matter line {number} holds a tab")
        if line != line.rstrip():
            refusals.append(f"front matter line {number} ends in a space")
        top_level = FRONT_MATTER_KEY_PATTERN.match(line)
        if top_level:
            value = (top_level.group(2) or "").strip()
            block = "open" if value == "" else "text" if re.fullmatch(r"[|>][+-]?", value) else None
            refusal = scalar_refusal(value) if block is None else None
            if refusal:
                refusals.append(f"front matter line {number} has {refusal}")
            continue
        if block == "text" and (line.startswith("  ") or line == ""):
            continue
        if block in {"open", "list"} and line.startswith("  - ") or block in {"open", "list"} and line.startswith("- "):
            block = "list"
            refusal = scalar_refusal(line.split("- ", 1)[1])
            if refusal:
                refusals.append(f"front matter line {number} has {refusal}")
            continue
        nested = NESTED_KEY_PATTERN.match(line)
        if block in {"open", "mapping"} and nested:
            block = "mapping"
            refusal = scalar_refusal(nested.group(2))
            if refusal:
                refusals.append(f"front matter line {number} has {refusal}")
            continue
        refusals.append(f"front matter line {number} is not a plain key: value line")
    return refusals


def fenced_and_unfenced_lines(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    fenced, unfenced = [], []
    is_inside_fence = False
    for number, line in enumerate(text.split("\n"), start=1):
        if FENCE_PATTERN.match(line):
            is_inside_fence = not is_inside_fence
            continue
        (fenced if is_inside_fence else unfenced).append((number, line))
    return fenced, unfenced


def is_shell_command(code: str) -> bool:
    words = code.strip().removeprefix("$ ").split()
    return len(words) > 1 and words[0] in SHELL_COMMANDS


def code_refusals(text: str) -> list[str]:
    fenced, unfenced = fenced_and_unfenced_lines(text)
    refusals = [
        f"line {number} runs an interpreter or a package manager: {line.strip()[:80]}"
        for number, line in fenced
        if INTERPRETER_PATTERN.search(line)
    ]
    refusals += [f"line {number} names a script: {line.strip()[:80]}" for number, line in fenced if SCRIPT_PATTERN.search(line)]
    for number, line in unfenced:
        commands = [span for span in INLINE_CODE_PATTERN.findall(line) if is_shell_command(span)]
        if line.lstrip().startswith("$ "):
            commands.append(line.strip())
        refusals += [f"line {number} holds code outside a fenced code block: {command[:80]}" for command in commands]
        refusals += [f"line {number} names a script: {span[:80]}" for span in INLINE_CODE_PATTERN.findall(line) if SCRIPT_PATTERN.search(span)]
    return refusals


def json_keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in json_keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in json_keys(item)}
    return set()


def text_refusals(path: Path, relative_name: str) -> list[str]:
    content = path.read_bytes()
    if b"\0" in content:
        return [f"{relative_name} holds a NUL byte"]
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{relative_name} is not UTF-8"]
    if text.startswith("#!"):
        return [f"{relative_name} starts with #!"]
    if path.suffix.lower() == ".json":
        if len(content) > LARGEST_JSON_BYTES:
            return [f"{relative_name} is over 1 MiB"]
        refused_keys = sorted(json_keys(json.loads(text)) & REFUSED_JSON_KEYS)
        return [f"{relative_name} holds {', '.join(refused_keys)}"] if refused_keys else []
    if path.suffix.lower() != ".md":
        return []
    refusals = [f"{relative_name}: {refusal}" for refusal in code_refusals(text)]
    if path.name == "SKILL.md":
        refusals += [f"{relative_name}: {refusal}" for refusal in front_matter_refusals(text)]
    return refusals


def file_refusals(path: Path, skill_path: Path) -> list[str]:
    relative = path.relative_to(skill_path)
    relative_name = relative.as_posix()
    if REFUSED_FOLDERS & set(relative.parts[:-1]):
        return [f"{relative_name} sits in a folder the directory refuses"]
    if not is_accepted_type(path):
        return [f"{relative_name} is not Markdown, text, JSON, YAML or an image"]
    if path.name.lower() in REFUSED_NAMES:
        return [f"{relative_name} is a package list, build file or agent instruction file"]
    if is_image(path):
        return []
    return text_refusals(path, relative_name)


def is_served_by_the_server(tool: dict) -> bool:
    return tool.get("answeredBy") != "local" and "resultContract" in tool and tool.get("modelVisibility") == "visible"


def may_answer_later(error: urllib.error.URLError) -> bool:
    return not isinstance(error, urllib.error.HTTPError) or error.code in BUSY_SERVER_STATUSES


def fetched_json(url: str) -> dict:
    for wait in (*WAITS_BETWEEN_FETCHES, None):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)
        except urllib.error.URLError as error:
            if wait is None or not may_answer_later(error):
                raise
            print(f"{url}: {error}; asked again in {wait} seconds", file=sys.stderr)
        time.sleep(wait)


@functools.cache
def served_tool_names() -> frozenset[str]:
    catalog = fetched_json(SERVED_TOOL_CATALOG_URL)
    served = frozenset(tool["name"] for tool in catalog["tools"] if is_served_by_the_server(tool))
    if not served:
        raise SystemExit(f"{SERVED_TOOL_CATALOG_URL} names no tool the server serves, so it is not the catalog")
    return served


def tool_references(text: str) -> list[str]:
    for line in front_matter_lines(text):
        nested = NESTED_KEY_PATTERN.match(line)
        if nested and nested.group(1) == TOOL_REFERENCES_KEY:
            return nested.group(2).strip('"').split()
    return []


def unserved_tool_refusals(text: str, served: frozenset[str]) -> list[str]:
    unserved = [name for name in tool_references(text) if name not in served]
    return [f"SKILL.md names {spoken_list(unserved)}, which the edition's server does not serve"] if unserved else []


def judge_skill(skill_path: Path) -> SkillVerdict:
    files = listed_files(skill_path)
    refusals = [refusal for path in files for refusal in file_refusals(path, skill_path)]
    if skill_path / "SKILL.md" not in files:
        refusals.append("it has no SKILL.md")
    else:
        refusals += unserved_tool_refusals((skill_path / "SKILL.md").read_text(encoding="utf-8"), served_tool_names())
    return SkillVerdict(skill_path.name, files, tuple(refusals))


def judge_skills() -> list[SkillVerdict]:
    return [judge_skill(path) for path in sorted(SKILLS_PATH.iterdir()) if path.is_dir() and listed_files(path)]


def skill_summary(skill_path: Path) -> str:
    description = next(line for line in front_matter_lines((skill_path / "SKILL.md").read_text(encoding="utf-8")) if line.startswith("description:"))
    sentence = description.removeprefix("description:").strip().strip('"').split(". ")[0]
    return sentence.removesuffix(".") + "."


def edition_manifest(admitted: list[SkillVerdict]) -> dict:
    source = read_json(CLAUDE_MANIFEST_PATH)
    manifest = {field: source[field] for field in MANIFEST_FIELDS if field in source}
    manifest["description"] = f"{EDITION_SUMMARY} {read_json(REGISTRY_LISTING_PATH)['description']}."
    manifest["keywords"] = ["mcp", *(verdict.name for verdict in admitted)]
    return manifest


def edition_server(name: str, server: dict) -> dict | None:
    server_type = REMOTE_SERVER_TYPES.get(server.get("type", ""))
    if server_type is None or "url" not in server:
        print(f"left out server {name}: only a remote http or sse server is accepted")
        return None
    return {"type": server_type, "url": server["url"], **{field: server[field] for field in REMOTE_SERVER_FIELDS if field in server}}


def edition_server_file() -> dict:
    servers = {name: edition_server(name, server) for name, server in read_json(SERVER_FILE_PATH)["mcpServers"].items()}
    return {"mcpServers": {name: server for name, server in servers.items() if server}}


def edition_readme(manifest: dict, admitted: list[SkillVerdict], left_out: list[SkillVerdict]) -> str:
    skill_lines = "\n".join(f"- \x60{verdict.name}\x60: {skill_summary(SKILLS_PATH / verdict.name)}" for verdict in admitted)
    left_out_sentence = f" The full plugin there also carries {spoken_list([verdict.name for verdict in left_out])}, which this edition leaves out because they run bundled scripts or call tools only the Intern Kim agent has." if left_out else ""
    return f"""# Intern Kim for Claude

Intern Kim is an agent that works inside a company. It keeps the tasks, the calendar, the customers, the data room and the mail. This plugin connects Claude to the company's Intern Kim tool server and adds the skills that say how those tools fit together. Every call carries your account, and your company's permissions decide what it may do.

## Sign in

The \x60internkim\x60 server asks for sign-in at the first tool call, which opens intern.kim in the browser. Claude keeps the token, and the plugin holds no credential. An account that belongs to no company gets \x60403\x60 from every tool, with the reason.

## Skills

{skill_lines}

## Source

This folder is version {manifest['version']}, built from {manifest['repository']} on every change to its main branch.{left_out_sentence} Documentation is at {manifest['homepage']} and the privacy policy at {manifest['privacyPolicyUrl']}.
"""


def spoken_list(names: list[str]) -> str:
    quoted = [f"\x60{name}\x60" for name in names]
    return quoted[0] if len(quoted) == 1 else f"{', '.join(quoted[:-1])} and {quoted[-1]}"


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def copy_skill(verdict: SkillVerdict, skills_destination: Path) -> None:
    skill_path = SKILLS_PATH / verdict.name
    for path in verdict.files:
        target = skills_destination / verdict.name / path.relative_to(skill_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


def build_edition(destination: Path) -> list[SkillVerdict]:
    if destination.exists() and any(destination.iterdir()):
        raise SystemExit(f"{destination} is not empty; the edition is written into an empty folder")
    verdicts = judge_skills()
    admitted = [verdict for verdict in verdicts if verdict.is_admitted]
    left_out = [verdict for verdict in verdicts if not verdict.is_admitted]
    manifest = edition_manifest(admitted)
    write_json(destination / ".claude-plugin" / "plugin.json", manifest)
    shutil.copyfile(ICON_PATH, destination / ".claude-plugin" / "icon.png")
    write_json(destination / ".mcp.json", edition_server_file())
    (destination / "README.md").write_text(edition_readme(manifest, admitted, left_out), encoding="utf-8")
    shutil.copyfile(LICENSE_PATH, destination / "LICENSE")
    for verdict in admitted:
        copy_skill(verdict, destination / "skills")
    return verdicts


def report(verdicts: list[SkillVerdict]) -> None:
    for verdict in verdicts:
        if verdict.is_admitted:
            print(f"included {verdict.name}")
            continue
        print(f"left out {verdict.name}:")
        for refusal in verdict.refusals[:5]:
            print(f"  {refusal}")
        if len(verdict.refusals) > 5:
            print(f"  and {len(verdict.refusals) - 5} more")


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("usage: tools/build_claude_directory.py <empty output folder>", file=sys.stderr)
        return 2
    report(build_edition(Path(arguments[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
