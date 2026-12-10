"""Single source of truth for Conventional Commits rules, SemVer maths and CHANGELOG rendering.

Standard library only. Every script in this directory imports its rules from here.
"""
import re
import sys
from dataclasses import dataclass
from typing import List, Optional

def use_utf8():
    """Print UTF-8 regardless of the console code page (matters on Windows)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- commit format
TYPES = ("feat", "fix", "perf", "refactor", "test", "docs", "style", "build", "ci", "chore", "revert")
MAX_DESCRIPTION = 72
FORMAT = "<type>(<scope>)!: <description>"
EXAMPLE = "feat(api): add CSV export for gaps (#42)"

SCOPE_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]*$")
HEADER_RE = re.compile(r"^(?P<type>[^\s(!:]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:(?P<space> ?)(?P<desc>.*)$")
PR_SUFFIX_RE = re.compile(r"\s\(#(?P<pr>\d+)\)$")
GENERATED_RE = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')
BREAKING_FOOTER_RE = re.compile(r"^BREAKING[ -]CHANGE: ?(?P<text>.*)$")


def is_generated(subject: str) -> bool:
    """Messages git writes itself are not checked and do not influence the version."""
    return bool(GENERATED_RE.match(subject))


def _split_pr(description: str):
    m = PR_SUFFIX_RE.search(description)
    if not m:
        return description, None
    return description[:m.start()], m.group("pr")


def lint(message: str) -> List[str]:
    """Return a list of human-readable problems; empty means the message is valid."""
    subject = (message.splitlines() or [""])[0]
    if is_generated(subject):
        return []
    m = HEADER_RE.match(subject)
    if not m:
        return [f"header must look like `{FORMAT}`"]
    errors = []
    if m["type"] not in TYPES:
        errors.append(f"unknown type `{m['type']}` (allowed: {', '.join(TYPES)})")
    if m["scope"] is not None and not SCOPE_RE.match(m["scope"]):
        errors.append(f"invalid scope `{m['scope']}`: use lowercase letters, digits, `.`, `_`, `/`, `-`, "
                      "starting with a letter or digit")
    if not m["space"]:
        errors.append("missing space after the colon")
    description, _ = _split_pr(m["desc"])
    if not description.strip():
        errors.append("description is empty")
    else:
        if description != description.lstrip():
            errors.append("description must not start with whitespace")
        if len(description) > MAX_DESCRIPTION:
            errors.append(f"description is {len(description)} characters long (max {MAX_DESCRIPTION}, "
                          "a trailing ` (#NN)` is not counted)")
        if description.rstrip().endswith("."):
            errors.append("description must not end with a period")
    return errors


@dataclass(frozen=True)
class Commit:
    type: str
    scope: Optional[str]
    description: str
    pr: Optional[str]
    breaking: bool
    breaking_note: Optional[str]


def parse_commit(message: str) -> Optional[Commit]:
    """Parse a commit message; None for generated messages and anything that is not a known type."""
    lines = message.splitlines() or [""]
    subject = lines[0]
    if is_generated(subject):
        return None
    m = HEADER_RE.match(subject)
    if not m or m["type"] not in TYPES:
        return None
    description, pr = _split_pr(m["desc"])
    note = None
    footer = False
    for line in lines[1:]:
        fm = BREAKING_FOOTER_RE.match(line)
        if fm:
            footer = True
            note = fm["text"].strip() or None
            break
    return Commit(m["type"], m["scope"] or None, description.strip(), pr, bool(m["bang"]) or footer, note)


# ---------------------------------------------------------------- SemVer
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+)$")
_RANK = {"patch": 1, "minor": 2, "major": 3}


def parse_version(text: str):
    m = VERSION_RE.match(text)
    if not m:
        raise ValueError(f"`{text}` is not a version in the X.Y.Z form")
    return tuple(int(p) for p in m.groups())


def bump_version(version: str, kind: str) -> str:
    major, minor, patch = parse_version(version)
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"unknown bump kind `{kind}`")


def bump_kind(commits, current_version: str) -> Optional[str]:
    """Most serious change since the last release; None when nothing needs releasing.

    From 1.0.0: breaking -> major, feat -> minor, fix/perf -> patch.
    In the 0.y.z phase everything shifts one level down (breaking -> minor, the rest -> patch).
    Moving to 1.0.0 is never automatic.
    """
    best = None
    for c in commits:
        if c.breaking:
            level = "major"
        elif c.type == "feat":
            level = "minor"
        elif c.type in ("fix", "perf"):
            level = "patch"
        else:
            continue
        if best is None or _RANK[level] > _RANK[best]:
            best = level
    if best and parse_version(current_version)[0] == 0:
        best = {"major": "minor", "minor": "patch", "patch": "patch"}[best]
    return best


# ---------------------------------------------------------------- CHANGELOG
# Keep a Changelog sections. A breaking commit is listed only under Breaking (never twice).
# feat -> Added, fix and perf -> Fixed; other types never appear.
CHANGELOG_HEADER = "# Changelog\n\n"
ENTRY_RE = re.compile(r"(?m)^## \[")


def _line(c: Commit) -> str:
    prefix = f"**{c.scope}:** " if c.scope else ""
    pr = f" (#{c.pr})" if c.pr else ""
    return f"- {prefix}{c.description}{pr}\n"


def render_entry(version: str, date: str, commits) -> str:
    sections = {"Breaking": [], "Added": [], "Fixed": []}
    for c in commits:
        if c.breaking:
            text = _line(c)
            if c.breaking_note:
                text += f"  - {c.breaking_note}\n"
            sections["Breaking"].append(text)
        elif c.type == "feat":
            sections["Added"].append(_line(c))
        elif c.type in ("fix", "perf"):
            sections["Fixed"].append(_line(c))
    out = f"## [{version}] — {date}\n"
    for name, lines in sections.items():
        if lines:
            out += f"### {name}\n" + "".join(lines)
    return out


def insert_entry(changelog: str, entry: str) -> str:
    """Put a new entry above the existing ones; older entries stay byte-for-byte untouched."""
    if not changelog.strip():
        return CHANGELOG_HEADER + entry
    m = ENTRY_RE.search(changelog)
    if not m:
        return changelog.rstrip("\n") + "\n\n" + entry
    return changelog[:m.start()] + entry + "\n" + changelog[m.start():]


def extract_entry(changelog: str, version: str) -> Optional[str]:
    """Body of one version's entry (without its `## [X.Y.Z]` heading), or None."""
    m = re.search(rf"(?m)^## \[{re.escape(version)}\][^\n]*\n", changelog)
    if not m:
        return None
    rest = changelog[m.end():]
    nxt = ENTRY_RE.search(rest)
    return (rest[:nxt.start()] if nxt else rest).strip("\n")
