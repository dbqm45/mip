"""What a screen of an Angular application is made of, for the UI journey (docs/ui-journey.md).

An Angular application keeps its pieces apart: the routes in routing modules (nested with `children`, or loaded lazily from another
module), the template of a screen in an `.html` file beside its class, and the calls to the API in services that the class takes in
its constructor (or `inject()`s). A journey follows the chain: route, component, template and service. This module reads each of
those; `ui_journey` puts them together.

The forms read depend on the version in package.json (`frontend_stack.Rules`).
"""

from __future__ import annotations

import posixpath
import re
from typing import TYPE_CHECKING, Any

from .frontend_stack import Rules, resolve

if TYPE_CHECKING:
    from .scanner import Artifact

RE_ROUTES_ARRAY = re.compile(r"(?:\b(?:Routes|Route\[\]|RouteObject\[\])\s*=\s*|\bforRoot\(\s*|\bforChild\(\s*|\bprovideRouter\(\s*)\[")
RE_KEY = re.compile(r"\s*([A-Za-z_$][\w$]*|['\"][^'\"]+['\"])\s*:\s*")
RE_IMPORT = re.compile(r"import\(\s*['\"`]([^'\"`]+)['\"`]\s*\)")
RE_THEN_MEMBER = re.compile(r"\.then\(\s*\(?\s*\w+\s*\)?\s*=>\s*\w+\.(\w+)")
RE_LAZY_STRING = re.compile(r"^\s*['\"`]([^'\"`#]+)#\w+['\"`]\s*$")
RE_TEMPLATE_URL = re.compile(r"templateUrl\s*:\s*['\"`]([^'\"`]+)['\"`]")
RE_DECORATOR = re.compile(r"@(Component|Injectable|NgModule|Directive|Pipe)\s*\(")
RE_CTOR_PROP = re.compile(r"\b(?:private|public|protected)\s+(?:readonly\s+)?(\w+)\s*:\s*([A-Z]\w*)")
RE_INJECT_FN = re.compile(r"\b(\w+)\s*(?::\s*[\w<>]+\s*)?=\s*inject\(\s*([A-Z]\w*)\s*\)")
RE_THIS_CALL = re.compile(r"\bthis\.(\w+)\.(\w+)\s*\(")
RE_MEMBER_DEF = re.compile(r"^\s*(?:(?:public|private|protected|static|async|override)\s+)*([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\([^)]*\)\s*(?::\s*[^{=;]+?)?\s*\{")
NOT_MEMBERS = {"if", "for", "while", "switch", "catch", "function", "return", "constructor", "else", "do", "try", "with"}
RE_ROUTER_LINK = re.compile(r"\[?routerLink\]?\s*=\s*\"([^\"]*)\"|\[?routerLink\]?\s*=\s*'([^']*)'")
RE_HREF = re.compile(r"\bhref\s*=\s*[\"'](/[^\"']*)[\"']")
RE_NAVIGATE_ARRAY = re.compile(r"\bnavigate\s*\(\s*\[([^\]]*)\]")
RE_INTERPOLATION = re.compile(r"\{\{[^}]*\}\}")


# ---------------------------------------------------------------------------------------------- reading a bit of source

def _skip_string(text: str, i: int) -> int:
    """text[i] opens a string; the index after it closes."""
    q = text[i]
    j = i + 1
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == q:
            return j + 1
        j += 1
    return len(text)


def _skip_comment(text: str, i: int) -> int | None:
    if text.startswith("//", i):
        j = text.find("\n", i)
        return len(text) if j < 0 else j
    if text.startswith("/*", i):
        j = text.find("*/", i + 2)
        return len(text) if j < 0 else j + 2
    return None


def _matching(text: str, i: int) -> int:
    """text[i] opens a bracket; the index of the one that closes it (strings and comments skipped)."""
    pairs = {"{": "}", "[": "]", "(": ")"}
    stack = [pairs[text[i]]]
    j = i + 1
    while j < len(text) and stack:
        c = text[j]
        if c in "'\"`":
            j = _skip_string(text, j)
            continue
        if c == "/" and (skip := _skip_comment(text, j)) is not None:
            j = skip
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif c == stack[-1]:
            stack.pop()
        j += 1
    return j - 1


def _line_of(text: str, i: int) -> int:
    return text.count("\n", 0, i) + 1


def _split_top(text: str) -> list[str]:
    """The pieces of `a, b(c, d), 'e'` at the top level."""
    out, depth, start, j = [], 0, 0, 0
    while j < len(text):
        c = text[j]
        if c in "'\"`":
            j = _skip_string(text, j)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            out.append(text[start:j])
            start = j + 1
        j += 1
    out.append(text[start:])
    return [p.strip() for p in out if p.strip()]


