import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

REPOSITORY_PATH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_PATH / "tools"))

import build_claude_directory as edition  # noqa: E402


MANIFEST_FIELDS = {
    "name", "version", "description", "author", "homepage", "repository", "license", "keywords",
    "privacyPolicyUrl", "categories", "tags", "contributors", "_comment", "$comment",
}
AUTHOR_FIELDS = {"name", "email", "url"}
SERVER_FILE_FIELDS = {"mcpServers", "$schema", "description", "_comment", "//"}
REMOTE_SERVER_FIELDS = {"type", "url", "headers", "timeout", "alwaysLoad", "oauth", "name", "title", "displayName", "description"}
LARGEST_FIELD_BYTES = 1000
LARGEST_TEXT_TOTAL_BYTES = 500 * 1024
MOST_FILES = 512


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ClaudeDirectoryEditionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.output = Path(cls.directory.name) / "edition"
        subprocess.run([sys.executable, str(REPOSITORY_PATH / "tools" / "build_claude_directory.py"), str(cls.output)], check=True, stdout=subprocess.DEVNULL)
        cls.files = sorted(path for path in cls.output.rglob("*") if path.is_file())
        cls.text_files = [path for path in cls.files if not edition.is_image(path)]
        cls.manifest = read_json(cls.output / ".claude-plugin" / "plugin.json")

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def relative_names(self, paths):
        return [path.relative_to(self.output).as_posix() for path in paths]

    def test_every_file_is_a_type_the_directory_accepts(self):
        self.assertEqual(self.relative_names(path for path in self.files if not edition.is_accepted_type(path)), [])

    def test_every_text_file_is_utf8_without_nul_or_an_interpreter_line(self):
        for path in self.text_files:
            content = path.read_bytes()
            with self.subTest(path=path.relative_to(self.output).as_posix()):
                self.assertNotIn(b"\0", content)
                self.assertFalse(content.decode("utf-8").startswith("#!"))

    def test_text_fits_the_size_and_count_limits(self):
        self.assertLessEqual(sum(path.stat().st_size for path in self.text_files), LARGEST_TEXT_TOTAL_BYTES)
        self.assertLessEqual(len(self.files), MOST_FILES)

    def test_the_plugin_folder_holds_only_the_manifest_and_its_icon(self):
        self.assertEqual(sorted(path.name for path in (self.output / ".claude-plugin").iterdir()), ["icon.png", "plugin.json"])

    def test_the_manifest_carries_only_fields_the_directory_reads(self):
        self.assertEqual(set(self.manifest) - MANIFEST_FIELDS, set())
        self.assertEqual(set(self.manifest["author"]) - AUTHOR_FIELDS, set())
        for field, value in self.manifest.items():
            with self.subTest(field=field):
                self.assertLessEqual(len(json.dumps(value, ensure_ascii=False).encode("utf-8")), LARGEST_FIELD_BYTES)

    def test_the_manifest_matches_the_plugin(self):
        plugin = read_json(REPOSITORY_PATH / "plugin.json")
        self.assertEqual((self.manifest["name"], self.manifest["version"], self.manifest["author"]), (plugin["name"], plugin["version"], plugin["author"]))

    def test_the_server_file_declares_only_remote_servers_with_accepted_fields(self):
        server_file = read_json(self.output / ".mcp.json")
        self.assertEqual(set(server_file) - SERVER_FILE_FIELDS, set())
        self.assertTrue(server_file["mcpServers"])
        for name, server in server_file["mcpServers"].items():
            with self.subTest(server=name):
                self.assertEqual(set(server) - REMOTE_SERVER_FIELDS, set())
                self.assertIn(server["type"], {"http", "sse"})

    def test_the_skills_are_the_ones_the_rule_admits_copied_unchanged(self):
        admitted = {verdict.name for verdict in edition.judge_skills() if verdict.is_admitted}
        self.assertEqual({path.name for path in (self.output / "skills").iterdir()}, admitted)
        for path in (self.output / "skills").rglob("*"):
            if path.is_file():
                with self.subTest(path=path.relative_to(self.output).as_posix()):
                    self.assertEqual(path.read_bytes(), (REPOSITORY_PATH / path.relative_to(self.output)).read_bytes())

    def test_every_admitted_skill_names_only_tools_the_server_serves(self):
        served = edition.served_tool_names()
        references = {path.parent.name: edition.tool_references(path.read_text(encoding="utf-8")) for path in (self.output / "skills").glob("*/SKILL.md")}
        self.assertTrue(any(references.values()))
        unserved = {name: [tool for tool in tools if tool not in served] for name, tools in references.items()}
        self.assertEqual({name: tools for name, tools in unserved.items() if tools}, {})

    def test_the_readme_installs_nothing(self):
        readme = (self.output / "README.md").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(readme.split()), 40)
        self.assertEqual(edition.code_refusals(readme), [])


