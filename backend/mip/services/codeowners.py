"""The owner of a feature from the CODEOWNERS file of the repository it was found in (todo #09).

The scanner reads the file (GitHub looks in `.github/`, then in the root, then in `docs/`) and keeps its rules with the snapshot.
A feature found in the code has evidence: files. Each file is matched against the rules of its snapshot, the way GitHub does it
(the last rule that matches wins, and a rule with no owner takes the owner away), and the feature gets the owner of most of its
files. When all of its files agree that is CONFIRMED; when they differ it is PROBABLE and the owner with most files is named.

What a person said wins over this: an owner set by hand or taken from a table is never changed here. An owner from
CODEOWNERS is kept up to date: when the file changes, the owner follows it, and when it no longer names anybody the owner goes.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import OwnerCertainty, OwnerSource
from ..models import Decision, Evidence, MigrationRequirement, Project, RepositorySnapshot

LOCATIONS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")  # the order GitHub uses
MAX_BYTES, MAX_RULES = 262_144, 5_000
OWNER_NAMES_KEY = "owner_names"  # in Project.config: {"@org/sparks": "Sparks"}, to give a handle a name people use


def parse(text: str) -> list[list[Any]]:
    """The rules of a CODEOWNERS file as [pattern, [owners]], in file order. A rule with no owner is kept: it takes ownership away."""
    rules: list[list[Any]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        pattern, *owners = line.split()
        if pattern.startswith("!") or pattern.startswith("["):  # not part of the format
            continue
        rules.append([pattern, owners])
        if len(rules) >= MAX_RULES:
            break
    return rules


def read(root: Path) -> dict[str, Any] | None:
    """The CODEOWNERS file of a checked-out repository, as {"path", "rules"}, or None when there is none."""
    for rel in LOCATIONS:
        f = root / rel
        try:
            if f.is_file() and f.stat().st_size <= MAX_BYTES:
                return {"path": rel, "rules": parse(f.read_text(errors="ignore"))}
        except OSError:
            continue
    return None


@lru_cache(maxsize=2048)
def _regex(pattern: str) -> re.Pattern[str]:
    body = pattern.strip("/")
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    out, i = "", 0
    while i < len(body):
        if body.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif body.startswith("/**", i) and i + 3 == len(body):
            out, i = out + "/.*", i + 3
        elif body.startswith("**", i):
            out, i = out + ".*", i + 2
        elif body[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif body[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(body[i]), i + 1
    last = body.rsplit("/", 1)[-1]
    below = "" if re.search(r"[*?]", last) else "(?:/.*)?"  # a name is a directory or a file; docs/* is the files of docs only
    return re.compile(("^" if anchored else "^(?:.*/)?") + out + below + "$")


def owners_of(rules: list[list[Any]], path: str) -> tuple[list[str], str | None]:
    """The owners of a file and the rule that said so: the last rule that matches wins; none matching means nobody."""
    path = path.strip("/")
    found: tuple[list[str], str | None] = ([], None)
    for pattern, owners in rules:
        if _regex(pattern).match(path):
            found = (list(owners), pattern)
    return found


def display_name(owner: str, names: dict[str, str] | None = None) -> str:
    """"@org/sparks-team" is shown as "Sparks Team", unless the project has given the handle a name."""
    named = (names or {}).get(owner.lower())
    if named:
        return named
    last = owner.lstrip("@").split("/")[-1]
    if "@" in last:  # an e-mail address stays as written
        return last
    return " ".join(w.capitalize() for w in re.split(r"[-_.]+", last) if w) or owner


def assign_owners(db: Session, project_id: str) -> int:
    """Name the owner of every feature found in the code from the CODEOWNERS of the snapshots its evidence comes from.
    Returns how many requirements changed."""
    project = db.get(Project, project_id)
    names = {k.lower(): v for k, v in ((project.config or {}).get(OWNER_NAMES_KEY) or {}).items()} if project else {}
    rules_of: dict[str, list[list[Any]] | None] = {}

    def rules(snapshot_id: str | None) -> list[list[Any]] | None:
        if snapshot_id is None:
            return None
        if snapshot_id not in rules_of:
            snap = db.get(RepositorySnapshot, snapshot_id)
            found = (snap.stats or {}).get("codeowners") if snap else None
            rules_of[snapshot_id] = found["rules"] if found else None
        return rules_of[snapshot_id]

    candidates = [r for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project_id))
                  if r.owner_source in (None, OwnerSource.CODEOWNERS) and not r.source_feature.manual]
    # The evidence is read from the database, not through `feature.evidence`: an analysis replaces it in the same session, and
    # that collection would still hold what was there before.
    evidence: dict[str, list[Evidence]] = {}
    for e in db.scalars(select(Evidence).where(Evidence.feature_id.in_([r.source_feature_id for r in candidates]))):
        evidence.setdefault(e.feature_id, []).append(e)

    changed = 0
    for req in candidates:  # a person who said who owns it (by hand, or in a table) is not overruled by the file
        counts: Counter[str] = Counter()
        patterns: set[str] = set()
        for e in evidence.get(req.source_feature_id, []):
            rs = rules(e.snapshot_id)
            if not rs:
                continue
            owners, pattern = owners_of(rs, e.path)
            counts.update(owners)
            if owners and pattern:
                patterns.add(pattern)
        if not counts:
            if req.owner_source == OwnerSource.CODEOWNERS:  # the file no longer names anybody
                req.owner_team, req.owner_source, req.owner_certainty = None, None, OwnerCertainty.UNKNOWN
                _log(db, req, "Owner removed: CODEOWNERS no longer names an owner for its files")
                changed += 1
            continue
        top = max(counts.values())
        team = " / ".join(display_name(o, names) for o in sorted(o for o, c in counts.items() if c == top))
        certainty = OwnerCertainty.CONFIRMED if len(counts) == 1 else OwnerCertainty.PROBABLE
        if (req.owner_team, req.owner_source, req.owner_certainty) != (team, OwnerSource.CODEOWNERS, certainty):
            req.owner_team, req.owner_source, req.owner_certainty = team, OwnerSource.CODEOWNERS, certainty
            _log(db, req, f"Owner: {team}. From CODEOWNERS ({', '.join(sorted(patterns))})", certainty)
            changed += 1
    db.flush()
    return changed


def _log(db: Session, req: MigrationRequirement, text: str, value: str | None = None) -> None:
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision="SET_OWNER",
                    comment=text, reviewer="CODEOWNERS", reviewer_role=None, value=value, created_by="CODEOWNERS"))