# ---------------------------------------------------------------------------------------------- routes

def _object_props(text: str, start: int) -> tuple[int, dict[str, Any]]:
    """The object that opens at text[start]: its end, and the keys the router cares about."""
    end = _matching(text, start)
    props: dict[str, Any] = {"line": _line_of(text, start)}
    for piece in _split_top(text[start + 1:end]):
        m = RE_KEY.match(piece)
        if not m:
            continue
        key, value = m.group(1).strip("'\""), piece[m.end():].strip()
        if key == "path":
            lit = re.match(r"['\"`]([^'\"`]*)['\"`]", value)
            props["path"] = lit.group(1) if lit else None
        elif key == "component":
            props["component"] = value.split(",")[0].strip() or None
        elif key in ("loadChildren", "loadComponent"):
            props[key] = value
        elif key == "children" and value.startswith("["):
            props["children"] = text.find(piece, start) + m.end()  # the "[" that opens the array
    return end, props


def _routes_in(text: str, array_open: int, prefix: str, rel: str, rules: Rules, service: str | None, out: list["Artifact"]) -> None:
    from .scanner import Artifact

    end = _matching(text, array_open)
    j = array_open + 1
    while j < end:
        if text[j] == "{":
            obj_end, p = _object_props(text, j)
            path = p.get("path")
            relative = (path or "").strip("/")
            full = "/" + "/".join(x for x in (prefix.strip("/"), relative) if x)
            lazy_value = p.get("loadChildren")
            lazy = None
            if lazy_value:
                if rules.lazy_import and (m := RE_IMPORT.search(lazy_value)):
                    lazy = m.group(1)
                elif rules.lazy_string and (m := RE_LAZY_STRING.match(lazy_value)):
                    lazy = m.group(1)
            component = p.get("component")
            if not component and rules.standalone and (lc := p.get("loadComponent")):
                m = RE_THEN_MEMBER.search(lc)
                component = m.group(1) if m else None
            has_children = "children" in p
            if lazy is not None:
                out.append(Artifact(kind="route_lazy", file=rel, line=p["line"], path=full, service=service, extra={"lazy": lazy, "relative": relative}))
            if component and (not has_children or relative):
                out.append(Artifact(kind="route", file=rel, line=p["line"], path=full, component=component, symbol=component, service=service,
                                    extra={"relative": relative, "angular": True}))
            if has_children:
                _routes_in(text, p["children"], full, rel, rules, service, out)
            j = obj_end
        elif text[j] in "'\"`":
            j = _skip_string(text, j)
            continue
        elif text[j] == "/" and (skip := _skip_comment(text, j)) is not None:
            j = skip
            continue
        j += 1


def route_artifacts(rel: str, text: str, service: str | None, rules: Rules) -> list["Artifact"]:
    """The routes declared in a file of an Angular application, the nested ones with their whole path within the file, and the
    lazily loaded modules as `route_lazy` (the routes of the module they load are put under them by `compose_routes`)."""
    out: list[Artifact] = []
    for m in RE_ROUTES_ARRAY.finditer(text):
        _routes_in(text, m.end() - 1, "", rel, rules, service, out)
    seen: set[tuple[str, str, str | None]] = set()
    unique = []
    for a in out:  # `Routes = [...]` and the `forChild(routes)` that uses it are one declaration
        k = (a.kind, a.path or "", a.component)
        if k not in seen:
            seen.add(k)
            unique.append(a)
    return unique


def is_angular_routing(text: str) -> bool:
    return "@angular/router" in text or "RouterModule" in text or "provideRouter" in text


def compose_routes(artifacts: list["Artifact"]) -> None:
    """Put the routes of a lazily loaded module under the route that loads it: `customers` loads `./customers/customers.module`,
    whose routing module says `:id/edit`, so the screen is at `/customers/:id/edit`."""
    lazies = [a for a in artifacts if a.kind == "route_lazy"]
    if not lazies:
        return
    by_file: dict[str, list[Artifact]] = {}
    for a in artifacts:
        if a.kind in ("route", "route_lazy"):
            by_file.setdefault(a.file, []).append(a)
    done: set[str] = set()

    def place(parent: "Artifact", depth: int) -> None:
        if depth > 6:
            return
        target_dir = posixpath.dirname(resolve(parent.file, parent.extra["lazy"]))
        for f, arts in by_file.items():
            if f == parent.file or f in done or posixpath.dirname(f) != target_dir:
                continue
            done.add(f)
            for a in arts:
                a.path = "/" + "/".join(x for x in ((parent.path or "").strip("/"), (a.path or "").strip("/")) if x)
            for a in arts:
                if a.kind == "route_lazy":
                    place(a, depth + 1)

    for parent in [a for a in lazies if not _is_loaded(a, lazies)]:  # the ones in the root routing first; they place the rest
        place(parent, 0)


