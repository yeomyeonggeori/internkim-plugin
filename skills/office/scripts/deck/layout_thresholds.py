from __future__ import annotations

from core.design_rules import deck_rule_requests, render_rule_requests
from deck.deck_kit import slide_size
from deck.deck_look import look_limits
from look.derive import Look
from powerpoint.definitions import BACKGROUND_SHARE_OF_SLIDE, DISTORTION_TOLERANCE, OVERLAP_RATIO


TEXT_PREVIEW_LENGTH = 40
IMAGE_UPSCALE_MAXIMUM = 1.5
# WCAG 2.2 success criterion 1.4.3: 4.5:1, or 3:1 for text of 24px, or 18.66px bold
TEXT_CONTRAST_MINIMUM = 4.5
LARGE_TEXT_CONTRAST_MINIMUM = 3.0
LARGE_TEXT_PIXELS = 24
LARGE_BOLD_TEXT_PIXELS = 18.66
# WCAG 2.2 success criterion 1.4.11, which leaves out pure decoration
ICON_CONTRAST_MINIMUM = 3.0
DECORATION_INK_MAXIMUM = 0.5


def large_text_thresholds(page_width: float) -> dict[str, float]:
    return {"largeTextShareOfWidth": LARGE_TEXT_PIXELS / page_width, "largeBoldTextShareOfWidth": LARGE_BOLD_TEXT_PIXELS / page_width}


def renderer_thresholds() -> dict[str, object]:
    return large_text_thresholds(slide_size()[0]) | {
        "overlapRatioMinimum": OVERLAP_RATIO,
        "aspectRatioTolerance": DISTORTION_TOLERANCE,
        "textPreviewLength": TEXT_PREVIEW_LENGTH,
        "backgroundShareOfSlide": BACKGROUND_SHARE_OF_SLIDE,
        "imageUpscaleMaximum": IMAGE_UPSCALE_MAXIMUM,
        "textContrastMinimum": TEXT_CONTRAST_MINIMUM,
        "largeTextContrastMinimum": LARGE_TEXT_CONTRAST_MINIMUM,
        "iconContrastMinimum": ICON_CONTRAST_MINIMUM,
        "faintInkMaximum": DECORATION_INK_MAXIMUM,
    }


def gate_thresholds(look: Look) -> dict[str, object]:
    return renderer_thresholds() | {"slideSize": {"width": slide_size()[0], "height": slide_size()[1]}, "designRules": render_rule_requests(limits=look_limits(look))} | deck_rule_requests()
