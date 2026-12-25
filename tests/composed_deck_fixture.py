from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPTS_PATH = Path(os.environ.get("OFFICE_SCRIPTS_PATH") or Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts")
OFFICE_ENTRY = SCRIPTS_PATH / "office"
if str(SCRIPTS_PATH) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PATH))


LOOK = {
    "subject": "A parcel depot at dawn: sorting belts, green vests, white route boards",
    "paper": "#FFFFFF",
    "ink": "#14213D",
    "accent": "#0E7C66",
    "support": "#B7791F",
    "display": "Pretendard",
    "text": "Pretendard",
    "contrast": "firm",
    "corner": "soft",
    "grouping": "tint",
    "density": "regular",
}
COVER = {"title": "새벽 배송을 넓힙니다", "lead": "세 지역의 한 분기 결과와 다음 분기에 정할 일", "meta": "운영위원회"}
POINTS = {
    "title": "배송이 하루 빨라졌습니다",
    "points": [
        {"head": "분류를 밤에 끝냅니다", "text": "기사는 아침에 바로 출발하고, 오전 배송이 두 번으로 늘었습니다."},
        {"head": "노선을 지역별로 나눴습니다", "text": "한 사람이 도는 거리가 줄어 늦는 집이 없어졌습니다."},
        {"head": "늦으면 먼저 알립니다", "text": "받는 분이 기다리지 않도록 도착 한 시간 전에 문자를 보냅니다."},
    ],
}
TABLE = {
    "title": "서울이 가장 많이 늘었습니다",
    "table": {"columns": ["지역", "1분기", "2분기"], "rows": [["서울", "1,240건", "1,510건"], ["부산", "830건", "910건"]], "reading": "두 지역 모두 늘었고, 늘어난 물량의 넷 중 셋이 서울입니다."},
}
CHART = {
    "title": "배송 건수가 분기마다 늘었습니다",
    "chart": {"shows": "change", "unit": "건", "labels": ["1분기", "2분기", "3분기", "4분기"], "series": [{"values": [1240, 1510, 1620, 1980]}], "highlight": "4분기", "reading": "한 해 동안 740건이 늘었습니다."},
}
ASKS = {"title": "오늘 정할 일", "asks": [{"head": "대구 노선을 엽니다", "text": "차량 두 대와 기사 세 명이 더 필요합니다."}]}
DECK = (COVER, POINTS, TABLE, CHART, ASKS)


def look_text(overrides: dict | None = None) -> str:
    seeds = {name: value for name, value in (LOOK | (overrides or {})).items() if value is not None}
    return json.dumps(seeds, ensure_ascii=False, indent=2)


def write_deck(directory: Path, pages: list[dict] | tuple[dict, ...] = DECK, look: dict | None = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "look.json").write_text(look_text(look), encoding="utf-8")
    (directory / "outline.json").write_text(json.dumps({"pages": list(pages)}, ensure_ascii=False, indent=2), encoding="utf-8")
    return directory


def outline_pages(directory: Path) -> list[dict]:
    return json.loads((directory / "outline.json").read_text(encoding="utf-8"))["pages"]


def run_office(arguments: list[str], working_directory: Path, environment: dict | None = None) -> dict:
    completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), *arguments], capture_output=True, text=True, cwd=working_directory, env=environment)
    return json.loads(completed.stdout)


def build_deck(directory: Path, name: str = "deck", extension: str = "pptx", extra: list[str] | None = None, environment: dict | None = None) -> dict:
    return run_office(["create", f"build/{name}.{extension}", ".", *(extra or [])], directory, environment)


def check_deck(directory: Path, extra: list[str] | None = None, environment: dict | None = None) -> dict:
    return run_office(["check", "outline.json", *(extra or [])], directory, environment)


def drawn_layout(directory: Path) -> dict:
    return json.loads((directory / "build" / "review" / "pptx-layers" / "layout.json").read_text(encoding="utf-8"))


def issue_codes(envelope: dict) -> set[str]:
    return {issue["code"] for issue in envelope.get("issues", [])}


def issues_at(envelope: dict, code: str) -> list[dict]:
    return [issue for issue in envelope.get("issues", []) if issue["code"] == code]


@dataclass(frozen=True)
class DrawnPages:
    layout: dict
    pptx_path: Path
    details: dict


def draw_pages(directory: Path, sections: list[str], look_overrides: dict | None = None, style: str = "") -> DrawnPages:
    from deck.check_deck import DeckRequest
    from deck.compose.measure import deck_document
    from deck.deck_html import composed_html
    from deck.html_export import ExportRequest, render_deck, write_pptx
    from deck.pptx_export.theme import deck_theme

    write_deck(directory, [], look_overrides)
    look = read_look(directory)
    request = ExportRequest(DeckRequest(directory), "deck", directory / "build", {"pptx", "pdf", "html", "review"})
    request.build_path.mkdir(exist_ok=True)
    source = deck_document(sections, "").replace("</head>", f"<style>{style}</style></head>")
    request.output_path(".html").write_text(composed_html(source, directory / "slides.html", look), encoding="utf-8")
    render_deck(request, request.output_path(".html"))
    details, _ = write_pptx(request, [""] * len(sections), deck_theme(look, ""))
    return DrawnPages(drawn_layout(directory), request.output_path(".pptx"), details)


def read_look(directory: Path):
    from look.requested_look import read_requested_look

    look, issues = read_requested_look(directory / "look.json")
    if look is None:
        raise AssertionError([issue.message for issue in issues])
    return look
