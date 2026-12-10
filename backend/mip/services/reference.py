"""Reference rows and the coverage report: how much of the human-made inventory the tool found (and what it found extra).

The report is a result, not a verdict: the difference between the list and the findings is shown, and neither side
is silently trusted. Matching is computed on demand from the current features; only a person's override is stored.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.vocabulary import DEFAULT_SYNONYMS, OPERATION_SYNONYMS, SynonymIndex, split_tokens
from ..enums import AppRole
from ..models import Application, Feature, ReferenceRow

TARGET_COVERAGE = 0.9   # the pilot's success criterion: at least 90% of the rows found
MATCH_THRESHOLD = 0.6
MAX_ROWS = 2000
STOP = {"of", "the", "to", "a", "an", "and", "or", "for", "in", "by", "with", "from", "on", "all", "per"}
_INDEX = SynonymIndex(DEFAULT_SYNONYMS + OPERATION_SYNONYMS)


class ReferenceError_(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def parse_csv(text: str) -> list[dict[str, str | None]]:
    rows = list(csv.reader(io.StringIO(text.strip()), delimiter=";" if text.count(";") > text.count(",") else ","))
    if not rows:
        return []
    header = [c.strip().lower() for c in rows[0]]
    has_header = "name" in header
    cols = {k: header.index(k) for k in ("name", "description", "area") if k in header} if has_header else {"name": 0, "description": 1, "area": 2}
    out = []
    for r in rows[1:] if has_header else rows:
        get = lambda k: (r[cols[k]].strip() if k in cols and cols[k] < len(r) else "") or None  # noqa: E731
        if get("name"):
            out.append({"name": get("name"), "description": get("description"), "area": get("area")})
    return out


def import_rows(db: Session, project_id: str, rows: list[dict[str, Any]], replace: bool, by: str) -> int:
    clean, seen = [], set()
    for r in rows:
        name = re.sub(r"\s+", " ", str(r.get("name") or "")).strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        clean.append({"name": name[:300], "description": (r.get("description") or None), "area": (r.get("area") or None)})
    if not clean:
        raise ReferenceError_(422, "no_rows", "No reference rows found: each row needs a name")
    if replace:
        for old in db.scalars(select(ReferenceRow).where(ReferenceRow.project_id == project_id)):
            db.delete(old)
        db.flush()
    existing = list(db.scalars(select(ReferenceRow).where(ReferenceRow.project_id == project_id)))
    known = {r.name.lower() for r in existing}
    clean = [r for r in clean if r["name"].lower() not in known]
    if len(existing) + len(clean) > MAX_ROWS:
        raise ReferenceError_(422, "too_many_rows", f"At most {MAX_ROWS} reference rows are supported")
    start = max((r.position for r in existing), default=-1) + 1
    for i, r in enumerate(clean):
        db.add(ReferenceRow(project_id=project_id, position=start + i, created_by=by, **r))
    db.flush()
    return len(clean)


def _tokens(text: str) -> list[str]:
    return [t for t in split_tokens(text) if t not in STOP]


def score(row: ReferenceRow, feature: Feature) -> float:
    """How well a feature fits a reference row: words of the row found in the feature (and the other way round), synonyms counted."""
    want = _tokens(row.name) or _tokens(row.description or "")
    have = set(_tokens(f"{feature.name} {feature.key}")) | set(_tokens(feature.business_capability or ""))
    core = set(_tokens(f"{feature.name} {feature.key}"))
    if not want or not have:
        return 0.0
    cover = sum(max((_INDEX.similarity(w, h) for h in have), default=0.0) for w in want) / len(want)
    back = sum(max((_INDEX.similarity(h, w) for w in want), default=0.0) for h in core) / len(core) if core else 0.0
    return round(0.7 * cover + 0.3 * back, 2)


def report(db: Session, project_id: str) -> dict[str, Any]:
    rows = list(db.scalars(select(ReferenceRow).where(ReferenceRow.project_id == project_id).order_by(ReferenceRow.position)))
    src = db.scalars(select(Application).where(Application.project_id == project_id, Application.role == AppRole.SOURCE)).first()
    features = list(db.scalars(select(Feature).where(Feature.application_id == src.id, Feature.active.is_(True)).order_by(Feature.key))) if src else []
    by_id = {f.id: f for f in features}

    out_rows: list[dict[str, Any]] = []
    matched_ids: set[str] = set()
    for r in rows:
        ranked = sorted(((score(r, f), f) for f in features), key=lambda x: (-x[0], x[1].key))
        top = [{"feature_id": f.id, "name": f.name, "key": f.key, "score": s} for s, f in ranked[:3] if s > 0]
        if r.override == "none":
            status, feature, how, sc = "MISSING", None, "manual", 0.0
        elif r.override == "feature" and r.override_feature_id in by_id:
            status, feature, how, sc = "FOUND", by_id[r.override_feature_id], "manual", 1.0
        elif ranked and ranked[0][0] >= MATCH_THRESHOLD:
            status, feature, how, sc = "FOUND", ranked[0][1], "auto", ranked[0][0]
        else:
            status, feature, how, sc = "MISSING", None, "auto", ranked[0][0] if ranked else 0.0
        if feature:
            matched_ids.add(feature.id)
        out_rows.append({"id": r.id, "name": r.name, "description": r.description, "area": r.area, "status": status, "how": how,
                         "score": sc, "feature": {"id": feature.id, "name": feature.name, "key": feature.key} if feature else None,
                         "candidates": top, "override_by": r.override_by})

    found = sum(1 for r in out_rows if r["status"] == "FOUND")
    extra = [{"id": f.id, "name": f.name, "key": f.key, "capability": f.business_capability} for f in features if f.id not in matched_ids]
    coverage = round(found / len(rows), 3) if rows else None
    return {"rows": len(rows), "found": found, "missing": len(rows) - found, "extra": len(extra), "coverage": coverage,
            "target": TARGET_COVERAGE, "meets_target": None if coverage is None else coverage >= TARGET_COVERAGE,
            "items": out_rows, "extras": extra}


def set_override(db: Session, row: ReferenceRow, feature_id: str | None, none: bool, clear: bool, by: str) -> None:
    if clear:
        row.override, row.override_feature_id, row.override_by = None, None, None
    elif none:
        row.override, row.override_feature_id, row.override_by = "none", None, by
    elif feature_id:
        f = db.get(Feature, feature_id)
        if f is None:
            raise ReferenceError_(404, "not_found", f"Feature {feature_id} not found")
        row.override, row.override_feature_id, row.override_by = "feature", f.id, by
    else:
        raise ReferenceError_(422, "nothing_to_do", "Give a feature_id, none=true or clear=true")
    db.flush()
