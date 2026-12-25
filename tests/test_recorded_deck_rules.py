from pathlib import Path
import json
import os
import shutil
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_fixture import can_render  # noqa: E402

RECORDED = Path(__file__).resolve().parent / "recorded"
SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from deck.deck_logo import logo_crop_box, read_logo  # noqa: E402
from core.design_rules import render_rule_issues  # noqa: E402
from deck.deck_html import measure_for_gate  # noqa: E402
from deck.deck_look import read_deck_look  # noqa: E402
from staged_deck_fixture import look_text  # noqa: E402
from task_context_fixture import CONTEXT_VARIABLE, write_context_at  # noqa: E402


def measure_with_company_logo(path: Path, look) -> list[dict]:
    company = path / "company"
    company.mkdir()
    if (path / "logo.png").exists():
        shutil.copy(path / "logo.png", company / "logo.png")
        (company / "company-profile.json").write_text(json.dumps({"name": "Sample", "logoImage": "logo.png"}), encoding="utf-8")
    profile = company / "company-profile.json"
    context = write_context_at(company / "task-context.json", {"today": "2026-10-04", "company": {"en": str(profile)} if profile.exists() else {}})
    previous = os.environ.get(CONTEXT_VARIABLE)
    os.environ[CONTEXT_VARIABLE] = str(context)
    try:
        return measure_for_gate(path / "slides.html", look)
    finally:
        os.environ.pop(CONTEXT_VARIABLE, None)
        if previous is not None:
            os.environ[CONTEXT_VARIABLE] = previous


BALANCED = {"margin": "96px", "gap": "32px", "size-display": "64px", "size-title": "48px", "size-body": "28px", "size-small": "20px"}
AIRY = {"margin": "104px", "gap": "40px", "size-display": "72px", "size-title": "56px", "size-body": "30px", "size-small": "22px"}
RECORDED_DENSITY = {"ko_smartfarm_v2": AIRY, "ko_smartfarm_grant": AIRY}
RECORDED_COLORS = {"text": "var(--ink)", "secondary": "var(--support)", "ground": "var(--paper)", "radius": "8px", "border": "1px"}


def with_recorded_tokens(name: str, source: str) -> str:
    tokens = " ".join(f"--{token}: {value};" for token, value in (RECORDED_DENSITY.get(name, BALANCED) | RECORDED_COLORS).items())
    return source.replace("</head>", f"<style>section:not(#none) {{ {tokens} }} [data-icon] {{ flex: none; width: 1em; height: 1em; }}</style></head>", 1)


def measured(name: str, rewrite=lambda source: source) -> list:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        for source in (RECORDED / name).iterdir():
            shutil.copy(source, path / source.name)
        (path / "slides.html").write_text(with_recorded_tokens(name, rewrite((path / "slides.html").read_text(encoding="utf-8"))), encoding="utf-8")
        Image.new("RGB", (1200, 800), (90, 140, 70)).save(path / "photo.jpg")
        (path / "look.json").write_text(look_text(), encoding="utf-8")
        look, _ = read_deck_look(path)
        slides = measure_with_company_logo(path, look)
    return [issue for number, slide in enumerate(slides, start=1) for issue in render_rule_issues(slide.get("designFindings", []), f"slide {number}")]


def slides_with(issues: list, code: str) -> set[int]:
    return {int(issue.location.split()[-1]) for issue in issues if issue.kind.code == code}


def messages_of(issues: list, code: str, location: str) -> list[str]:
    return [issue.message for issue in issues if issue.kind.code == code and issue.location == location]


@unittest.skipUnless(can_render(), "the renderer is not available")
class RecordedEnglishDeckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.issues = measured("en_product_strategy")

    def test_a_thick_one_sided_border_on_a_plain_column_is_refused(self):
        self.assertIn(2, slides_with(self.issues, "ONE_SIDED_ACCENT_BAR"))


@unittest.skipUnless(can_render(), "the renderer is not available")
class SecondRoundRecordedDeckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.korean = measured("ko_smartfarm_v2")
        cls.hiring = measured("en_hiring_v2")
        cls.product = measured("en_product_v2")

    def test_a_list_that_spills_past_its_box_and_off_the_slide_is_refused_as_overflow_and_out_of_frame(self):
        self.assertEqual(slides_with(self.korean, "CONTENT_OVERFLOW"), {4})
        self.assertEqual(slides_with(self.korean, "OUT_OF_FRAME"), {4})
        for clean in (self.hiring, self.product):
            self.assertEqual(slides_with(clean, "CONTENT_OVERFLOW") | slides_with(clean, "OUT_OF_FRAME"), set())

    def test_a_logo_drawn_over_a_title_is_refused_as_overlap(self):
        placed_by_the_model = measured("en_product_v2", lambda source: source.replace(" data-logo>", ' src="logo.png">').replace("top: 40px; right: 96px; height: 44px;", "top: 88px; left: 400px; height: 44px;"))
        self.assertTrue({6, 7} <= slides_with(placed_by_the_model, "CONTENT_OVERLAP"), slides_with(placed_by_the_model, "CONTENT_OVERLAP"))
        self.assertEqual(slides_with(self.product, "CONTENT_OVERLAP"), set())

    def test_a_chart_once_squeezed_to_its_labels_by_the_page_keeps_its_height(self):
        for deck in (self.hiring, self.korean, self.product):
            self.assertEqual(slides_with(deck, "CHART_COLLAPSED"), set())


class LogoTrimTest(unittest.TestCase):
    def test_a_logo_drawn_small_inside_a_wide_white_margin_is_cropped_to_its_mark(self):
        logo = read_logo(RECORDED / "ko_smartfarm_grant" / "logo.png")
        left, top, right, bottom = logo_crop_box(logo.path)
        self.assertLess(right - left, 512 * 0.6)
        self.assertLess(bottom - top, 512 * 0.8)
        self.assertGreater(logo.width / logo.height, 0.5)
        self.assertLess(logo.width, 400)

    def test_no_wide_margin_is_left_around_the_mark(self):
        logo = read_logo(RECORDED / "ko_smartfarm_grant" / "logo.png")
        self.assertLessEqual(logo.width * logo.height, 512 * 512 * 0.45)


if __name__ == "__main__":
    unittest.main()
