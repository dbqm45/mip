"""Import of an inventory table (docs/plan.md, section 8): the list of views and processes a team keeps in a table.

A table is pasted or uploaded as text (tabs, semicolons or commas; a header row). Each row becomes a source feature with
a requirement, so that the exit plan can say what can move and who owns it, with no code analysed at all.

What the table says is not what is decided:
  * the owner comes with a certainty ("Sparks?" is PROBABLE) and a source (IMPORT); a person's own entry beats it later;
  * a sunset blocker answer is taken only where nobody has answered yet, and is recorded as a decision with its origin;
  * notes, priority and dependencies are kept as written, marked UNVERIFIED, and decide nothing.
A table can be imported again: rows are found by their key, and what a person decided in the meantime is left alone.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import (AssessmentOutcome, Certainty, FeatureKind, MigrationStatus, OwnerCertainty, OwnerSource, PrerequisiteKind,
                     RequirementDecision, Scope, SunsetBlocker, TransformationType)
from ..enums import RequirementState as State
from ..models import Application, BusinessCapability, Feature, MigrationRequirement, utcnow
from . import capabilities
from . import prerequisites as prereq_svc
from . import requirements as req_svc

FIELDS = ("name", "group", "owner", "priority", "dependencies", "sunset_blocker", "notes", "kind")

# What a column may be called. Exact names first; then a header that contains one of the words.
SYNONYMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "name": (("name", "feature", "functionality", "ebo functionality", "view", "process", "view or process", "item"),
             ("functionality", "feature", "name")),
    "group": (("group", "domain", "area", "view group", "section", "category"), ("domain", "group", "area")),
    "owner": (("owner", "owning team", "owning backend team", "team", "owned by"), ("owner", "owning", "team")),
    "priority": (("priority",), ("priority",)),
    "dependencies": (("dependencies", "dependency", "depends on"), ("dependenc", "depends")),
    "sunset_blocker": (("sunset blocker", "sunset", "blocker"), ("sunset", "blocker")),
    "notes": (("notes", "note", "comment", "comments", "remarks"), ("note", "comment", "remark")),
    "kind": (("kind", "type"), ("kind", "type")),
}
YES, NO = {"yes", "y", "true", "1"}, {"no", "n", "false", "0"}
MAX_ROWS = 2000


class InventoryError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


@dataclass
class Row:
    number: int  # the line of the table, counting the header as 1
    name: str
    group: str | None
    key: str
    owner_team: str | None = None
    owner_certainty: str = OwnerCertainty.UNKNOWN
    sunset: str | None = None  # YES or NO when the table says so
    sunset_raw: str | None = None
    kind: str = FeatureKind.OTHER
    extra: dict[str, Any] = field(default_factory=dict)  # priority, dependencies, notes and every column not mapped
    carried_group: bool = False


@dataclass
class Table:
    delimiter: str
    headers: list[str]
    mapping: dict[str, str | None]
    rows: list[Row]
    problems: list[dict[str, Any]]


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", header.lower()).strip()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"


def _delimiter(text: str) -> str:
    head = text.strip().splitlines()[0] if text.strip() else ""
    counts = {d: head.count(d) for d in ("\t", ";", ",")}
    return "\t" if counts["\t"] else max(counts, key=counts.get) if any(counts.values()) else ","


def detect_mapping(headers: list[str], given: dict[str, str] | None = None) -> dict[str, str | None]:
    """Which column is which. A mapping given by a person wins; the rest is read from the headers, each column used once."""
    norm = [_norm(h) for h in headers]
    taken: set[int] = set()
    out: dict[str, str | None] = {f: None for f in FIELDS}
    for fld, header in (given or {}).items():
        if fld not in FIELDS:
            raise InventoryError(422, "unknown_field", f"{fld} is not a field of the table; use one of {', '.join(FIELDS)}")
        if header:
            if header not in headers:
                raise InventoryError(422, "unknown_column", f"The table has no column called {header!r}")
            out[fld] = header
            taken.add(headers.index(header))
    for exact_pass in (True, False):
        for fld in FIELDS:
            if out[fld] is not None:
                continue
            exact, words = SYNONYMS[fld]
            for i, h in enumerate(norm):
                if i in taken or not h:
                    continue
                if (h in exact) if exact_pass else any(w in h for w in words):
                    out[fld] = headers[i]
                    taken.add(i)
                    break
    return out


def parse_owner(raw: str | None) -> tuple[str | None, str]:
    """"Sparks?" is a guess; "Sparks" is what the table says; a lone "?" or nothing names nobody."""
    text = (raw or "").strip()
    guess = "?" in text
    team = re.sub(r"\s*\?+\s*", " ", text).strip(" /,;")
    team = re.sub(r"\s+/\s+", " / ", re.sub(r"\s{2,}", " ", team))
    if not team:
        return None, OwnerCertainty.UNKNOWN
    return team, OwnerCertainty.PROBABLE if guess else OwnerCertainty.CONFIRMED


def parse(text: str, mapping: dict[str, str] | None = None, *, carry_group: bool = True,
          default_kind: str = FeatureKind.OTHER) -> Table:
    if not text.strip():
        raise InventoryError(422, "empty_table", "Paste the table, with its header row")
    delimiter = _delimiter(text)
    lines = list(csv.reader(io.StringIO(text.strip("\r\n")), delimiter=delimiter))
    headers = [h.strip() for h in lines[0]]
    cols = detect_mapping(headers, mapping)
    if cols["name"] is None:
        raise InventoryError(422, "no_name_column", "No column holds the names. Say which one it is (mapping: name) "
                             f"or give it a header like 'name' or 'functionality'. The headers are: {', '.join(headers)}")
    at = {f: headers.index(h) for f, h in cols.items() if h is not None}
    mapped = set(at.values())

    def cell(r: list[str], fld: str) -> str:
        i = at.get(fld)
        return r[i].strip() if i is not None and i < len(r) else ""

    rows: list[Row] = []
    problems: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    last_group: str | None = None
    for n, r in enumerate(lines[1:], start=2):
        if not any(c.strip() for c in r):
            continue
        if len(rows) >= MAX_ROWS:
            problems.append({"row": n, "message": f"Only the first {MAX_ROWS} rows are read"})
            break
        name = cell(r, "name")
        if not name:
            problems.append({"row": n, "message": "No name: the row is skipped"})
            continue
        group, carried = cell(r, "group") or None, False
        if group is None and carry_group and last_group and "group" in at:
            group, carried = last_group, True  # a merged cell in the source of the table
        last_group = group or last_group
        base = f"inventory.{_slug(group or 'none')}.{_slug(name)}"
        seen[base] = seen.get(base, 0) + 1
        key = base if seen[base] == 1 else f"{base}-{seen[base]}"
        if seen[base] > 1:
            problems.append({"row": n, "message": f"{name!r} appears again in the same group: kept as a second row"})

        team, certainty = parse_owner(cell(r, "owner"))
        raw_sunset = cell(r, "sunset_blocker")
        sunset: str | None = None
        if raw_sunset:
            low = raw_sunset.lower()
            sunset = SunsetBlocker.YES if low in YES else SunsetBlocker.NO if low in NO else None
            if sunset is None:
                problems.append({"row": n, "message": f"Sunset blocker {raw_sunset!r} is not yes or no: left unanswered"})
        raw_kind = cell(r, "kind").lower()
        kind = {"view": FeatureKind.VIEW, "process": FeatureKind.PROCESS}.get(raw_kind, default_kind)
        extra: dict[str, Any] = {k: cell(r, k) for k in ("priority", "dependencies", "notes") if cell(r, k)}
        other = {headers[i]: r[i].strip() for i in range(min(len(headers), len(r))) if i not in mapped and headers[i] and r[i].strip()}
        if other:
            extra["other"] = other
        rows.append(Row(n, name, group, key, team, certainty, sunset, raw_sunset or None, kind, extra, carried))
    if not rows:
        raise InventoryError(422, "no_rows", "The table has a header but no rows with a name")
    return Table(delimiter, headers, cols, rows, problems)


def _source_application(db: Session, project_id: str) -> Application:
    app = db.scalars(select(Application).where(Application.project_id == project_id, Application.role == "SOURCE")).first()
    if app is None:
        raise InventoryError(409, "no_source_application", "Add the source application first (Applications & repositories): "
                             "the rows of the table become its features")
    return app


def _dependencies(row: Row) -> list[str]:
    """What the table says a row depends on ("SIM, JDE"): one name each, as written."""
    seen: dict[str, str] = {}
    for part in re.split(r"[,;]", row.extra.get("dependencies", "")):
        name = " ".join(part.split())
        if name:
            seen.setdefault(name.lower(), name)
    return list(seen.values())


def summarize(table: Table, existing: set[str], leave_out: set[str]) -> dict[str, Any]:
    groups: dict[str | None, int] = {}
    for r in table.rows:
        groups[r.group] = groups.get(r.group, 0) + 1
    return {
        "delimiter": {"\t": "tab", ";": "semicolon", ",": "comma"}[table.delimiter], "headers": table.headers, "mapping": table.mapping,
        "rows": len(table.rows), "problems": table.problems,
        "groups": [{"name": g, "rows": n} for g, n in groups.items()],
        "new": sum(1 for r in table.rows if r.key not in existing), "known": sum(1 for r in table.rows if r.key in existing),
        "owners": {"confirmed": sum(r.owner_certainty == OwnerCertainty.CONFIRMED for r in table.rows),
                   "probable": sum(r.owner_certainty == OwnerCertainty.PROBABLE for r in table.rows),
                   "none": sum(r.owner_team is None for r in table.rows)},
        "sunset_blocker": {"YES": sum(r.sunset == SunsetBlocker.YES for r in table.rows),
                           "NO": sum(r.sunset == SunsetBlocker.NO for r in table.rows),
                           "unanswered": sum(r.sunset is None for r in table.rows)},
        "carried_group": sum(r.carried_group for r in table.rows),
        "dependencies": sum(len(_dependencies(r)) for r in table.rows),
        "left_out": sum(1 for r in table.rows if (r.group or "").lower() in leave_out),
        "preview": [{"row": r.number, "group": r.group, "name": r.name, "owner": r.owner_team, "certainty": r.owner_certainty,
                     "sunset_blocker": r.sunset, "known": r.key in existing} for r in table.rows[:200]],
    }


def run(db: Session, project_id: str, text: str, *, by: str, mapping: dict[str, str] | None = None, carry_group: bool = True,
        default_kind: str = FeatureKind.OTHER, leave_out_groups: list[str] | None = None, leave_out_reason: str | None = None,
        dry_run: bool = False) -> dict[str, Any]:
    """Read the table and, unless `dry_run`, make its rows features and requirements. Returns what it read (and did)."""
    leave_out = {g.strip().lower() for g in (leave_out_groups or []) if g.strip()}
    if leave_out and not (leave_out_reason or "").strip():
        raise InventoryError(422, "reason_required", "Leaving rows out of scope needs the reason, written once for them all")
    table = parse(text, mapping, carry_group=carry_group, default_kind=default_kind)
    app = _source_application(db, project_id)
    existing = {f.key for f in db.scalars(select(Feature).where(Feature.application_id == app.id, Feature.key.like("inventory.%")))}
    result = summarize(table, existing, leave_out)
    result["dry_run"] = dry_run
    if dry_run:
        return result

    caps = {c.name: c for c in db.scalars(select(BusinessCapability).where(BusinessCapability.project_id == project_id))}
    feats = {f.key: f for f in db.scalars(select(Feature).where(Feature.application_id == app.id, Feature.key.like("inventory.%")))}
    reqs = {r.source_feature_id: r for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project_id))}
    now = utcnow().isoformat()
    done = {"created": 0, "updated": 0, "owners_set": 0, "owners_kept": 0, "sunset_set": 0, "sunset_kept": 0, "left_out_now": 0,
            "prerequisites_added": 0}
    known_prerequisites = prereq_svc.by_requirement(db, project_id)
    origin = "Imported from the inventory table"

    for r in table.rows:
        f = feats.get(r.key)
        new = f is None
        if new:
            f = Feature(application_id=app.id, key=r.key, name=r.name, manual=True, confidence=1.0, active=True,
                        status=MigrationStatus.IDENTIFIED, components={}, created_by=by)
            db.add(f)
            feats[r.key] = f
        # What a person corrected on the feature (its name, group or kind) stays corrected: the table does not overrule it.
        edited = set((f.components or {}).get("edited", []))
        if "name" not in edited:
            f.name = r.name
        if "group" not in edited:
            f.business_capability = r.group
        if "kind" not in edited:
            f.kind = r.kind
        f.active = True
        cap = req_svc._capability(db, project_id, f.business_capability, caps)
        if cap:
            capabilities.place(f, cap, capabilities.TABLE)
        else:
            f.capability_id, f.capability_source = None, None
        f.components = {**(f.components or {}), "inventory": {"row": r.number, "imported_by": by, "imported_at": now,
                                                              "certainty": "UNVERIFIED", **r.extra}}
        db.flush()
        req = reqs.get(f.id)
        if req is None:
            req = MigrationRequirement(project_id=project_id, source_feature_id=f.id, capability_id=cap.id if cap else None,
                                       transformation_type=TransformationType.REIMPLEMENTATION, lifecycle_state=State.DRAFT,
                                       created_by=by)
            db.add(req)
            db.flush()
            reqs[f.id] = req
            req_svc._refresh(req, AssessmentOutcome.UNDETERMINED, f.status)
        req.capability_id = cap.id if cap else None
        done["created" if new else "updated"] += 1

        D = RequirementDecision
        if r.owner_team and req.owner_source != OwnerSource.MANUAL:
            if (req.owner_team, req.owner_certainty) != (r.owner_team, r.owner_certainty):
                req_svc.apply_decision(db, req, D.SET_OWNER, reviewer=by, comment=origin, owner_team=r.owner_team,
                                       owner_certainty=OwnerCertainty(r.owner_certainty), owner_source=OwnerSource.IMPORT)
                done["owners_set"] += 1
        elif r.owner_team:
            done["owners_kept"] += 1  # a person named the owner: the table does not overrule it
        if r.sunset:
            if req.sunset_blocker == SunsetBlocker.UNKNOWN:
                req_svc.apply_decision(db, req, D.SET_SUNSET_BLOCKER, reviewer=by, comment=f"{origin}: {r.sunset_raw}",
                                       sunset_blocker=SunsetBlocker(r.sunset))
                done["sunset_set"] += 1
            else:
                done["sunset_kept"] += 1
        if (r.group or "").lower() in leave_out and req.scope == Scope.IN_SCOPE:
            req_svc.apply_decision(db, req, D.MARK_OUT_OF_SCOPE, reviewer=by, comment=leave_out_reason.strip())
            done["left_out_now"] += 1
        # What the table says a row depends on is a lead, not a fact: an unverified prerequisite, shown and holding nothing.
        # One a person has already dealt with (kept, or dropped) is not put back.
        have = {(p.team or "").lower() for p in known_prerequisites.get(req.id, []) if p.kind == PrerequisiteKind.EXTERNAL}
        for dep in _dependencies(r):
            if dep.lower() not in have:
                prereq_svc.add(db, req, title=f"Depends on {dep}", kind=PrerequisiteKind.EXTERNAL, team=dep,
                               certainty=Certainty.UNVERIFIED, source_note=f"{origin}, row {r.number}", by=by)
                have.add(dep.lower())
                done["prerequisites_added"] += 1
    db.flush()
    return {**result, **done}
