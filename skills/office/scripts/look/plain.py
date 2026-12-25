from __future__ import annotations

from dataclasses import replace

from core.css_color import contrast_ratio
from look.derive import Look
from look.palette import WHITE, readable
from look.seeds import ACCENT_CONTRAST, Seeds


PLAIN = "plain"
PLAIN_INK = "16191D"
PLAIN_ACCENT = "3D4A5C"
CLEAR_SUPPORT = "4371B1"
DEEP_SUPPORT = "264673"
PLAIN_SEEDS = Seeds(
    subject="", signature="", paper=WHITE, ink=PLAIN_INK, accent=PLAIN_ACCENT, support="",
    display="Pretendard", text="Pretendard", figures="Pretendard", contrast="firm", corner="square", grouping="rule", density="regular",
)


def plain_look(brand_color: str = "") -> Look:
    accent = readable(brand_color or PLAIN_ACCENT, PLAIN_INK, (WHITE,), ACCENT_CONTRAST)
    return Look(replace(PLAIN_SEEDS, accent=accent, support=support_beside(accent)), PLAIN)


def support_beside(accent: str) -> str:
    return max((CLEAR_SUPPORT, DEEP_SUPPORT), key=lambda support: contrast_ratio(support, accent))
