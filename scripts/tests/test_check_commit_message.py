import tempfile
import unittest
from pathlib import Path

from helpers import run_script


class CheckCommitMessageCliTest(unittest.TestCase):
    def test_valid_message(self):
        r = run_script("check_commit_message.py", "feat(api): add export (#12)")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("✓ Conventional Commit", r.stdout)

    def test_invalid_message_lists_errors_format_and_example(self):
        r = run_script("check_commit_message.py", "Wip: add export.")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown type", out)
        self.assertIn("period", out)
        self.assertIn("<type>(<scope>)!: <description>", out)
        self.assertIn("Example", out)

    def test_too_long_reports_character_count(self):
        r = run_script("check_commit_message.py", "feat: " + "x" * 80)
        self.assertEqual(r.returncode, 1)
        self.assertIn("80", r.stdout + r.stderr)

    def test_no_arguments_prints_help(self):
        r = run_script("check_commit_message.py")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Usage", r.stdout + r.stderr)

    def test_file_mode_reads_first_line_and_ignores_comments(self):
        with tempfile.TemporaryDirectory() as d:
            ok = Path(d) / "msg"
            ok.write_text("fix: handle empty input\n\nBody.\n\n# Please enter the commit message\n", encoding="utf-8")
            self.assertEqual(run_script("check_commit_message.py", "--file", str(ok)).returncode, 0)
            bad = Path(d) / "bad"
            bad.write_text("handle empty input\n", encoding="utf-8")
            self.assertEqual(run_script("check_commit_message.py", "--file", str(bad)).returncode, 1)

    def test_generated_merge_message_passes(self):
        self.assertEqual(run_script("check_commit_message.py", "Merge branch 'x' into main").returncode, 0)


if __name__ == "__main__":
    unittest.main()
