from __future__ import annotations

import json
import pathlib

from core.office_result import Issue
from core.skill_paths import ASSETS_PATH
from deck.compose.outline import page_place
from deck.review.slide_images import rendered_slide_image_paths


VISUAL_REVIEW_FILE_NAME = "visual-review.json"
REVIEW_DEFINITION = json.loads((ASSETS_PATH / "deck-kit" / "visual-review.json").read_text(encoding="utf-8"))


def measured_defects(issues: list[Issue], defect_codes: frozenset[str], number: int, slides: list[int]) -> list[dict[str, str]]:
    locations = {page_place(number), *(f"slide {slide}" for slide in slides)}
    return [{"code": issue.kind.code, "message": issue.message, "suggestion": issue.suggestion or ""} for issue in issues if issue.location in locations and issue.kind.code in defect_codes]


def slide_record(pages: list[dict], number: int, place: str, image: pathlib.Path, measured: list[dict[str, str]]) -> dict:
    page = pages[number - 1]
    state = {"deck": pages[0]["title"], "slide": place, "page": page}
    return {"number": number, "image": str(image.resolve()), "state": state, "page": json.dumps(page, ensure_ascii=False), "measured": measured}


def slides_by_page(page_numbers: tuple[int, ...]) -> dict[int, list[int]]:
    return {number: [slide for slide, held in enumerate(page_numbers, start=1) if held == number] for number in dict.fromkeys(page_numbers)}


def visual_review(request, document: dict, page_numbers: tuple[int, ...], issues: list[Issue]) -> dict:
    from deck.review.acceptance import OBJECTIVE_DEFECT_CODES

    images = rendered_slide_image_paths(request.review_path, request.deck_name)
    slides = [
        slide_record(document["pages"], number, f"{slides[0]} of {len(page_numbers)}", images[slides[0] - 1], measured_defects(issues, OBJECTIVE_DEFECT_CODES, number, slides))
        for number, slides in slides_by_page(page_numbers).items()
        if slides[0] <= len(images)
    ]
    return {**REVIEW_DEFINITION, "source": str(request.deck.outline_path), "slides": slides}


def write_visual_review(request, document: dict, page_numbers: tuple[int, ...], issues: list[Issue]) -> pathlib.Path:
    path = request.review_path / VISUAL_REVIEW_FILE_NAME
    path.write_text(json.dumps(visual_review(request, document, page_numbers, issues), ensure_ascii=False, indent=1), encoding="utf-8")
    return path
