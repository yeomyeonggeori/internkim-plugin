import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest import mock

import doc_fixture  # noqa: F401
from core.css_color import contrast_ratio, hex_oklch
from fonts.docx_embedding import named_faces
from fonts.pptx_embedding import run_font
from fonts.registry import BUNDLED_FAMILIES, shipped_family, typeface
from look import choose
from look.charts import SERIES_TONES, series_color
from look.derive import Look
from look.families import embedding_issues
from look.palette import can_fill_a_page, filled_palette, inverse_palette, print_palette, screen_palette
from look.plain import PLAIN, plain_look
from look.seeds import contrast_problems, read_seeds, seeds_of


HARBOR = {
    "subject": "wet rope, enamel fish crates, harbor lamps before dawn", 
    "paper": "#F2EFE6", "ink": "#152230", "accent": "#0B6E8A", "support": "#C77B1E",
    "display": "Paperlogy", "text": "Pretendard", "contrast": "firm", "corner": "square", "grouping": "rule", "density": "regular",
}
READ_ON = {
    "ink": ("paper", "surface", "tint", "support-tint"), "muted": ("paper", "surface"), "accent-text": ("paper", "surface", "tint"),
    "support-text": ("paper", "surface", "support-tint"), "negative": ("paper", "surface", "negative-tint"), "on-accent": ("accent",),
}


def random_seeds(generator):
    color = lambda: f"#{generator.randrange(1 << 24):06X}"
    return {**HARBOR, "paper": color(), "ink": color(), "accent": color(), "support": color()}


class PaletteTest(unittest.TestCase):
    def test_every_text_color_reads_on_every_ground_it_can_stand_on(self):
        generator, tried = random.Random(7), 0
        while tried < 400:
            seeds, problems = seeds_of(random_seeds(generator), "look.json")
            if problems:
                continue
            tried += 1
            screen = screen_palette(seeds)
            for palette in (screen, print_palette(seeds), inverse_palette(screen)):
                for ink, grounds in READ_ON.items():
                    for ground in grounds:
                        self.assertGreaterEqual(contrast_ratio(palette[ink], palette[ground]), 4.5, (ink, ground, palette, seeds))
            filled = filled_palette(screen)
            for ink in ("ink", "muted", "accent-text"):
                self.assertGreaterEqual(contrast_ratio(filled[ink], filled["paper"]), 4.5, (ink, filled))

    def test_an_accent_fills_a_page_only_when_light_text_reads_on_it_or_it_is_bright(self):
        on_light, on_dark = HARBOR, {**HARBOR, "paper": "#14172B", "ink": "#F1EFE6"}
        for look, accent, fills in ((on_light, "#0B6E8A", True), (on_light, "#8E2C48", True), (on_dark, "#F28C28", True), (on_dark, "#FFC20E", True), (on_light, "#B7791F", False), (on_light, "#A0785A", False), (on_dark, "#7C8B95", False)):
            with self.subTest(accent=accent):
                self.assertEqual(can_fill_a_page(screen_palette(seeds_of({**look, "accent": accent}, "look.json")[0])), fills)

    def test_a_dark_look_prints_as_its_paper_color_on_white(self):
        seeds, _ = seeds_of({**HARBOR, "paper": "#14172B", "ink": "#F1EFE6", "accent": "#F2A93B"}, "look.json")
        look = Look(seeds)
        self.assertTrue(look.is_dark)
        self.assertEqual((look.print["paper"], look.print["ink"]), ("FFFFFF", "14172B"))

    def test_the_theme_carries_the_palette_an_office_app_restyles(self):
        look = Look(seeds_of(HARBOR, "look.json")[0])
        theme = look.theme_colors(look.print)
        self.assertEqual((theme["lt1"], theme["dk1"], theme["accent1"], theme["accent2"]), ("FFFFFF", "152230", "0B6E8A", "C77B1E"))


