import unittest

import helpers  # noqa: F401  (puts scripts/ on sys.path)
import conventional as cv


def kind(messages, current="1.2.3"):
    commits = [c for c in (cv.parse_commit(m) for m in messages) if c]
    return cv.bump_kind(commits, current)


class LintTest(unittest.TestCase):
    def test_valid_messages(self):
        for msg in ["feat(api): add export", "fix!: drop v1 endpoint", "docs: describe releases",
                    "feat(api): add export (#12)", "chore(release): 1.2.3", "refactor(ui/layout)!: split shell",
                    "revert: undo export", "feat(a.b_c-d/e): ok"]:
            self.assertEqual(cv.lint(msg), [], msg)

    def test_invalid_messages(self):
        cases = {
            "add export": "header",
            ": add export": "header",
            "wip: add export": "unknown type",
            "feat(Api): add export": "scope",
            "feat(-api): add export": "scope",
            "feat():  add export": "scope",
            "feat:add export": "space",
            "feat: " + "x" * 73: "73",
            "feat: add export.": "period",
            "feat: ": "description",
        }
        for msg, needle in cases.items():
            errors = cv.lint(msg)
            self.assertTrue(errors, msg)
            self.assertTrue(any(needle in e for e in errors), f"{msg!r} -> {errors}")

    def test_length_limit_counts_description_without_pr_suffix(self):
        self.assertEqual(cv.lint("feat: " + "x" * 72), [])
        self.assertEqual(cv.lint("feat: " + "x" * 72 + " (#123)"), [])
        self.assertTrue(cv.lint("feat: " + "x" * 73 + " (#123)"))

    def test_generated_messages_are_skipped(self):
        for msg in ["Merge branch 'x' into main", 'Revert "feat: x"', "fixup! feat: x", "squash! fix: y", "amend! docs: z"]:
            self.assertEqual(cv.lint(msg), [], msg)
            self.assertIsNone(cv.parse_commit(msg))

    def test_only_first_line_and_footers_matter(self):
        self.assertEqual(cv.lint("feat: add x\n\nWhy: because.\n\nRefs: #1"), [])


class ParseTest(unittest.TestCase):
    def test_parse_fields(self):
        c = cv.parse_commit("feat(api)!: add export (#12)\n\nbody\n\nBREAKING CHANGE: rename flag")
        self.assertEqual((c.type, c.scope, c.description, c.pr, c.breaking), ("feat", "api", "add export", "12", True))
        self.assertEqual(c.breaking_note, "rename flag")

    def test_breaking_footer_variants(self):
        self.assertTrue(cv.parse_commit("fix: x\n\nBREAKING-CHANGE: y").breaking)
        self.assertTrue(cv.parse_commit("fix: x\n\nBREAKING CHANGE: y").breaking)
        self.assertFalse(cv.parse_commit("fix: x\n\nbreaking change in prose").breaking)

    def test_unknown_type_is_not_a_commit(self):
        self.assertIsNone(cv.parse_commit("wip: stuff"))


class BumpTest(unittest.TestCase):
    def test_no_release_types(self):
        self.assertIsNone(kind(["docs: a", "test: b", "ci: c", "refactor: d", "chore: e", "style: f", "build: g"]))

    def test_after_1_0_0(self):
        self.assertEqual(kind(["fix: a"]), "patch")
        self.assertEqual(kind(["perf: a"]), "patch")
        self.assertEqual(kind(["fix: a", "feat: b"]), "minor")
        self.assertEqual(kind(["feat: a", "fix!: b"]), "major")
        self.assertEqual(kind(["fix: a\n\nBREAKING CHANGE: x"]), "major")
        self.assertEqual(kind(["chore!: drop node 18"]), "major")

    def test_phase_0_y_z(self):
        self.assertEqual(kind(["feat: a"], "0.4.0"), "patch")
        self.assertEqual(kind(["fix: a"], "0.4.0"), "patch")
        self.assertEqual(kind(["feat!: a"], "0.4.0"), "minor")
        self.assertEqual(kind(["feat: a", "fix: b"], "0.4.0"), "patch")
        self.assertIsNone(kind(["docs: a"], "0.4.0"))


class VersionTest(unittest.TestCase):
    def test_bump(self):
        self.assertEqual(cv.bump_version("1.2.3", "major"), "2.0.0")
        self.assertEqual(cv.bump_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(cv.bump_version("1.2.3", "patch"), "1.2.4")

    def test_parse_and_compare(self):
        self.assertEqual(cv.parse_version("1.10.0"), (1, 10, 0))
        self.assertGreater(cv.parse_version("1.10.0"), cv.parse_version("1.9.9"))
        for bad in ["1.2", "v1.2.3", "1.2.3-rc1", "a.b.c"]:
            with self.assertRaises(ValueError):
                cv.parse_version(bad)


class ChangelogTest(unittest.TestCase):
    def entry(self, messages):
        return cv.render_entry("1.3.0", "2026-12-02", [cv.parse_commit(m) for m in messages])

    def test_sections_scope_and_pr(self):
        text = self.entry(["feat(api): add export (#5)", "fix: handle empty input", "perf(db): cache lookups (#7)",
                           "docs: ignored", "fix(ui)!: drop legacy tab (#9)\n\nBREAKING CHANGE: use the new tab"])
        self.assertEqual(text, (
            "## [1.3.0] — 2026-12-02\n"
            "### Breaking\n"
            "- **ui:** drop legacy tab (#9)\n"
            "  - use the new tab\n"
            "### Added\n"
            "- **api:** add export (#5)\n"
            "### Fixed\n"
            "- handle empty input\n"
            "- **db:** cache lookups (#7)\n"))

    def test_empty_sections_are_omitted(self):
        text = self.entry(["fix: a"])
        self.assertNotIn("### Added", text)
        self.assertNotIn("### Breaking", text)

    def test_insert_keeps_older_entries(self):
        old = "# Changelog\n\n## [1.2.0] — 2026-01-01\n### Added\n- old\n"
        new = cv.insert_entry(old, "## [1.3.0] — 2026-12-02\n### Fixed\n- new\n")
        self.assertTrue(new.startswith("# Changelog\n\n## [1.3.0]"))
        self.assertIn("\n\n## [1.2.0] — 2026-01-01\n### Added\n- old\n", new)

    def test_insert_into_empty(self):
        new = cv.insert_entry("", "## [0.1.1] — 2026-12-02\n### Fixed\n- x\n")
        self.assertTrue(new.startswith("# Changelog\n\n## [0.1.1]"))

    def test_extract_entry(self):
        text = cv.insert_entry("# Changelog\n\n## [1.2.0] — 2026-01-01\n### Added\n- old\n",
                               "## [1.3.0] — 2026-12-02\n### Fixed\n- new\n")
        self.assertEqual(cv.extract_entry(text, "1.3.0"), "### Fixed\n- new")
        self.assertEqual(cv.extract_entry(text, "1.2.0"), "### Added\n- old")
        self.assertIsNone(cv.extract_entry(text, "9.9.9"))


if __name__ == "__main__":
    unittest.main()
