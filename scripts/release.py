#!/usr/bin/env python3
"""Work out the next version from Conventional Commits and update version files + CHANGELOG.md.

Usage (run from the repository root):
  python3 scripts/release.py                 # version computed from commits since the last vX.Y.Z tag
  python3 scripts/release.py minor           # force: major | minor | patch | X.Y.Z (must be higher than current)
  python3 scripts/release.py --dry-run       # show version, kind of change and the CHANGELOG entry only
  python3 scripts/release.py --ci            # nothing to release is not an error (exit 0, no changes)
  python3 scripts/release.py --state         # print release state for the workflow (compute | manual | stale)

It never commits, tags or pushes.
"""
import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

import conventional as cv

# Every file that carries the project version. All existing ones must agree and are updated together.
VERSION_FILES = ("backend/pyproject.toml", "frontend/package.json", "frontend/package-lock.json")
CHANGELOG = "CHANGELOG.md"
_TOML_VERSION = re.compile(r'(?m)^version\s*=\s*"([^"]+)"')


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def read_file_version(root: Path, rel: str):
    text = (root / rel).read_text(encoding="utf-8")
    if rel.endswith(".toml"):
        m = _TOML_VERSION.search(text)
        return m.group(1) if m else None
    return json.loads(text).get("version")


def current_file_version(root: Path) -> str:
    found = {rel: read_file_version(root, rel) for rel in VERSION_FILES if (root / rel).exists()}
    if not found:
        raise RuntimeError("no version file found (" + ", ".join(VERSION_FILES) + ")")
    if len(set(found.values())) != 1:
        raise RuntimeError("version files disagree: " + ", ".join(f"{k}={v}" for k, v in found.items()))
    version = next(iter(found.values()))
    cv.parse_version(version or "")
    return version


def write_file_version(root: Path, rel: str, old: str, new: str):
    path = root / rel
    text = path.read_text(encoding="utf-8")
    if rel.endswith(".toml"):
        text = _TOML_VERSION.sub(f'version = "{new}"', text, count=1)
    else:
        # package.json has one top-level version, package-lock.json repeats it for the root package.
        count = 2 if rel.endswith("package-lock.json") else 1
        text = re.sub(rf'("version":\s*"){re.escape(old)}(")', rf"\g<1>{new}\g<2>", text, count=count)
    path.write_text(text, encoding="utf-8", newline="\n")
    if read_file_version(root, rel) != new:
        raise RuntimeError(f"could not update the version in {rel}")


def latest_tag():
    """Highest vX.Y.Z tag; anything else (v1.2.0-rc1, ...) is not a baseline."""
    best = None
    for name in git("tag", "--list").split():
        m = cv.TAG_RE.match(name)
        if m and (best is None or cv.parse_version(m.group(1)) > cv.parse_version(best[1])):
            best = (name, m.group(1))
    return best


def commits_since(tag):
    out = git("log", "--format=%B%x1e", f"{tag}..HEAD" if tag else "HEAD")
    parsed = (cv.parse_commit(m.strip()) for m in out.split("\x1e") if m.strip())
    return [c for c in parsed if c]


def changelog_has(root: Path, version: str) -> bool:
    path = root / CHANGELOG
    return path.exists() and f"## [{version}]" in path.read_text(encoding="utf-8")


def state(root: Path):
    file_version = current_file_version(root)
    tag = latest_tag()
    tag_version = tag[1] if tag else ""
    if tag and cv.parse_version(file_version) < cv.parse_version(tag_version):
        st = "stale"      # a newer release already exists
    elif tag and cv.parse_version(file_version) > cv.parse_version(tag_version):
        st = "manual"     # version was set by hand (chore(release) PR) and is not tagged yet
    elif not tag and changelog_has(root, file_version):
        st = "manual"     # first release: the chore(release) PR already added this version to CHANGELOG.md
    else:
        st = "compute"
    return st, file_version, tag_version


def main(argv):
    cv.use_utf8()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bump", nargs="?", help="major | minor | patch | X.Y.Z")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--ci", action="store_true")
    p.add_argument("--state", action="store_true")
    p.add_argument("--date", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    root = Path.cwd()

    try:
        st, file_version, tag_version = state(root)
        if args.state:
            print(f"state={st}\nfile_version={file_version}\ntag_version={tag_version}")
            return 0
        tag = latest_tag()
        base = tag[1] if tag else file_version
        commits = commits_since(tag[0] if tag else None)

        if args.bump:
            if args.bump in ("major", "minor", "patch"):
                new, kind = cv.bump_version(base, args.bump), f"{args.bump} (forced)"
            else:
                new, kind = args.bump, "explicit version"
                cv.parse_version(new)
            floor = max(cv.parse_version(base), cv.parse_version(file_version))
            if cv.parse_version(new) <= floor:
                print(f"error: {new} is not higher than the current version {'.'.join(map(str, floor))}")
                return 1
        else:
            kind = cv.bump_kind(commits, base)
            if kind is None:
                print(f"No releasable changes since {tag[0] if tag else 'the beginning'} "
                      "(only docs, test, ci, refactor, chore, style or build).")
                return 0 if args.ci else 1
            new = cv.bump_version(base, kind)
            if cv.parse_version(base)[0] == 0:
                kind += " (0.y.z phase)"

        date = args.date or datetime.date.today().isoformat()
        entry = cv.render_entry(new, date, commits)
        print(f"Current version: {base}\nChange: {kind}\nNew version: {new}\n"
              f"Commits considered: {len(commits)}\n--- CHANGELOG entry ---\n{entry}", end="")
        if args.dry_run:
            return 0

        for rel in VERSION_FILES:
            if (root / rel).exists():
                write_file_version(root, rel, file_version, new)
        path = root / CHANGELOG
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(cv.insert_entry(old, entry), encoding="utf-8", newline="\n")
        print(f"--- Updated {CHANGELOG} and the version files. Not committed, not tagged. ---")
        return 0
    except (RuntimeError, ValueError) as e:
        print(f"error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