def _is_loaded(route: "Artifact", lazies: list["Artifact"]) -> bool:
    """Is this lazy route itself in a file that another lazy route loads?"""
    return any(posixpath.dirname(resolve(x.file, x.extra["lazy"])) == posixpath.dirname(route.file) and x is not route for x in lazies)


# ---------------------------------------------------------------------------------------------- components, services, templates

def describe_classes(rel: str, lines: list[str]) -> dict[str, dict[str, Any]]:
    """For each class of a file: what it is (component, service, module) and, for a component, where its template is."""
    out: dict[str, dict[str, Any]] = {}
    for i, line in enumerate(lines):
        m = re.match(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Z]\w*)", line)
        if not m:
            continue
        window = "\n".join(lines[max(0, i - 15):i])
        deco = None
        for d in RE_DECORATOR.finditer(window):
            deco = d.group(1)  # the nearest one above the class
        info: dict[str, Any] = {"angular": deco}
        if deco == "Component":
            if t := RE_TEMPLATE_URL.search(window):
                info["template"] = resolve(rel, t.group(1)) + ".html"
        out[m.group(1)] = info
    return out


def injections(lines: list[str], rules: Rules) -> dict[str, str]:
    """What a file's classes take in: property name -> class (constructor parameters, and inject() from Angular 14)."""
    out: dict[str, str] = {}
    text = "\n".join(lines)
    for m in RE_CTOR_PROP.finditer(text):
        out[m.group(1)] = m.group(2)
    if rules.standalone:
        for m in RE_INJECT_FN.finditer(text):
            out[m.group(1)] = m.group(2)
    return out


def member_at(lines: list[str], i: int) -> str | None:
    """The method a line is in: the nearest definition at or above it."""
    for j in range(i, -1, -1):
        m = RE_MEMBER_DEF.match(lines[j])
        if m and m.group(1) not in NOT_MEMBERS:
            return m.group(1)
    return None


def uses(lines: list[str], injected: dict[str, str]) -> list[tuple[int, str, str]]:
    """(line, property, method) for every `this.<injected>.<method>(`: the calls from a class to a service it was given."""
    out = []
    for i, line in enumerate(lines):
        for m in RE_THIS_CALL.finditer(line):
            if m.group(1) in injected:
                out.append((i, m.group(1), m.group(2)))
    return out


# ---------------------------------------------------------------------------------------------- links

def link_from_array(expr: str) -> tuple[str, bool] | None:
    """`'/customers', c.id, 'edit'` as a path, and whether it is relative to the current route: each quoted piece is a segment,
    anything else is a parameter."""
    parts = _split_top(expr)
    if not parts:
        return None
    segs: list[str] = []
    for p in parts:
        lit = re.fullmatch(r"['\"`](.*)['\"`]", p)
        if lit:
            segs += [s for s in lit.group(1).strip().split("/") if s] if lit.group(1).strip("/") else []
        else:
            segs.append("{}")
    first = re.fullmatch(r"['\"`](.*)['\"`]", parts[0])
    absolute = bool(first and first.group(1).startswith("/"))
    return ("/" if absolute else "") + "/".join(segs), not absolute


def template_links(text: str) -> list[tuple[int, str, bool]]:
    """(line, path, relative) for every link of a template: routerLink="/x", [routerLink]="['/x', id, 'edit']", href="/x"."""
    out: list[tuple[int, str, bool]] = []
    for m in RE_ROUTER_LINK.finditer(text):
        value = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
        if value.startswith("[") and value.endswith("]"):
            got = link_from_array(value[1:-1])
            if got and got[0]:
                out.append((_line_of(text, m.start()), got[0], got[1]))
            continue
        quoted = re.fullmatch(r"['\"`](.*)['\"`]", value)
        raw = RE_INTERPOLATION.sub("{}", quoted.group(1) if quoted else value)
        if "[routerLink]" in m.group(0) and not quoted:
            continue  # a property of the component, not a path
        if raw:
            out.append((_line_of(text, m.start()), raw.split("?")[0], not raw.startswith("/")))
    for m in RE_HREF.finditer(text):
        raw = RE_INTERPOLATION.sub("{}", m.group(1)).split("?")[0]
        if not raw.startswith("/api/"):
            out.append((_line_of(text, m.start()), raw, False))
    return out
