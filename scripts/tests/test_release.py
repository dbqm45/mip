import json
import re
import unittest
from pathlib import Path

from helpers import commit, git, make_repo, run_script, tag


def release(repo, *args):
    return run_script("release.py", *args, "--date", "2026-12-02", cwd=repo)


def versions(repo):
    root = Path(repo)
    pyproject = re.search(r'^version = "([^"]+)"', (root / "backend/pyproject.toml").read_text(), re.M).group(1)
    pkg = json.loads((root / "frontend/package.json").read_text())["version"]
    lock = json.loads((root / "frontend/package-lock.json").read_text())
    return {pyproject, pkg, lock["version"], lock["packages"][""]["version"]}


class ReleaseTest(unittest.TestCase):
    def test_version_from_tag_and_commits(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "feat(api): add export (#5)")
        commit(repo, "fix: handle empty input")
        r = release(repo, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1.3.0", r.stdout)
        self.assertIn("minor", r.stdout)
        self.assertIn("### Added", r.stdout)

    def test_only_commits_after_the_tag_count(self):
        repo = make_repo("1.2.3")
        commit(repo, "feat!: old breaking change")
        tag(repo, "v1.2.3")
        commit(repo, "fix: a")
        self.assertIn("1.2.4", release(repo, "--dry-run").stdout)

    def test_no_tag_uses_file_version_and_all_history(self):
        repo = make_repo("0.1.0")
        commit(repo, "feat: a")
        self.assertIn("0.1.1", release(repo, "--dry-run").stdout)

    def test_non_release_tags_are_not_a_baseline(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "fix: a")
        tag(repo, "v1.9.0-rc1")
        commit(repo, "fix: b")
        r = release(repo, "--dry-run")
        self.assertIn("1.2.4", r.stdout)

    def test_phase_0_y_z(self):
        repo = make_repo("0.4.0")
        tag(repo, "v0.4.0")
        commit(repo, "feat!: reshape api")
        self.assertIn("0.5.0", release(repo, "--dry-run").stdout)

    def test_writes_all_version_files_and_changelog(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "feat(api): add export (#5)")
        commit(repo, "fix: handle empty input")
        commit(repo, "docs: describe releases")
        r = release(repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(versions(repo), {"1.3.0"})
        text = (Path(repo) / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Changelog\n\n## [1.3.0] — 2026-12-02\n"))
        self.assertIn("### Added\n- **api:** add export (#5)\n", text)
        self.assertIn("### Fixed\n- handle empty input\n", text)
        self.assertNotIn("describe releases", text)

    def test_older_entries_untouched(self):
        repo = make_repo("1.2.3")
        old = "# Changelog\n\n## [1.2.3] — 2026-01-01\n### Added\n- hand written\n"
        (Path(repo) / "CHANGELOG.md").write_text(old, encoding="utf-8")
        git(repo, "add", "-A")
        commit(repo, "docs: add changelog")
        tag(repo, "v1.2.3")
        commit(repo, "fix: a")
        release(repo)
        text = (Path(repo) / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\n\n## [1.2.3] — 2026-01-01\n### Added\n- hand written\n"))

    def test_does_not_commit_tag_or_push(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "fix: a")
        head = git(repo, "rev-parse", "HEAD")
        release(repo)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        self.assertEqual(git(repo, "tag", "--list"), "v1.2.3")

    def test_dry_run_changes_nothing(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "feat: a")
        release(repo, "--dry-run")
        self.assertEqual(git(repo, "status", "--porcelain"), "")
        self.assertFalse((Path(repo) / "CHANGELOG.md").exists())

    def test_nothing_to_release(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "docs: a")
        self.assertEqual(release(repo).returncode, 1)
        r = release(repo, "--ci")
        self.assertEqual(r.returncode, 0)
        self.assertIn("No releasable changes", r.stdout)
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_force_bump_and_explicit_version(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        commit(repo, "docs: a")
        self.assertIn("1.3.0", release(repo, "minor", "--dry-run").stdout)
        self.assertIn("2.0.0", release(repo, "major", "--dry-run").stdout)
        self.assertIn("1.2.4", release(repo, "patch", "--dry-run").stdout)
        release(repo, "1.5.0")
        self.assertEqual(versions(repo), {"1.5.0"})

    def test_refuses_lower_or_equal_version(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        for bad in ["1.2.3", "1.2.2", "0.9.0", "1.2", "v1.3.0", "nonsense"]:
            self.assertEqual(release(repo, bad).returncode, 1, bad)
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_inconsistent_version_files_fail(self):
        repo = make_repo("1.2.3")
        p = Path(repo) / "frontend/package.json"
        p.write_text(p.read_text().replace("1.2.3", "1.2.4"))
        self.assertEqual(release(repo, "--dry-run").returncode, 1)


class StateTest(unittest.TestCase):
    def state(self, repo):
        out = run_script("release.py", "--state", cwd=repo).stdout
        return dict(line.split("=", 1) for line in out.splitlines())

    def test_compute_when_tag_matches(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        self.assertEqual(self.state(repo)["state"], "compute")

    def test_compute_without_any_tag(self):
        self.assertEqual(self.state(make_repo("0.1.0"))["state"], "compute")

    def test_manual_without_any_tag_when_changelog_has_the_version(self):
        repo = make_repo("0.1.1")
        (Path(repo) / "CHANGELOG.md").write_text("# Changelog\n\n## [0.1.1] — 2026-12-02\n", encoding="utf-8")
        s = self.state(repo)
        self.assertEqual((s["state"], s["file_version"], s["tag_version"]), ("manual", "0.1.1", ""))

    def test_manual_when_file_is_ahead_of_latest_tag(self):
        repo = make_repo("1.3.0")
        tag(repo, "v1.2.3")
        s = self.state(repo)
        self.assertEqual((s["state"], s["file_version"], s["tag_version"]), ("manual", "1.3.0", "1.2.3"))

    def test_stale_when_file_is_behind_latest_tag(self):
        repo = make_repo("1.2.3")
        tag(repo, "v1.2.3")
        tag(repo, "v1.3.0")
        self.assertEqual(self.state(repo)["state"], "stale")


if __name__ == "__main__":
    unittest.main()
