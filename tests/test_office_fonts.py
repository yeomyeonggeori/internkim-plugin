from pathlib import Path
import re
import sys
import unittest

from bundle_fixture import SHIPPED_FAMILIES, bundled_files, shipped_faces


OFFICE_SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(OFFICE_SCRIPTS_PATH))

from fonts.registry import BUNDLED_FAMILIES, CSS_GENERIC_FAMILIES, DECK, FAMILIES, FONT_DIRECTORY, ROLE_GENERIC_FAMILIES, default_family, face_facts, name_records, renderer_fonts, resolved_face  # noqa: E402

LICENSE_NAME_ID = 13
HANGUL_SYLLABLES = range(0xAC00, 0xD7A4)
DECK_KIT_STYLE = OFFICE_SCRIPTS_PATH.parent / "assets" / "deck-kit" / "deck-kit.css"
TEXT_LAYOUT_SCRIPT = OFFICE_SCRIPTS_PATH / "render" / "text_layout.mjs"
LICENSES = {"OFL.txt": "SIL Open Font License, Version 1.1", "LICENSE.txt": "Apache License"}


def shipped_font_files() -> set[Path]:
    return {path for path in bundled_files(FONT_DIRECTORY) if path.name not in (*LICENSES, "README.md")}


def license_note(family) -> str:
    return " ".join(record.toUnicode() for record in name_records(family.path(family.faces[0])) if record.nameID == LICENSE_NAME_ID)


class BundledFontRegistryTest(unittest.TestCase):
    def test_the_registry_names_every_shipped_font_file_and_nothing_else(self):
        self.assertEqual(shipped_font_files(), shipped_faces())

    def test_every_family_ships_the_license_its_file_names_and_a_readme_naming_each_file(self):
        for family in SHIPPED_FAMILIES:
            with self.subTest(family=family.name):
                directory = FONT_DIRECTORY / family.directory
                license_name = next(name for name in LICENSES if (directory / name).exists())
                self.assertIn(LICENSES[license_name], (directory / license_name).read_text(encoding="utf-8"))
                self.assertEqual("Apache" in license_note(family), license_name == "LICENSE.txt")
                readme = (directory / "README.md").read_text(encoding="utf-8")
                for path in {path for path in shipped_faces() if path.parent == directory}:
                    self.assertIn(f"`{path.name}`", readme)

    def test_the_registry_says_which_families_office_carries_as_their_files_do(self):
        for family in BUNDLED_FAMILIES:
            with self.subTest(family=family.name):
                self.assertEqual(family.is_carried_by_office, all(face_facts(family, face).can_embed_in_office for face in family.faces))

    def test_every_face_draws_every_hangul_syllable(self):
        from fontTools.ttLib import TTFont

        for path in sorted({path for family in FAMILIES for path in map(family.path, family.faces) if path.suffix != ".woff2"}):
            with self.subTest(font=path.name):
                with TTFont(str(path), lazy=True) as font:
                    covered = font.getBestCmap()
                self.assertEqual([code for code in HANGUL_SYLLABLES if code not in covered], [])

    def test_each_generic_family_keyword_reaches_exactly_one_family(self):
        generics = [entry["generic"] for entry in renderer_fonts() if entry["generic"]]
        self.assertEqual(set(generics), set(ROLE_GENERIC_FAMILIES.values()))
        for generic in ROLE_GENERIC_FAMILIES.values():
            self.assertEqual(len({entry["family"] for entry in renderer_fonts() if entry["generic"] == generic}), 1)

    def test_a_font_the_skill_does_not_ship_is_drawn_by_a_bundled_family_of_its_role(self):
        self.assertTrue(resolved_face("Times New Roman").is_substitute)
        self.assertEqual(resolved_face("Times New Roman").family, resolved_face("serif").family)
        self.assertEqual(resolved_face("An Unknown Family").family, resolved_face("sans-serif").family)
        self.assertEqual(resolved_face("Courier New").family, resolved_face("monospace").family)

    def test_a_face_is_found_by_the_family_name_its_file_carries(self):
        for family in FAMILIES:
            for face in family.faces:
                with self.subTest(face=face.file_name):
                    resolved = resolved_face(resolved_face(family.name, face.weight).typeface, face.weight)
                    self.assertEqual((resolved.family, resolved.face, resolved.is_substitute), (family, face, False))


class FontNamesOutsidePythonTest(unittest.TestCase):
    def test_the_deck_kit_names_no_font_of_its_own(self):
        declarations = re.findall(r"font-family:\s*([^;}]+)", DECK_KIT_STYLE.read_text(encoding="utf-8"))
        self.assertTrue(declarations)
        self.assertTrue(all(re.fullmatch(r"var\(--(?:display|text|figure)-font\)", declaration.strip()) for declaration in declarations), declarations)

    def test_the_page_layout_script_knows_the_same_generic_families(self):
        listed = re.search(r"genericFamilies = new Set\(\[([^\]]*)\]\)", TEXT_LAYOUT_SCRIPT.read_text(encoding="utf-8")).group(1)
        self.assertEqual(set(re.findall(r'"([^"]+)"', listed)), CSS_GENERIC_FAMILIES)


if __name__ == "__main__":
    unittest.main()
