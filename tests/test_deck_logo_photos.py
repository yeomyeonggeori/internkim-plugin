from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image
from pptx import Presentation
import pypdfium2

from composed_deck_fixture import ASKS, COVER, POINTS, build_deck, draw_pages, write_deck
from render_fixture import can_render
from task_context_fixture import CONTEXT_VARIABLE, write_context_at


LOGO_COLOR = (20, 60, 150)
PHOTO_COLOR = (200, 120, 40)
COVERING_STYLE = """
section { position: relative; display: block; padding: 0; }
h1 { position: absolute; top: 790px; left: 40px; font-size: var(--size-title); }
"""
COVERING_PAGE = "<section><h1>A title standing where the logo would sit</h1></section>"
DARK_LOOK = {"paper": "#14213D", "ink": "#FFFFFF"}


def company_context(directory: Path, images: list[str]) -> Path:
    company_path = directory / "company"
    company_path.mkdir()
    logo = Image.new("RGBA", (240, 80), (0, 0, 0, 0))
    logo.paste(LOGO_COLOR + (255,), (20, 10, 220, 70))
    logo.save(company_path / "logo.png")
    (company_path / "company-profile.json").write_text(json.dumps({"name": "Sample", "logoImage": "logo.png"}), encoding="utf-8")
    context_path = write_context_at(company_path / "task-context.json", {"today": "2026-10-04", "company": {"en": str(company_path / "company-profile.json")}})
    state = company_path / "office"
    state.mkdir()
    (state / "deck-preparation.json").write_text(json.dumps({"images": [{"path": image} for image in images]}), encoding="utf-8")
    return context_path


def built_pdf(directory: Path, pages: list[dict], look: dict | None = None, images: list[str] | None = None) -> dict:
    context_path = company_context(directory, images or [])
    deck_path = write_deck(directory, pages, look)
    envelope = build_deck(deck_path, extension="pdf", environment={**os.environ, CONTEXT_VARIABLE: str(context_path)})
    if envelope["status"] == "error":
        raise AssertionError(envelope["summary"])
    return envelope


def pages_of(pdf_path: str | Path) -> list[Image.Image]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    return [document[index].render(scale=4 / 3).to_pil().convert("RGB") for index in range(len(document))]


def has_color_near(page: Image.Image, color: tuple[int, int, int], region: tuple[int, int, int, int]) -> bool:
    return any(all(abs(channel - wanted) <= 40 for channel, wanted in zip(pixel, color)) for _, pixel in (page.crop(region).getcolors(maxcolors=1 << 20) or []))


BOTTOM_LEFT = (40, 780, 420, 880)
BOTTOM_RIGHT = (1180, 780, 1560, 880)
TOP_RIGHT = (1180, 20, 1560, 120)
WHOLE_PAGE = (0, 0, 1600, 900)


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class LogoAndPhotoRenderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def pages(self, pages: list[dict], look: dict | None = None) -> list:
        return pages_of(built_pdf(self.directory, pages, look)["outputPath"])

    def test_the_build_places_the_logo_on_the_cover_and_the_closing_page_only(self):
        pages = self.pages([COVER, POINTS, ASKS])
        self.assertEqual([has_color_near(page, LOGO_COLOR, WHOLE_PAGE) for page in pages], [True, False, True])
        self.assertTrue(has_color_near(pages[0], LOGO_COLOR, BOTTOM_RIGHT))

    def test_a_one_page_deck_carries_the_logo_once(self):
        pages = self.pages([COVER])
        self.assertEqual(len(pages), 1)
        self.assertTrue(has_color_near(pages[0], LOGO_COLOR, WHOLE_PAGE))

    def test_the_logo_moves_to_a_corner_that_no_text_covers(self):
        context_path = company_context(self.directory, [])
        with mock.patch.dict(os.environ, {CONTEXT_VARIABLE: str(context_path)}):
            draw_pages(self.directory, [COVERING_PAGE], style=COVERING_STYLE)
        page = pages_of(self.directory / "build" / "deck.pdf")[0]
        self.assertFalse(has_color_near(page, LOGO_COLOR, BOTTOM_LEFT))
        self.assertTrue(has_color_near(page, LOGO_COLOR, BOTTOM_RIGHT) or has_color_near(page, LOGO_COLOR, TOP_RIGHT))

    def test_a_logo_on_a_dark_page_sits_on_a_white_plate(self):
        pages = self.pages([COVER | {"title": "Dark cover"}], DARK_LOOK)
        self.assertTrue(has_color_near(pages[0], (255, 255, 255), BOTTOM_RIGHT))
        self.assertTrue(has_color_near(pages[0], LOGO_COLOR, BOTTOM_RIGHT))

    def test_a_listed_photo_is_drawn_in_its_frame(self):
        (self.directory / "images").mkdir()
        photo_path = str(self.directory / "images" / "photo.jpg")
        Image.new("RGB", (800, 1200), PHOTO_COLOR).save(photo_path)
        envelope = built_pdf(self.directory, [COVER | {"photo": photo_path}, POINTS], images=[photo_path])
        self.assertTrue(has_color_near(pages_of(envelope["outputPath"])[0], PHOTO_COLOR, (1000, 100, 1500, 800)))

    def test_the_photo_and_the_logo_are_pictures_of_their_own_in_the_pptx(self):
        photo_path = self.directory / "photo.jpg"
        held_sideways = Image.Exif()
        held_sideways[0x0112] = 6
        Image.new("RGB", (1200, 800), PHOTO_COLOR).save(photo_path, exif=held_sideways)
        context_path = company_context(self.directory, [str(photo_path)])
        deck_path = write_deck(self.directory, [COVER | {"photo": str(photo_path)}, POINTS, ASKS])
        envelope = build_deck(deck_path, environment={**os.environ, CONTEXT_VARIABLE: str(context_path)})
        slides = Presentation(envelope["outputPath"]).slides
        named = [[shape.name for shape in slide.shapes if shape.name in ("Photo", "Logo", "Hybrid Background")] for slide in slides]
        self.assertEqual(named, [["Photo", "Logo"], [], ["Logo"]])
        photo = next(shape for shape in slides[0].shapes if shape.name == "Photo")
        width, height = photo.image.size
        self.assertLess(width, height)
        drawn = width * (1 - photo.crop_left - photo.crop_right) / (height * (1 - photo.crop_top - photo.crop_bottom))
        self.assertAlmostEqual(drawn, photo.width / photo.height, places=2)


if __name__ == "__main__":
    unittest.main()
