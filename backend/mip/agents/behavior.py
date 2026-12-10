"""Behavioral Analysis Agent: compares what a feature accepts, as far as the code shows it.

Deterministic and deliberately modest. From the signature of each endpoint it reads the query parameters and whether
a request body is taken. Source and target are compared by the normalised parameter names, never by the names of
endpoints or classes. A difference is a *candidate*: a person decides whether it matters. It does not read business
rules, validation or error behaviour.
"""

from __future__ import annotations

import re
from typing import Any

from ..models import FeatureMapping
from .base import AgentContext

ORIGIN = "behavior"
SCALAR = {"int", "str", "bool", "float", "date", "datetime", "uuid", "decimal"}
IGNORED_ARGS = {"self", "cls", "request", "response", "db", "session", "background_tasks"}

RE_JAVA_PARAM = re.compile(r"@RequestParam(?:\([^)]*\))?\s+(?:final\s+)?[\w<>\[\], ?.]+?\s+(\w+)\s*[,)]")
RE_PY_DEF = re.compile(r"def\s+\w+\s*\((.*?)\)\s*(?:->[^:]+)?:", re.DOTALL)
RE_JS_QUERY = re.compile(r"req\.query\.(\w+)")
RE_JS_QUERY_DESTRUCT = re.compile(r"\{([^{}]*)\}\s*=\s*req\.query")


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _split_args(text: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in text:
        depth += ch in "([{"
        depth -= ch in ")]}"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return [p for p in parts + [cur] if p.strip()]


def _python(snippet: str, path: str) -> tuple[set[str], bool]:
    m = RE_PY_DEF.search(snippet)
    if not m:
        return set(), False
    in_path = set(re.findall(r"\{(\w+)", path or ""))
    query: set[str] = set()
    body = False
    for arg in _split_args(m.group(1)):
        name_part, _, rest = arg.partition(":")
        name = name_part.split("=")[0].strip().lstrip("*")
        if not name or name in IGNORED_ARGS or name in in_path or "Depends(" in arg:
            continue
        ann = rest.split("=")[0].strip().lower() if ":" in arg else ""
        ann = re.sub(r"optional\[(.*)\]", r"\1", ann).replace("| none", "").replace("none |", "").strip()
        if not ann or ann in SCALAR:
            query.add(_norm(name))
        else:
            body = True  # dict, a model class or a list is read from the body
    return query, body


def profile(components: dict[str, Any]) -> dict[str, Any]:
    """What the endpoints of one feature accept: query parameters with where they are, a body with where, endpoint count."""
    query: dict[str, tuple[str, int]] = {}
    body: tuple[str, int] | None = None
    endpoints = components.get("api_endpoints") or []
    for e in endpoints:
        snippet = e.get("snippet") or ""
        file = e.get("file") or ""
        where = (file, e.get("line") or 0)
        if file.endswith((".java", ".kt")):
            names = {_norm(n) for n in RE_JAVA_PARAM.findall(snippet)}
            takes_body = "@RequestBody" in snippet
        elif file.endswith(".py"):
            names, takes_body = _python(snippet, e.get("path") or "")
        else:
            names = {_norm(n) for n in RE_JS_QUERY.findall(snippet)}
            for group in RE_JS_QUERY_DESTRUCT.findall(snippet):
                names |= {_norm(p.split(":")[0]) for p in group.split(",") if p.strip()}
            takes_body = "req.body" in snippet
        for n in names:
            query.setdefault(n, where)
        if takes_body and body is None and (e.get("method") or "").upper() in {"POST", "PUT", "PATCH"}:
            body = where
    return {"query": query, "body": body, "endpoints": len(endpoints)}


def _finding(description: str, s_file: str, s_line: int, t_file: str | None, t_line: int | None) -> dict[str, Any]:
    return {"dimension": "API", "severity": "MEDIUM", "intentional_difference_suspected": False, "origin": ORIGIN,
            "description": description, "source_path": s_file, "source_line": s_line, "target_path": t_file, "target_line": t_line}


def analyze(ctx: AgentContext, mappings: list[FeatureMapping]) -> int:
    """Add a finding to a mapping for every input of the source that the target does not take. Returns their number."""
    checked = found = 0
    for m in mappings:
        if m.relation_type == "NO_EQUIVALENT" or m.method == "llm":
            continue  # a mapping the model judged from the code already carries its own differences
        targets = list({t.target_feature.id: t.target_feature for t in m.targets if t.target_feature is not None}.values())
        src = profile(m.source_feature.components or {})
        tgt_query: dict[str, tuple[str, int]] = {}
        tgt_body: tuple[str, int] | None = None
        tgt_endpoints = 0
        first_endpoint: dict[str, Any] = {}
        for tf in targets:
            p = profile(tf.components or {})
            tgt_query.update(p["query"])
            tgt_body = tgt_body or p["body"]
            tgt_endpoints += p["endpoints"]
            first_endpoint = first_endpoint or next(iter((tf.components or {}).get("api_endpoints") or []), {})
        if not src["endpoints"] or not tgt_endpoints:
            continue  # nothing on one side to compare with: coverage already reports the missing endpoints
        checked += 1
        t_file, t_line = first_endpoint.get("file"), first_endpoint.get("line")
        new = [_finding(f"B accepts the input '{name}'; no endpoint in A takes it, so filtering or input behaviour differs.",
                        s_file, s_line, t_file, t_line)
               for name, (s_file, s_line) in sorted(src["query"].items()) if name not in tgt_query]
        if src["body"] and not tgt_body:
            new.append(_finding("B takes a request body for this feature; no write endpoint in A does.",
                                src["body"][0], src["body"][1], t_file, t_line))
        kept = [f for f in (m.findings or []) if f.get("origin") != ORIGIN]  # a rerun replaces the earlier behavioural findings
        m.findings = kept + new
        found += len(new)
    ctx.db.flush()
    ctx.run.output_summary = {"mappings_compared": checked, "differences": found}
    return found
