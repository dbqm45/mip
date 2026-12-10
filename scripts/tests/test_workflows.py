"""Static checks on the workflow files (no YAML parser in the stdlib, so plain text assertions)."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def read(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


class PrTitleWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = read("pr-title.yml")

    def test_runs_on_title_edits_too(self):
        self.assertRegex(self.text, r"types:\s*\[opened, edited, synchronize, reopened\]")

    def test_least_privilege_and_no_persisted_credentials(self):
        self.assertRegex(self.text, r"permissions:\s*\n\s+contents: read")
        self.assertIn("persist-credentials: false", self.text)

    def test_title_goes_through_env_not_into_the_script(self):
        self.assertIn("TITLE: ${{ github.event.pull_request.title }}", self.text)
        for line in re.findall(r"^\s*run:.*$", self.text, re.M):
            self.assertNotIn("${{", line)
        self.assertIn('scripts/check_commit_message.py "$TITLE"', self.text)

    def test_job_is_named_conventional_commit(self):
        self.assertRegex(self.text, r"name: conventional-commit")


class ReleaseWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = read("release.yml")

    def test_triggers(self):
        self.assertRegex(self.text, r"workflow_run:\s*\n\s+workflows: \[CI\]\s*\n\s+types: \[completed\]\s*\n\s+branches: \[main\]")
        self.assertIn("workflow_dispatch:", self.text)

    def test_only_trusted_runs_release(self):
        for needle in ["github.event.workflow_run.conclusion == 'success'",
                       "github.event.workflow_run.event == 'push'",
                       "github.event.workflow_run.head_branch == 'main'",
                       "github.event.workflow_run.head_repository.full_name == github.repository",
                       "github.ref == 'refs/heads/main'"]:
            self.assertIn(needle, self.text)

    def test_runs_are_queued_not_cancelled(self):
        self.assertRegex(self.text, r"concurrency:\s*\n\s+group: release\s*\n\s+cancel-in-progress: false")

    def test_read_only_by_default_write_only_where_needed(self):
        self.assertRegex(self.text, r"(?m)^permissions:\s*\n\s+contents: read")
        self.assertGreaterEqual(self.text.count("contents: write"), 3)

    def test_checks_out_the_commit_that_passed_ci(self):
        self.assertIn("ref: ${{ github.event.workflow_run.head_sha || github.sha }}", self.text)
        self.assertIn("fetch-depth: 0", self.text)
        self.assertNotIn("persist-credentials: true", self.text)

    def test_jobs_and_release_script_usage(self):
        for job in ["prepare:", "tag:", "github-release:"]:
            self.assertIn(job, self.text)
        self.assertIn("scripts/release.py --ci", self.text)
        self.assertIn("scripts/release_notes.py", self.text)
        self.assertIn("--verify-tag", self.text)
        self.assertIn("chore(release):", self.text)
        self.assertIn("41898282+github-actions[bot]@users.noreply.github.com", self.text)

    def test_tags_are_never_moved_or_deleted(self):
        self.assertNotRegex(self.text, r"git tag (-f|--force|-d)|push (-f|--force)|--delete")


if __name__ == "__main__":
    unittest.main()
