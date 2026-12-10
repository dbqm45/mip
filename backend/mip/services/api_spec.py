"""The API contract of a repository against its code (todo #20).

A repository can carry an OpenAPI (Swagger) file. What it declares and what the code serves can differ: an operation in the spec that
no code serves ("unimplemented"), or an endpoint in the code that the spec does not know ("undocumented"). Either way the contract
can not be trusted when the feature moves: the new application would be built from a description that is not the behaviour.

Only the operations are compared (method and path, parameters ignored); nothing about the shape of requests or responses.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

SPEC_NAME = re.compile(r"^(openapi|swagger)([-_.].*)?\.(json|ya?ml)$", re.IGNORECASE)
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")
PARAM = re.compile(r"\{[^}]*\}|<[^>]*>|:\w+")


def is_spec_file(rel: str) -> bool:
    return bool(SPEC_NAME.match(Path(rel).name))


def normalize(path: str) -> str:
    """`/customers/{id}/`, `/customers/:id` and `/Customers/<int:id>` are one path."""
    p = PARAM.sub("{}", path.strip()).split("?")[0]
    return "/" + p.strip("/").lower() if p.strip("/") else "/"


def key(method: str, path: str) -> tuple[str, str]:
    return (method or "GET").upper(), normalize(path)


def operations(text: str) -> list[dict[str, Any]]:
    """The (method, path) operations a spec declares, with the server path prefix of Swagger 2 (`basePath`) applied.
    A file that is not a spec, or does not parse, declares none."""
    try:
        doc = json.loads(text) if text.lstrip().startswith("{") else yaml.safe_load(text)
    except (ValueError, yaml.YAMLError):
        return []
    if not isinstance(doc, dict) or not isinstance(doc.get("paths"), dict) or not (doc.get("openapi") or doc.get("swagger")):
        return []
    base = doc.get("basePath") or ""
    out = []
    for path, item in doc["paths"].items():
        if not isinstance(item, dict) or not isinstance(path, str):
            continue
        for method in METHODS:
            op = item.get(method)
            if isinstance(op, dict):
                out.append({"method": method.upper(), "path": f"{base.rstrip('/')}{path}", "operation_id": op.get("operationId")})
    return out


def compare(declared: list[tuple[str, str]], served: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(unimplemented, undocumented): in the spec only, and in the code only, as they are written there."""
    d, s = {key(*x): x for x in reversed(declared)}, {key(*x): x for x in reversed(served)}
    return sorted(d[k] for k in d.keys() - s.keys()), sorted(s[k] for k in s.keys() - d.keys())
