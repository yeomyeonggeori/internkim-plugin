#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import dataclass, replace
import pathlib

from core.office_arguments import route_arguments
from core.office_result import ERROR, WARNING, Issue, IssueKind, Result, run_command
from core.office_routing import LOOK_FILE_NAME, OUTLINE_FILE_NAME
from core.text_checks import text_presence_issues
from deck.company_template.kept_file import kept_template, keep_template
from deck.compose.claims import outline_claims
from deck.compose.composer import ComposedDeck, PlacedOutline, composed_deck, placed_outline
from deck.compose.forms import Outline, outline_of
from deck.compose.outline import checked_outline, count_issues, long_table_note, page_place, read_outline, slide_count, template_cover_issues
from deck.compose.written import texts_in
from deck.deck_look import DeckLook, deck_look
from deck.deck_preparation import prepare_deck
from deck.draft_claims import draft_claim_issues
from deck.outline_doubts import outline_doubt_issues


ASSEMBLED_FILE_NAME = "slides.html"

NOT_A_DECK_FILE = IssueKind("NOT_A_DECK_FILE", ERROR, "the file is not the one a deck is checked by", "run office check outline.json")


@dataclass(frozen=True)
class DeckRequest:
    directory: pathlib.Path
    requested_slide_count: int | None = None
    required_text: tuple[str, ...] = ()
    forbidden_text: tuple[str, ...] = ()
    is_blank_remake: bool = False

    @property
    def outline_path(self) -> pathlib.Path:
        return self.directory / OUTLINE_FILE_NAME

    @property
    def assembled_path(self) -> pathlib.Path:
        return self.directory / ASSEMBLED_FILE_NAME


@dataclass(frozen=True)
class DeckCheck:
    result: Result
    look: DeckLook | None = None
    document: dict | None = None
    composed: ComposedDeck | None = None


def has_errors(issues: list[Issue]) -> bool:
    return any(issue.kind.severity == ERROR for issue in issues)


def demoted_to_warning(issue: Issue) -> Issue:
    return replace(issue, kind=replace(issue.kind, severity=WARNING)) if issue.kind.severity == ERROR else issue


def refusal_summary(issues: list[Issue]) -> str:
    errors = [issue for issue in issues if issue.kind.severity == ERROR]
    listed = "; ".join(f"{number}. {issue.kind.code}: {issue.message}" for number, issue in enumerate(errors, start=1))
    advice = "; ".join(dict.fromkeys(f"{issue.kind.code}: {issue.suggestion}" for issue in errors))
    return f"{len(errors)} problems to fix, all listed here: {listed}. How: {advice}"


def stage_result(path: pathlib.Path, issues: list[Issue], ready: str, details: dict | None = None) -> Result:
    summary = refusal_summary(issues) if has_errors(issues) else ready
    return Result(summary=summary, output_path=str(path), issues=tuple(issues), details=details or {})


def listed_photos() -> set[str]:
    return {image["path"] for image in prepare_deck().images}


def in_severity(request: DeckRequest, issues: list[Issue]) -> list[Issue]:
    return [demoted_to_warning(issue) for issue in issues] if request.is_blank_remake else issues


def faulty_pages(outline: Outline, issues: list[Issue]) -> frozenset[int]:
    faulty = {issue.location for issue in issues if issue.kind.severity == ERROR}
    return frozenset(number for number in range(1, len(outline.pages) + 1) if page_place(number) in faulty)


def ready_summary(outline: Outline, placed: PlacedOutline) -> str:
    goes_on = long_table_note(outline, placed.slides_of_each_page)
    slides = f" on {slide_count(outline, placed.slides_of_each_page)} slides, since {goes_on}" if goes_on else ""
    return f"the outline passes: {len(outline.pages)} pages are placed{slides}. Build the deck with office create"


def shown_text(document: dict, composed: ComposedDeck | None) -> str:
    settled = texts_in(composed.outline) if composed else []
    return " ".join([*texts_in(outline_of(document)), *(claim["text"] for claim in outline_claims(document)), *settled])


def check_outline(request: DeckRequest, may_ask: bool) -> DeckCheck:
    document, problems = read_outline(request.outline_path)
    if document is None:
        return DeckCheck(stage_result(request.outline_path, problems, ""))
    look, issues = deck_look(request.directory, document, may_ask)
    if look is None:
        return DeckCheck(stage_result(request.directory / LOOK_FILE_NAME, issues, ""))
    outline, refusals = checked_outline(document, listed_photos())
    refusals = in_severity(request, refusals + (template_cover_issues(outline) if look.template else []))
    placed = placed_outline(outline, look, request.directory, faulty_pages(outline, refusals))
    refusals += in_severity(request, count_issues(outline, placed.slides_of_each_page, request.requested_slide_count)) + list(placed.overfull)
    composed, left = (None, []) if has_errors(refusals) else composed_deck(placed)
    refusals += left
    issues += refusals + ([] if request.is_blank_remake else draft_claim_issues(outline_claims(document), may_ask) + outline_doubt_issues(outline, may_ask))
    issues += text_presence_issues(shown_text(document, composed), request.required_text, request.forbidden_text)
    return DeckCheck(stage_result(request.outline_path, issues, ready_summary(outline, placed), {"slideCount": slide_count(outline, placed.slides_of_each_page), "look": {"source": look.source, "shown": look.shown, "path": str(kept_template(request.directory) or request.directory / LOOK_FILE_NAME)}}), look, document, composed)


def check_staged_deck(request: DeckRequest) -> DeckCheck:
    check = check_outline(request, may_ask=False)
    if check.composed is not None:
        request.assembled_path.write_text(check.composed.html, encoding="utf-8")
    return check


def deck_directory(target: str) -> pathlib.Path:
    path = pathlib.Path(target).expanduser().resolve()
    return path if path.is_dir() else path.parent


def stage_refusal(path: pathlib.Path) -> Result:
    issue = NOT_A_DECK_FILE.issue(f"office check takes {OUTLINE_FILE_NAME} or the deck's folder, not {path.name}; a page printed on its own is checked as it is drawn, by office create <name>.pdf <page>.html", str(path))
    return stage_result(path, [issue], "")


def main() -> Result:
    parsed = route_arguments("check", "slides")
    path = pathlib.Path(parsed.file).expanduser().resolve()
    if path.name != OUTLINE_FILE_NAME and not path.is_dir():
        return stage_refusal(path)
    keep_template(parsed.template, deck_directory(parsed.file))
    request = DeckRequest(deck_directory(parsed.file), parsed.slide_count, tuple(parsed.required_text), tuple(parsed.forbidden_text))
    return check_outline(request, may_ask=True).result


if __name__ == "__main__":
    raise SystemExit(run_command(main))
