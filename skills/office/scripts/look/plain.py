from __future__ import annotations

from dataclasses import replace

from look.derive import Look
from look.palette import WHITE, readable
from look.seeds import ACCENT_CONTRAST, Seeds


PLAIN = "plain"
PLAIN_INK = "16191D"
PLAIN_ACCENT = "3D4A5C"
PLAIN_SEEDS = Seeds(
    subject="", signature="", paper=WHITE, ink=PLAIN_INK, accent=PLAIN_ACCENT, support="",
    display="Pretendard", text="Pretendard", figures="Pretendard", contrast="firm", corner="square", grouping="rule", density="regular",
)


def plain_look(brand_color: str = "") -> Look:
    if not brand_color:
        return Look(PLAIN_SEEDS, PLAIN)
    return Look(replace(PLAIN_SEEDS, accent=readable(brand_color, PLAIN_INK, (WHITE,), ACCENT_CONTRAST)), PLAIN)
