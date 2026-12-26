from __future__ import annotations

from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import tempfile

from core.office_result import OfficeFailure
from deck.deck_html import EXCLUDED_STYLES, SPEAKER_NOTES_HIDDEN_STYLE, composed_html
from deck.deck_kit import KIT_MARKER
from deck.deck_look import DeckLook
from deck.page_frame import OWN_FRAME, PageFrame
from render.renderer import RENDER_FAILED, RENDERER_UNAVAILABLE, RenderFailed, RendererUnavailable, RenderRequest, render_html


TOUCHING = 4
ROUNDING = 2
HANGUL = re.compile(r"[가-힣]")
COLLIDING_TEXT = ("title", "text", "label")
PHOTO = "photo"


@dataclass(frozen=True)
class Box:
    kind: str
    left: float
    top: float
    right: float
    bottom: float
    text: str = ""
    size: float = 0
    lines: int = 0
    spills: bool = False
    breaksWord: bool = False

    def meets(self, other: Box) -> bool:
        across = min(self.right, other.right) - max(self.left, other.left)
        down = min(self.bottom, other.bottom) - max(self.top, other.top)
        return across > TOUCHING and down > TOUCHING


@dataclass(frozen=True)
class MeasuredPage:
    boxes: tuple[Box, ...]
    frame: PageFrame = OWN_FRAME

    @property
    def overflow(self) -> float:
        return self.bottom - self.frame.foot_line

    @property
    def placed(self) -> tuple[Box, ...]:
        return tuple(box for box in self.boxes if box.kind != PHOTO)

    @property
    def right(self) -> float:
        return max((box.right for box in self.placed), default=0)

    @property
    def bottom(self) -> float:
        return max((box.bottom for box in self.placed), default=0)

    @property
    def broken_words(self) -> tuple[str, ...]:
        return tuple(box.text for box in self.boxes if box.breaksWord)

    @property
    def spilled_texts(self) -> tuple[str, ...]:
        return tuple(box.text for box in self.boxes if box.spills)

    @property
    def wrapped_cells(self) -> int:
        return sum(box.lines > 1 for box in self.boxes if box.kind == "cell")

    @property
    def tallest_text(self) -> Box | None:
        return max((box for box in self.boxes if box.kind in ("text", "cell")), key=lambda box: box.lines, default=None)

    @property
    def body_top(self) -> float:
        held = [box.top for box in self.boxes if box.kind in ("item", "drawn")]
        return min(held, default=self.bottom)

    @property
    def collisions(self) -> tuple[tuple[str, str], ...]:
        texts = [box for box in self.boxes if box.kind in COLLIDING_TEXT]
        meeting = [(first.text, second.text) for place, first in enumerate(texts) for second in texts[place + 1:] if first.meets(second)]
        marks, photos = ([box for box in self.boxes if box.kind == kind] for kind in ("mark", PHOTO))
        on_marks = [(box.text, "a bar") for box in texts if box.kind == "label" and any(box.meets(mark) for mark in marks)]
        return (*meeting, *on_marks, *((box.text, "what stands beside it") for box in texts if any(box.meets(photo) for photo in photos)))


def deck_language(texts: list[str]) -> str:
    return "ko" if any(HANGUL.search(text) for text in texts) else "en"


def deck_document(sections: list[str], title: str) -> str:
    body = "\n".join(sections)
    return f'<!doctype html>\n<html lang="{deck_language(sections)}">\n<head>\n<meta charset="utf-8">\n<title>{html.escape(title)}</title>\n</head>\n<body>\n{body}\n</body>\n</html>\n'


def measured_pages(sections: list[str], look: DeckLook, directory: Path) -> list[MeasuredPage]:
    with tempfile.TemporaryDirectory() as scratch:
        html_path, boxes_path = Path(scratch) / "measured.html", Path(scratch) / "boxes.json"
        html_path.write_text(composed_html(deck_document(sections, ""), directory / html_path.name, look), encoding="utf-8")
        draw_boxes(html_path, boxes_path, look.frame)
        return [MeasuredPage(tuple(Box(**box) for box in boxes), look.frame) for boxes in json.loads(boxes_path.read_text(encoding="utf-8"))]


def draw_boxes(html_path: Path, boxes_path: Path, frame: PageFrame) -> None:
    request = RenderRequest(
        html_path=html_path,
        viewport=frame.size,
        boxes_path=boxes_path,
        script_selector=f"script[{KIT_MARKER}]",
        excluded_styles=EXCLUDED_STYLES,
        extra_css=(SPEAKER_NOTES_HIDDEN_STYLE,),
    )
    try:
        render_html(request)
    except RendererUnavailable as reason:
        raise OfficeFailure(RENDERER_UNAVAILABLE.issue(f"the pages were not measured: {reason}", "outline"))
    except RenderFailed as reason:
        raise OfficeFailure(RENDER_FAILED.issue(f"the pages were not measured: {reason}", "outline"))