SKILL_WITH = "---\nname: sample\n{front_matter}\nmetadata:\n  kim.intern.tool-references: \"bash\"\n---\n\n{body}\n"


class CatalogFetchTest(unittest.TestCase):
    def fetched(self, *answers):
        with mock.patch.object(edition.urllib.request, "urlopen", side_effect=answers), mock.patch.object(edition.time, "sleep") as slept, mock.patch("sys.stderr", io.StringIO()):
            return edition.fetched_json("https://example.com/catalog.json"), [call.args[0] for call in slept.call_args_list]

    def refusal(self, status):
        error = urllib.error.HTTPError("https://example.com/catalog.json", status, "refused", {}, None)
        self.addCleanup(error.close)
        return error

    def test_a_busy_server_is_asked_again(self):
        self.assertEqual(self.fetched(self.refusal(503), io.StringIO('{"tools": []}')), ({"tools": []}, [2]))

    def test_a_missing_catalog_is_not_asked_for_again(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.fetched(self.refusal(404))

    def test_a_server_that_stays_busy_fails_the_build(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.fetched(*(self.refusal(503) for _ in range(4)))


class AdmissionRuleTest(unittest.TestCase):
    def test_a_value_with_a_quote_must_be_double_quoted(self):
        refused = SKILL_WITH.format(front_matter="description: The company's tasks.", body="Body.")
        admitted = SKILL_WITH.format(front_matter="description: \"The company's tasks.\"", body="Body.")
        self.assertEqual(edition.front_matter_refusals(refused), ["front matter line 3 has an unquoted value holding '"])
        self.assertEqual(edition.front_matter_refusals(admitted), [])

    def test_a_command_outside_a_fence_is_refused_and_inside_one_is_not(self):
        self.assertEqual(len(edition.code_refusals("Upload it with \x60curl -X PUT <url>\x60.")), 1)
        self.assertEqual(edition.code_refusals("Upload it:\n\n\x60\x60\x60sh\ncurl -X PUT <url>\n\x60\x60\x60\n"), [])

    def test_a_tool_the_server_does_not_serve_is_refused(self):
        skill = "---\nname: sample\ndescription: \"A sample.\"\nmetadata:\n  kim.intern.tool-references: \"task_add agent_only_tool\"\n---\n\nBody.\n"
        self.assertEqual(edition.tool_references(skill), ["task_add", "agent_only_tool"])
        self.assertEqual(len(edition.unserved_tool_refusals(skill, frozenset({"task_add"}))), 1)
        self.assertEqual(edition.unserved_tool_refusals(skill, frozenset({"task_add", "agent_only_tool"})), [])

    def test_an_interpreter_or_a_script_is_refused_even_inside_a_fence(self):
        refusals = edition.code_refusals("\x60\x60\x60json\n{\"command\": \"python3 <skill>/scripts/calc.py 1+1\"}\n\x60\x60\x60\n")
        self.assertEqual(len(refusals), 2)


if __name__ == "__main__":
    unittest.main()
