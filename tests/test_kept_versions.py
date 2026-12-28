from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from core.source_snapshot import write_source  # noqa: E402
from delivery import kept_versions  # noqa: E402


class KeptVersionsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        (self.directory / "tmp").mkdir()
        parent = mock.patch.object(kept_versions, "VERSIONS_PARENT", self.directory / "tmp")
        parent.start()
        self.addCleanup(parent.stop)

    def keep(self, content: str, at: str, name: str = "notice.pdf") -> Path:
        path, page = self.directory / name, self.directory / "notice.html"
        path.write_text(content, encoding="utf-8")
        page.write_text(f"<h1>{content}</h1>", encoding="utf-8")
        write_source(path, {"command": "office create", "arguments": [str(path), str(page)], "page": str(page)})
        with mock.patch.object(kept_versions, "TIME_FORMAT", at):
            return kept_versions.keep_version(path)

    def test_each_version_stays_as_it_was_delivered_with_its_source(self):
        first, second = self.keep("Closed on Monday", "20261228-101500"), self.keep("Closed on Tuesday", "20261228-102000")
        self.assertEqual([first.name, second.name], ["20261228-101500-notice.pdf", "20261228-102000-notice.pdf"])
        self.assertEqual((first / "notice.pdf").read_text(encoding="utf-8"), "Closed on Monday")
        self.assertEqual((first / "notice.html").read_text(encoding="utf-8"), "<h1>Closed on Monday</h1>")
        self.assertTrue((first / "notice.pdf.source.json").is_file())
        self.assertEqual((second / "notice.html").read_text(encoding="utf-8"), "<h1>Closed on Tuesday</h1>")

    def test_a_deck_keeps_the_outline_and_the_look_it_was_built_from(self):
        deck = self.directory / "artifacts" / "rules"
        (deck / "build").mkdir(parents=True)
        for name in ("outline.json", "look.json", "photo.png"):
            (deck / name).write_text(name, encoding="utf-8")
        built = deck / "build" / "rules.pptx"
        built.write_text("deck", encoding="utf-8")
        write_source(built, {"command": "office create", "arguments": [str(built), str(deck)]})
        kept = kept_versions.keep_version(built)
        self.assertEqual(sorted(path.name for path in kept.iterdir()), ["look.json", "outline.json", "rules.pptx", "rules.pptx.source.json"])

    def test_the_same_file_delivered_again_is_kept_once(self):
        self.assertEqual(self.keep("Closed on Monday", "20261228-101500"), self.keep("Closed on Monday", "20261228-102000"))

    def test_only_the_newest_versions_stay(self):
        with mock.patch.object(kept_versions, "VERSIONS_KEPT_MAXIMUM", 2):
            versions = [self.keep(f"version {number}", f"20261228-10150{number}") for number in range(3)]
        self.assertEqual([version.exists() for version in versions], [False, True, True])

    def test_nobody_else_can_open_the_versions_and_a_directory_they_could_open_is_refused(self):
        directory = self.keep("Closed on Monday", "20261228-101500").parent
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        directory.chmod(0o755)
        with self.assertRaises(PermissionError):
            self.keep("Closed on Tuesday", "20261228-102000")


if __name__ == "__main__":
    unittest.main()
