#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import replace
import pathlib

from core.office_arguments import route_arguments
from core.office_result import Result, run_command
from core.source_snapshot import CLAIMS_DIGEST_KEY, DELIVERABLE_EXTENSIONS, file_digest, write_source
from deck.check_deck import DeckRequest, deck_directory
from deck.company_template.kept_file import keep_template
from deck.compose.claims import outline_claims, outline_tables
from deck.compose.outline import read_outline
from deck.deck_preparation import prepare_deck
from deck.html_export import ExportRequest, export_deck, output_formats


def export_request(parsed) -> ExportRequest:
    directory = deck_directory(parsed.source)
    output_path = pathlib.Path(parsed.output).expanduser().resolve()
    return ExportRequest(
        deck=DeckRequest(directory, parsed.slide_count, tuple(parsed.required_text), tuple(parsed.forbidden_text)),
        deck_name=output_path.stem,
        build_path=output_path.parent,
        formats=output_formats(output_path.suffix.lower().lstrip(".")),
    )


def keep_built_provenance(request: ExportRequest, details: dict) -> None:
    document, _ = read_outline(request.deck.outline_path)
    visual_review = {"visualReview": details["visualReview"]} if "visualReview" in details else {}
    for suffix in DELIVERABLE_EXTENSIONS:
        built_path = request.output_path(suffix)
        if built_path.is_file():
            write_source(built_path, {"command": "office create", "arguments": [str(built_path), str(request.deck.directory)],
                                      "deck": str(request.deck.directory), "claims": outline_claims(document), "claimTables": outline_tables(document), CLAIMS_DIGEST_KEY: file_digest(built_path),
                                      "slides": document["pages"], "design": prepare_deck().to_json(), **visual_review})


def main() -> Result:
    parsed = route_arguments("create", "slides")
    keep_template(parsed.template, deck_directory(parsed.source))
    request = export_request(parsed)
    result = export_deck(request)
    if result.status == "error":
        return result
    keep_built_provenance(request, result.details or {})
    return with_spaces_named(result)


def with_spaces_named(result: Result) -> Result:
    named = ", ".join(f'{space["for"]} (page {space["page"]})' for space in (result.details or {}).get("spaces", ()))
    return replace(result, summary=f"{result.summary} Left for the person to add by hand: {named}") if named else result


if __name__ == "__main__":
    raise SystemExit(run_command(main))
