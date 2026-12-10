import tempfile
import unittest
from pathlib import Path

from helpers import run_script

CHANGELOG = """# Changelog

## [1.3.0] — 2026-12-02
### Added
- **api:** add export (#5)
### Fixed
- handle empty input

## [1.2.0] — 2026-01-01
### Added
- old
"""


class ReleaseNotesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        (Path(self.dir.name) / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")

    def tearDown(self):
        self.dir.cleanup()

    def test_returns_exactly_the_entry_body(self):
        r = run_script("release_notes.py", "1.3.0", cwd=self.dir.name)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "### Added\n- **api:** add export (#5)\n### Fixed\n- handle empty input\n")

    def test_last_entry(self):
        r = run_script("release_notes.py", "1.2.0", cwd=self.dir.name)
        self.assertEqual(r.stdout, "### Added\n- old\n")

    def test_missing_entry_fails(self):
        self.assertEqual(run_script("release_notes.py", "9.9.9", cwd=self.dir.name).returncode, 1)

    def test_missing_changelog_fails(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(run_script("release_notes.py", "1.3.0", cwd=empty).returncode, 1)

    def test_usage(self):
        self.assertEqual(run_script("release_notes.py", cwd=self.dir.name).returncode, 2)


if __name__ == "__main__":
    unittest.main()