class SeriesColorsTest(unittest.TestCase):
    def test_every_series_of_a_chart_shows_on_paper_in_a_color_of_its_own(self):
        for look in (plain_look(), plain_look("0B5FFF"), Look(seeds_of(HARBOR, "look.json")[0])):
            colors = [series_color(look.print, index) for index in range(len(SERIES_TONES))]
            self.assertEqual(len(set(colors)), len(SERIES_TONES), colors)
            self.assertGreater(min(contrast_ratio(color, look.print["paper"]) for color in colors), 1.5, colors)


class PaperTest(unittest.TestCase):
    def paper(self, paper, contrast="firm", ink="#14181C", accent="#B8321E"):
        return seeds_of({**HARBOR, "paper": paper, "ink": ink, "contrast": contrast, "accent": accent}, "look.json")[0].paper

    def test_a_paper_keeps_its_hue_and_becomes_a_page_text_rests_on(self):
        for given in ("#FFE08A", "#D3D9DC", "#F6D743", "#7FB2D9", "#E88BA0"):
            lightness, chroma, hue = hex_oklch(self.paper(given))
            self.assertGreaterEqual(lightness, 0.94)
            self.assertLessEqual(chroma, 0.05)
            self.assertLess(abs(hue - hex_oklch(given)[2]), 12)
        self.assertLess(hex_oklch(self.paper("#4A2D7A", ink="#F4F1EA", accent="#F2A93B"))[0], 0.31)

    def test_a_louder_file_may_stand_on_a_stronger_paper(self):
        quiet, firm, loud = (hex_oklch(self.paper("#FFE08A", contrast))[1] for contrast in ("quiet", "firm", "loud"))
        self.assertTrue(quiet < firm < loud)

    def test_a_paper_already_at_rest_is_left_as_written(self):
        for rested in ("#F1F3F4", "#FFFFFF", self.paper("#FFE08A")):
            self.assertEqual(self.paper(rested), rested.lstrip("#"))


class ChosenLookTest(unittest.TestCase):
    def answer(self, **changes):
        return {**HARBOR, "subject": ["wet rope", "enamel fish crates", "harbor lamps before dawn"], choose.ACCENT_SOURCE: "subject", **changes}

    def chosen(self, *answers, brand=""):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(choose, "brand_color", return_value=brand), mock.patch.object(choose.script_host, "generate", side_effect=[{"answer": answer} for answer in answers]):
            path = Path(directory, "report.docx")
            look = choose.look_for(path, choose.FileSubject("Harbor report", ()))
            return look, choose.look_path_for(path).is_file()

    def test_a_chosen_look_is_kept_beside_the_file(self):
        look, is_kept = self.chosen(self.answer())
        self.assertEqual((look.source, look.seeds.subject, is_kept), (choose.CHOSEN, HARBOR["subject"].replace(", ", "; "), True))

    def test_an_unreadable_answer_is_asked_again_and_then_left_plain(self):
        faint = self.answer(ink="#8A8F98")
        self.assertEqual(self.chosen(faint, self.answer())[0].source, choose.CHOSEN)
        look, is_kept = self.chosen(faint, faint)
        self.assertEqual((look.source, is_kept), (PLAIN, False))

    def test_a_brand_color_is_the_accent_unless_the_request_names_a_color(self):
        accents = [self.chosen(self.answer(accentSource=source), brand="0B5FFF")[0].seeds.accent for source in ("subject", "brand", choose.ASKED_FOR)]
        self.assertEqual(accents, ["0B5FFF", "0B5FFF", HARBOR["accent"].lstrip("#")])

    def test_every_family_the_model_may_name_is_one_the_look_accepts(self):
        properties = choose.schema()["properties"]
        for field in ("display", "text"):
            for family in properties[field]["enum"]:
                self.assertEqual(seeds_of({**HARBOR, field: family}, "look.json")[1], [])
            self.assertNotIn("D2Coding", properties[field]["enum"])

    def test_every_family_a_look_call_offers_travels_in_a_word_file_and_in_a_deck(self):
        properties = choose.schema()["properties"]
        for family in map(shipped_family, {*properties["display"]["enum"], *properties["text"]["enum"]}):
            for face in family.faces:
                with self.subTest(face=face.file_name):
                    self.assertTrue(named_faces(typeface(family, face)))
                    self.assertTrue(run_font(family.name, face.weight).embedded_face.allows_embedding)

    def test_a_family_the_person_names_is_kept_and_the_file_that_cannot_carry_it_says_so(self):
        left_out = next(family.name for family in BUNDLED_FAMILIES if not family.is_carried_by_office)
        looks = {name: Look(seeds_of({**HARBOR, "display": name}, "look.json")[0]) for name in (left_out, HARBOR["display"])}
        codes = {name: [issue.kind.code for issue in embedding_issues(look, Path("report.docx"))] for name, look in looks.items()}
        self.assertEqual((looks[left_out].seeds.display, codes), (left_out, {left_out: ["FONT_NOT_EMBEDDED"], HARBOR["display"]: []}))


