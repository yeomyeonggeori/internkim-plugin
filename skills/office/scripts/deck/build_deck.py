#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import replace
import pathlib

from core.office_arguments import route_arguments
from core.office_result import Result, run_command
from core.source_snapshot import DELIVERABLE_EXTENSIONS, read_source, write_source
from deck.check_deck import DeckRequest, deck_directory
from deck.company_template.kept_file import keep_template
from deck.compose.blanks import remade_blanks
from deck.compose.claims import outline_claims
from deck.compose.outline import read_outline
from deck.deck_preparation import prepare_deck
from deck.html_export import ExportRequest, export_deck, output_formats
from schemas.blank_paths import replacement_map


def held_blanks(output_path: pathlib.Path) -> list[dict]:
    blanks = read_source(output_path).get("blanks")
    return blanks if isinstance(blanks, list) else []


def export_request(parsed, is_blank_remake: bool) -> ExportRequest:
    directory = deck_directory(parsed.source)
    output_path = pathlib.Path(parsed.output).expanduser().resolve()
    return ExportRequest(
        deck=DeckRequest(directory, parsed.slide_count, tuple(parsed.required_text), tuple(parsed.forbidden_text), is_blank_remake),
        deck_name=output_path.stem,
        build_path=output_path.parent,
        formats=output_formats(output_path.suffix.lower().lstrip(".")),
    )


def keep_built_provenance(request: ExportRequest, blanks: list[dict], details: dict) -> None:
    document, _ = read_outline(request.deck.outline_path)
    visual_review = {"visualReview": details["visualReview"]} if "visualReview" in details else {}
    for suffix in DELIVERABLE_EXTENSIONS:
        built_path = request.output_path(suffix)
        if built_path.is_file():
            write_source(built_path, {"command": "office create", "arguments": [str(built_path), str(request.deck.directory)],
                                      "deck": str(request.deck.directory), "claims": outline_claims(document), "slides": document["pages"],
                                      "blanks": blanks, "design": prepare_deck().to_json(), **visual_review})


def main() -> Result:
    parsed = route_arguments("create", "slides")
    output_path = pathlib.Path(parsed.output).expanduser().resolve()
    keep_template(parsed.template, deck_directory(parsed.source))
    held = held_blanks(output_path)
    request = export_request(parsed, bool(held or parsed.blank or parsed.replace))
    blanks = remade_blanks(request.deck.directory, parsed.blank or [], replacement_map(parsed.replace or []), held)
    result = export_deck(request)
    if result.status == "error":
        return result
    keep_built_provenance(request, blanks, result.details or {})
    result = with_spaces_named(result, request)
    return result if not blanks else blanked_result(result, blanks)


def with_spaces_named(result: Result, request: ExportRequest) -> Result:
    document, _ = read_outline(request.deck.outline_path)
    spaces = [{"page": number, "for": page["space"]} for number, page in enumerate(document["pages"], start=1) if page.get("space")]
    if not spaces:
        return result
    named = ", ".join(f'{space["for"]} (page {space["page"]})' for space in spaces)
    return replace(result, summary=f"{result.summary} Left for the person to add by hand: {named}", details=(result.details or {}) | {"spaces": spaces})


def blanked_result(result: Result, blanks: list[dict]) -> Result:
    labels = ", ".join(blank["label"] for blank in blanks)
    return replace(result, summary=f"{result.summary} {len(blanks)} values left blank for the person to complete: {labels}", details=(result.details or {}) | {"blanks": blanks})


if __name__ == "__main__":
    raise SystemExit(run_command(main))
