from __future__ import annotations


CLEARING = {"added": "nothing", "signed": "agrees"}
STANDING = {"added": "adds", "signed": "asks"}


def judging(kinds: dict[str, str] | None = None, tables: dict[str, str] | None = None, cleared: tuple[str, ...] = (), named: dict[str, str] | None = None):
    def choice(state: dict, name: str, question: dict) -> str:
        if name in state.get("tables", {}):
            return (tables or {}).get(state["tables"][name]["title"], "record")
        if name in state.get("claims", {}):
            return (kinds or {}).get(state["claims"][name]["text"], "source")
        unit, _, look = name.partition(".")
        if look in CLEARING and unit in state.get("units", {}):
            return (CLEARING if state["units"][unit]["text"] in cleared else STANDING)[look]
        if name in state.get("units", {}):
            wanted = (named or {}).get(state["units"][name]["text"])
            return next((key for key, line in state["lines"].items() if line["text"] == wanted), "none")
        return next(iter(question["criteria"]))

    def answer(body: dict) -> dict:
        chosen = {name: choice(body["state"], name, question) for name, question in body["questions"].items()}
        return {"answers": {name: {"type": "choice", "choice": kind, "probabilities": {kind: 0.9}} for name, kind in chosen.items()}, "modelName": "jev"}
    return answer


def judged_texts(host) -> list[str]:
    return [claim["text"] for body in host.requests_to("decide") for claim in body["state"].get("claims", {}).values()]


def asked_tables(host) -> list[str]:
    return [table["title"] for body in host.requests_to("decide") for table in body["state"].get("tables", {}).values()]
