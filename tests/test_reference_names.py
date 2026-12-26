import re
import subprocess
import sys
import unittest

from test_office_results import OFFICE_ENTRY, OFFICE_PATH, all_known_codes, every_definitions

from core.office_commands import TOOLS, VERBS  # noqa: E402
from core.retired_commands import RETIRED_FORMATS  # noqa: E402
from look.plain import plain_look  # noqa: E402
from look.variables import color_declarations, font_declarations  # noqa: E402
from office_guide import guide_for, references  # noqa: E402
from paperwork.forms import form_names  # noqa: E402
from schemas.schema_document import bundled_schema_names  # noqa: E402


DOCUMENTS = (OFFICE_PATH / "SKILL.md", *sorted((OFFICE_PATH / "references").rglob("*.md")))
CODE_PATTERN = re.compile(r"`([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)`")
GUIDE_PATTERN = re.compile(r"office guide((?: [a-z_]+)*)")
FLAG_PATTERN = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*[a-z0-9])")
FORM_PATTERN = re.compile(r"(?<![\w/])((?:kr|intl)/[a-z]+(?:-[a-z]+)*)\b")
PAGE_MAXIMUM = 7000
LOOK_VARIABLES = {f"--{name}" for name in color_declarations(plain_look().screen) | font_declarations(plain_look())}


def documents_text() -> str:
    return "\n".join(document.read_text(encoding="utf-8") for document in DOCUMENTS)


def guided_codes() -> set[str]:
    codes = set(all_known_codes())
    for definitions in every_definitions():
        for _, _, kinds in getattr(definitions, "GUIDE_ISSUES", ()):
            codes.update(kind.code for kind in kinds)
    return codes


def help_text() -> str:
    names = [verb.name for verb in VERBS] + [tool.name for tool in TOOLS if tool.name != "python"]
    return "\n".join(subprocess.run([sys.executable, str(OFFICE_ENTRY), name, "--help"], capture_output=True, text=True).stdout for name in names)


class ReferenceNamesTest(unittest.TestCase):
    def test_every_command_the_documents_name_exists(self):
        commands = {verb.name for verb in VERBS} | {tool.name for tool in TOOLS}
        named = set(re.findall(r"(?:`|scripts/)office ([a-z]+(?:-[a-z]+)*)\b", documents_text()))
        self.assertEqual(named - commands, set())
        self.assertEqual(named & set(RETIRED_FORMATS), set())

    def test_every_issue_code_the_documents_name_exists(self):
        named = set(CODE_PATTERN.findall(documents_text()))
        self.assertEqual(named - guided_codes(), set())

    def test_every_guide_topic_the_documents_name_answers(self):
        for words in set(GUIDE_PATTERN.findall(documents_text())):
            topic = [word for word in words.split() if word]
            with self.subTest(topic=" ".join(topic)):
                guide_for(topic[:3])

    def test_a_reference_is_named_by_its_guide_and_printed_whole_under_its_length(self):
        self.assertNotIn("references/", documents_text())
        for name, path in references().items():
            with self.subTest(name):
                page = path.read_text(encoding="utf-8").strip()
                length, printed = guide_for([name]).split("\n\n", 1)
                self.assertTrue(printed.startswith(page))
                self.assertEqual(length, f"guide {name}: {len(printed.splitlines())} lines, {len(printed):,} characters")
                self.assertLess(len(page), PAGE_MAXIMUM)

    def test_every_flag_the_documents_name_is_a_command_flag_or_a_look_variable(self):
        known_flags = set(FLAG_PATTERN.findall(help_text())) | LOOK_VARIABLES
        self.assertEqual(set(FLAG_PATTERN.findall(documents_text())) - known_flags, set())

    def test_every_form_a_document_names_exists_and_every_form_has_its_spec(self):
        named = set(FORM_PATTERN.findall(documents_text()))
        self.assertEqual(named - set(form_names()) - set(bundled_schema_names()), set())
        for name in form_names():
            self.assertTrue((OFFICE_PATH / "references" / "paperwork" / f"{name}.md").exists(), name)


if __name__ == "__main__":
    unittest.main()
