"""Business capabilities that follow the meaning, not the name (todo, Canonical Business Capability Model; docs/capability-model.md).

A scan names a capability after the resource of a feature, so `customer` in B and `party` in A become two. People know they are one.
Here a person puts two capabilities together (merge) or gives one a new name (rename), and the name that is left behind stays as an
alias, so that the next scan, an imported table or a correction that says "Party" still lands in the capability that was kept.
An accepted mapping does the same for the features it ties together: the features of A join the capability of the feature of B.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Application, BusinessCapability, CapabilityAlias, Feature, FeatureMapping, MigrationRequirement


class CapabilityError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def clean(name: str | None) -> str | None:
    return " ".join(str(name or "").split()) or None


def by_alias(db: Session, project_id: str, name: str) -> BusinessCapability | None:
    """The capability a name leads to through an alias."""
    return db.scalar(select(BusinessCapability).join(CapabilityAlias, CapabilityAlias.capability_id == BusinessCapability.id)
                     .where(CapabilityAlias.project_id == project_id, CapabilityAlias.name == name))


def canonical(db: Session, project_id: str, name: str | None) -> BusinessCapability | None:
    """The capability that has this name, or that it is an alias of. None when the project has none (nothing is created here)."""
    name = clean(name)
    if not name:
        return None
    return db.scalar(select(BusinessCapability).where(BusinessCapability.project_id == project_id, BusinessCapability.name == name)) \
        or by_alias(db, project_id, name)


def add_alias(db: Session, cap: BusinessCapability, name: str | None, by: str) -> None:
    """Make `name` lead to `cap`, unless it is the name of a capability already or leads somewhere (the first answer stands)."""
    name = clean(name)
    if not name or name == cap.name:
        return
    if db.scalar(select(BusinessCapability.id).where(BusinessCapability.project_id == cap.project_id, BusinessCapability.name == name)):
        return
    if by_alias(db, cap.project_id, name) is not None:
        return
    db.add(CapabilityAlias(project_id=cap.project_id, capability_id=cap.id, name=name, created_by=by))


NAME, TABLE, MAPPING, PERSON = "NAME", "TABLE", "MAPPING", "PERSON"


def place(f: Feature, cap: BusinessCapability, source: str) -> None:
    """Put a feature in a capability, and say why. A feature that is in it already keeps the reason it had: a scan that finds the
    feature by its name again does not turn "a person put it here" into "its name says so"."""
    moved = f.capability_id != cap.id
    f.capability_id, f.business_capability = cap.id, cap.name
    if moved or not f.capability_source:
        f.capability_source = source


def _features(db: Session, project_id: str, capability_id: str) -> list[Feature]:
    return list(db.scalars(select(Feature).join(Application, Application.id == Feature.application_id)
                           .where(Application.project_id == project_id, Feature.capability_id == capability_id)))


def merge(db: Session, cap: BusinessCapability, into: BusinessCapability, *, by: str) -> BusinessCapability:
    """Put `cap` into `into`: its features and requirements move, its name (and its aliases) become aliases of `into`."""
    if cap.id == into.id:
        raise CapabilityError(422, "same_capability", "Choose another capability to put this one into")
    if cap.project_id != into.project_id:
        raise CapabilityError(422, "other_project", "The two capabilities are not in the same project")
    moved = _features(db, cap.project_id, cap.id)
    for f in moved:
        place(f, into, PERSON)
        f.capability_source = PERSON  # put there by a person, whatever it was before
    for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.capability_id == cap.id)):
        r.capability_id = into.id
    for a in db.scalars(select(CapabilityAlias).where(CapabilityAlias.capability_id == cap.id)):
        a.capability_id = into.id
    old = cap.name
    db.flush()
    db.delete(cap)
    db.flush()
    add_alias(db, into, old, by)
    db.flush()
    return into


def rename(db: Session, cap: BusinessCapability, name: str, *, by: str) -> BusinessCapability:
    name = clean(name)
    if not name:
        raise CapabilityError(422, "name_required", "Give the capability a name")
    if name == cap.name:
        return cap
    other = db.scalar(select(BusinessCapability).where(BusinessCapability.project_id == cap.project_id, BusinessCapability.name == name))
    if other is not None:
        raise CapabilityError(409, "name_taken", f"There is already a capability called {name}: put this one into it instead")
    clash = by_alias(db, cap.project_id, name)
    if clash is not None and clash.id != cap.id:
        raise CapabilityError(409, "name_taken", f"{name} is another name of {clash.name}: put this one into it instead")
    old = cap.name
    for a in db.scalars(select(CapabilityAlias).where(CapabilityAlias.project_id == cap.project_id, CapabilityAlias.name == name)):
        db.delete(a)  # the alias becomes the name
    db.flush()
    cap.name = name
    for f in _features(db, cap.project_id, cap.id):
        f.business_capability = name
    db.flush()
    add_alias(db, cap, old, by)
    db.flush()
    return cap


def join_by_mapping(db: Session, m: FeatureMapping, *, by: str) -> int:
    """An accepted mapping says the features of A it points to do the same as the feature of B: they join its capability, and the
    name the scan gave them leads there from now on. How many features moved."""
    src = m.source_feature
    cap = db.get(BusinessCapability, src.capability_id) if src.capability_id else None
    if cap is None:
        return 0
    moved = 0
    for t in m.targets:
        f = t.target_feature
        if f is None or f.capability_id == cap.id:
            continue
        add_alias(db, cap, f.business_capability, by)  # the name the scan gave it, before it is replaced
        place(f, cap, MAPPING)
        f.capability_source = MAPPING
        moved += 1
    return moved


def listing(db: Session, project_id: str) -> list[dict]:
    """Each capability with its other names and how many features and requirements it holds, per side."""
    roles = {a.id: a.role for a in db.scalars(select(Application).where(Application.project_id == project_id))}
    out = []
    for cap in db.scalars(select(BusinessCapability).where(BusinessCapability.project_id == project_id).order_by(BusinessCapability.name)):
        feats = _features(db, project_id, cap.id)
        out.append({
            "id": cap.id, "name": cap.name, "description": cap.description,
            "aliases": sorted(a.name for a in db.scalars(select(CapabilityAlias).where(CapabilityAlias.capability_id == cap.id))),
            "features_source": sum(1 for f in feats if roles.get(f.application_id) == "SOURCE"),
            "features_target": sum(1 for f in feats if roles.get(f.application_id) == "TARGET"),
            # why the features are in it: by the name a scan gave them, an imported table, an accepted mapping, or a person
            "membership": {s: n for s in (NAME, TABLE, MAPPING, PERSON) if (n := sum(1 for f in feats if f.capability_source == s))},
            "requirements": len(list(db.scalars(select(MigrationRequirement.id).where(MigrationRequirement.capability_id == cap.id)))),
        })
    return out