class SeedsTest(unittest.TestCase):
    def problems(self, **changes):
        return " ".join(issue.message for issue in seeds_of({**HARBOR, **changes}, "look.json")[1])

    def test_a_look_that_cannot_be_read_or_built_is_refused(self):
        self.assertEqual(self.problems(), "")
        self.assertIn("ink on paper", self.problems(ink="#8A8F98"))
        self.assertIn("accent on paper", self.problems(accent="#EFE3C8"))
        self.assertIn("nearly the same color", self.problems(accent="#152231"))
        self.assertIn("Comic Sans", self.problems(display="Comic Sans"))
        self.assertIn("contrast", self.problems(contrast="shouting"))
        self.assertIn("paper", self.problems(paper="cream"))

    def test_a_font_the_person_asked_for_is_known(self):
        self.assertEqual(seeds_of({**HARBOR, "display": "Sample Sans"}, "look.json", ("Sample Sans",))[1], [])

    def test_a_look_file_reads_back_as_it_was_written(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "look.json")
            path.write_text(json.dumps(HARBOR), encoding="utf-8")
            self.assertEqual(read_seeds(path)[0].to_json(), HARBOR)
            path.write_text("{", encoding="utf-8")
            self.assertIn("is not JSON", read_seeds(path)[1][0].message)

    def test_a_large_reading_size_grows_the_text_more_than_the_titles_and_only_when_stated(self):
        regular, large = (Look(seeds_of(HARBOR | reading, "look.json")[0]) for reading in ({}, {"reading": "large"}))
        self.assertEqual((regular.reading_scale, large.seeds.to_json()["reading"], "reading" in regular.seeds.to_json()), (1, "large", False))
        self.assertGreaterEqual(large.print_sizes.body, 14)
        self.assertLess(large.print_sizes.title / regular.print_sizes.title, large.reading_scale)
        self.assertEqual(large.slide_sizes, regular.slide_sizes)
        self.assertIn("reading", self.problems(reading="huge"))
        self.assertIn("reading", choose.schema()["required"])

    def test_the_plain_look_reads_and_takes_a_brand_color(self):
        self.assertEqual(contrast_problems(plain_look().seeds, "plain"), [])
        self.assertEqual(plain_look("0B5FFF").seeds.accent, "0B5FFF")
        self.assertGreaterEqual(contrast_ratio(plain_look("FFE100").seeds.accent, "FFFFFF"), 3.0)

    def test_the_plain_look_tells_an_input_from_a_result_in_its_own_hue(self):
        own_hue = hex_oklch(plain_look().seeds.accent)[2]
        for brand in ("", "C2272D", "0B5FFF", "FFE100", "6B7280"):
            seeds = plain_look(brand).seeds
            self.assertLess(abs(hex_oklch(seeds.support)[2] - own_hue), 15, brand)
            self.assertGreater(hex_oklch(seeds.support)[1], 0.08, brand)
            self.assertGreater(contrast_ratio(seeds.support, seeds.accent), 1.5, brand)


if __name__ == "__main__":
    unittest.main()
