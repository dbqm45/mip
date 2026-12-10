"""Correcting a feature: its name, its group and its kind (view or process).

Only a feature a person added or imported can be renamed or moved to another group: one found in the code has its name and
area written by every analysis, so a correction would be undone at the next scan. Its kind may be set whatever it is. What a
person corrected is remembered (`components["edited"]`), so that importing the table again does not put it back. The key of
a feature never changes: it is how a table finds its rows again. Each correction is in the decision history.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import FeatureKind
from ..models import BusinessCapability, Decision, Feature, MigrationRequirement
from . import capabilities
from . import requirements as req_svc

FEATURE_EDITED = "FEATURE_EDITED"


class FeatureEditError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def edit(db: Session, f: Feature, *, fields: dict[str, Any], by: str) -> Feature:
    """Apply the corrections in `fields` (any of name, business_capability, kind; absent ones are left alone)."""
    changes: list[str] = []
    edited = set((f.components or {}).get("edited", []))
    if ("name" in fields or "business_capability" in fields) and not f.manual:
        raise FeatureEditError(409, "found_in_code", "This feature was found in the code, and every analysis writes its name and area again. "
                               "Leave it out of scope, or add the feature by hand, if it is wrong")
    if "name" in fields:
        name = " ".join(str(fields["name"] or "").split())
        if not name:
            raise FeatureEditError(422, "name_required", "A feature needs a name")
        if name != f.name:
            changes.append(f"name: {f.name} -> {name}")
            f.name = name
        edited.add("name")
    if "business_capability" in fields:
        group = " ".join(str(fields["business_capability"] or "").split()) or None
        if group != f.business_capability:
            changes.append(f"group: {f.business_capability or 'none'} -> {group or 'none'}")
            f.business_capability = group
            project_id = f.application.project_id
            caps = {c.name: c for c in db.scalars(select(BusinessCapability).where(BusinessCapability.project_id == project_id))}
            cap = req_svc._capability(db, project_id, group, caps)
            if cap:
                capabilities.place(f, cap, capabilities.PERSON)
                f.capability_source = capabilities.PERSON  # somebody said it, whatever it was before
            else:
                f.capability_id, f.capability_source = None, None
            for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.source_feature_id == f.id)):
                r.capability_id = f.capability_id
        edited.add("group")
    if "kind" in fields:
        kind = fields["kind"]
        if kind not in FeatureKind._value2member_map_:
            raise FeatureEditError(422, "kind_unknown", "The kind is view, process or other")
        if kind != f.kind:
            changes.append(f"kind: {f.kind.lower()} -> {str(kind).lower()}")
            f.kind = kind
        edited.add("kind")
    f.components = {**(f.components or {}), "edited": sorted(edited)}  # a new dict, so that the change is saved
    req = db.scalars(select(MigrationRequirement).where(MigrationRequirement.source_feature_id == f.id)).first()
    if req is not None and changes:
        db.add(Decision(project_id=req.project_id, source_feature_id=f.id, requirement_id=req.id, decision=FEATURE_EDITED,
                        comment="; ".join(changes), reviewer=by, reviewer_role="DOMAIN_EXPERT", created_by=by))
    db.flush()
    return f
