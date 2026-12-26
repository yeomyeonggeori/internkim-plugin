from __future__ import annotations

import json
from pathlib import Path

from deck.deck_decisions import request_wordings
from host import script_host
from look.seeds import AT_A_DESK, FROM_AFAR, IN_A_ROOM, ON_A_LOOP, SHOWINGS


USES = {
    AT_A_DESK: "slides, read by one person at a time on their own screen, with nobody speaking",
    IN_A_ROOM: "slides, shown on a screen in a room while someone speaks",
    FROM_AFAR: "slides, shown on a screen while someone speaks to people who sit far away or see poorly",
    ON_A_LOOP: "slides on a screen that runs by itself, read from far away by people who walk past",
}
ABOUT = "request is what a person wrote to have a presentation made or changed."
WORDING = "How do the people this presentation is for read it?"
ANSWERS = {
    AT_A_DESK: "the request says it is sent, handed out or read by each person alone, and nobody presents it",
    IN_A_ROOM: "someone speaks to it, in a room or in a call; also when the request does not say how it is read",
    FROM_AFAR: "someone speaks to it, and the request itself says that its text has to be large, because people read it from far away or see poorly; a hall or a large audience alone does not say so",
    ON_A_LOOP: "the request says it runs by itself on a screen that people see in passing or from across a room, such as in a hall, a shop, a waiting room or at a stand, and nobody speaks to it",
}


def kept_showing(look_path: Path) -> str:
    if not look_path.is_file():
        return ""
    try:
        document = json.loads(look_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ""
    shown = document.get("shown") if isinstance(document, dict) else None
    return shown if shown in SHOWINGS else ""


def asked_showing() -> str:
    request = request_wordings()
    if not request or not script_host.is_present():
        return ""
    try:
        answer = script_host.decide({"about": ABOUT, "request": request}, {"shown": script_host.choice_question(WORDING, ANSWERS)})
    except (script_host.HostFailure, script_host.HostUnavailable):
        return ""
    choice = ((answer.get("answers") or {}).get("shown") or {}).get("choice")
    return choice if choice in SHOWINGS else ""


def keep_showing(look_path: Path, seeds: dict, shown: str) -> None:
    document = json.loads(look_path.read_text(encoding="utf-8")) if look_path.is_file() else seeds
    look_path.write_text(json.dumps(document | {"shown": shown}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
