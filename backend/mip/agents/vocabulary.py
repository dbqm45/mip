"""Shared vocabulary helpers used by the heuristic agents: resource/operation parsing and synonyms."""

from __future__ import annotations

import re

IGNORED_SEGMENTS = {"api", "rest", "public", "internal", "external", "app", "web", "service", "services"}
VERSION_RE = re.compile(r"^v\d+(\.\d+)?$", re.IGNORECASE)

# Business-level synonym groups used by semantic mapping. A project can extend/override them
# in project.config["synonyms"].
DEFAULT_SYNONYMS: list[list[str]] = [
    ["customer", "client", "account", "profile", "party", "consumer"],
    ["user", "account", "identity", "member", "principal"],
    ["order", "purchase", "ordering", "basket"],
    ["notification", "communication", "message", "alert"],
    ["report", "reporting", "analytics", "statistic"],
    ["address", "location"],
    ["product", "item", "article", "catalog"],
    ["invoice", "bill", "billing"],
    ["payment", "transaction"],
]

OPERATION_SYNONYMS: list[list[str]] = [
    ["list", "search", "find", "browse"],
    ["details", "get", "view", "show"],
    ["update", "edit", "modify"],
    ["create", "add", "new", "register"],
    ["delete", "remove", "archive"],
    ["history", "audit", "changelog", "changes", "timeline"],
    ["export", "download"],
    ["import", "upload"],
]

OPERATION_LABELS = {
    "list": "lista",
    "details": "szczegóły",
    "create": "tworzenie",
    "update": "edycja",
    "delete": "usuwanie",
    "export": "eksport",
    "import": "import",
    "history": "historia zmian",
    "search": "wyszukiwanie",
    "cancel": "anulowanie",
    "generate": "generowanie",
    "addresses": "adresy",
}


def singular(word: str) -> str:
    w = word.lower()
    if len(w) <= 3:
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith(("sses", "xes", "ches", "shes")):
        return w[:-2]
    if w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def split_tokens(text: str) -> list[str]:
    """CustomerAddress / customer_address / customer-address -> ['customer', 'address']."""
    parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", text or "")
    return [singular(p) for p in parts if len(p) > 1]


def _is_param(seg: str) -> bool:
    return seg.startswith(("{", ":", "<", "$", "[")) or seg == "*"


def _literal_segments(path: str) -> list[str | None]:
    out: list[str | None] = []
    for seg in (path or "").split("?")[0].split("/"):
        if not seg:
            continue
        if _is_param(seg):
            out.append(None)
        elif seg.lower() in IGNORED_SEGMENTS or VERSION_RE.match(seg):
            continue
        else:
            out.append(seg.lower())
    return out


def parse_endpoint(method: str, path: str) -> tuple[str, str] | None:
    """Return (resource, operation) for an HTTP endpoint."""
    segs = _literal_segments(path)
    while segs and segs[0] is None:
        segs.pop(0)
    if not segs:
        return None
    resource = singular(re.sub(r"[^a-z0-9]+", "-", segs[0]).strip("-"))
    rest = segs[1:]
    method = (method or "GET").upper()
    literals = [s for s in rest if s]
    if not rest:
        op = {"GET": "list", "POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}.get(method, "list")
    elif not literals:
        op = {"GET": "details", "PUT": "update", "PATCH": "update", "DELETE": "delete", "POST": "create"}.get(method, "details")
    else:
        op = literals[-1]
    return resource, canonical_operation(op)


def parse_route(path: str) -> tuple[str, str] | None:
    """Return (resource, operation) for a frontend route."""
    segs = _literal_segments(path)
    if not segs or segs[0] is None:
        return None
    resource = singular(re.sub(r"[^a-z0-9]+", "-", segs[0]).strip("-"))
    rest = segs[1:]
    literals = [s for s in rest if s]
    if not rest:
        op = "list"
    elif not literals:
        op = "details"
    else:
        op = literals[-1]
        if op in {"new", "create", "add"}:
            op = "create"
        elif op in {"edit", "update"}:
            op = "update"
    return resource, canonical_operation(op)


def canonical_operation(op: str) -> str:
    op = op.lower()
    if op in {"edit", "modify"}:
        return "update"
    if op in {"new", "add"}:
        return "create"
    if op in {"remove"}:
        return "delete"
    return op


def humanize(resource: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"[-_]", resource) if w)


def feature_name(resource: str, op: str) -> str:
    return f"{humanize(resource)} — {OPERATION_LABELS.get(op, op.replace('-', ' '))}"


def capability_name(resource: str) -> str:
    return f"{humanize(resource)} Management"


class SynonymIndex:
    def __init__(self, groups: list[list[str]]):
        self._groups: dict[str, set[int]] = {}
        for gi, group in enumerate(groups):
            for w in group:
                self._groups.setdefault(singular(w), set()).add(gi)

    def similarity(self, a: str, b: str) -> float:
        a, b = singular(a), singular(b)
        if a == b:
            return 1.0
        if self._groups.get(a, set()) & self._groups.get(b, set()):
            return 0.8
        # compound names: customer-profile vs profile
        ta, tb = set(re.split(r"[-_]", a)), set(re.split(r"[-_]", b))
        if ta & tb:
            return 0.7
        return 0.0


_OP_INDEX = SynonymIndex(OPERATION_SYNONYMS)


def operation_similarity(a: str, b: str) -> float:
    s = _OP_INDEX.similarity(a, b)
    return 1.0 if s == 1.0 else (0.7 if s > 0 else 0.0)
