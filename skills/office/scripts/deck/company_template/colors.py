from __future__ import annotations

from collections import Counter
import io

from core.css_color import contrast_ratio
from deck.page_frame import PAGE_HEIGHT, PageFrame
from look.seeds import ACCENT_CONTRAST, INK_CONTRAST, NEAREST_ACCENT_DISTANCE, color_distance
from powerpoint.model.style import theme_slot_color


SAMPLE_HEIGHT = 180
INKS = ("tx1", "bg1", "tx2", "bg2")
ACCENTS = tuple(f"accent{number}" for number in range(1, 7))


def scheme_colors(context) -> dict[str, str]:
    colors = {name: theme_slot_color(context, name) for name in (*INKS, *ACCENTS)}
    return {name: color.upper() for name, color in colors.items() if color}


def scheme_names(colors: dict[str, str]) -> dict[str, str]:
    return {color: name for name, color in reversed(colors.items())}


def paper_under_the_body(ground: bytes, frame: PageFrame) -> str:
    from PIL import Image

    with Image.open(io.BytesIO(ground)) as image:
        scale = SAMPLE_HEIGHT / PAGE_HEIGHT
        sample = image.convert("RGB").resize((round(frame.width * scale), SAMPLE_HEIGHT), Image.Resampling.NEAREST)
    body = sample.crop(tuple(round(edge * scale) for edge in (frame.left, frame.top, frame.right, frame.foot_line)))
    pixels = body.tobytes()
    commonest, _ = Counter(pixels[place:place + 3] for place in range(0, len(pixels), 3)).most_common(1)[0]
    return commonest.hex().upper()


def is_plain_between(ground: bytes, start: float, end: float) -> bool:
    from PIL import Image

    with Image.open(io.BytesIO(ground)) as image:
        side = image.convert("RGB").crop((round(start * image.width), 0, round(end * image.width), image.height))
    return all(lowest == highest for lowest, highest in side.getextrema())


def ink_on(paper: str, colors: dict[str, str]) -> str:
    inks = [colors[name] for name in INKS if name in colors]
    readable = (ink for ink in inks if contrast_ratio(ink, paper) >= INK_CONTRAST)
    return next(readable, None) or max(inks, key=lambda ink: contrast_ratio(ink, paper))


def accents_on(paper: str, ink: str, colors: dict[str, str]) -> list[str]:
    accents = list(dict.fromkeys(colors[name] for name in ACCENTS if name in colors))
    telling = [accent for accent in accents if contrast_ratio(accent, paper) >= ACCENT_CONTRAST and color_distance(accent, ink) >= NEAREST_ACCENT_DISTANCE]
    return telling or [max(accents, key=lambda accent: contrast_ratio(accent, paper), default=ink)]
