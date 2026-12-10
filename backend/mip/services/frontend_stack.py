"""Which frontend framework a repository uses, and in which version, from its package.json (UI Journey Analysis; docs/ui-journey.md).

Angular is not written one way: before version 9 a lazy module is `loadChildren: './x/x.module#XModule'`, from 8 it is
`import('./x/x.module')`, from 14 a component can stand alone (`loadComponent`) and a class can `inject()` what it needs, where before
it took it in the constructor. So the scanner asks the package.json of the frontend first, and reads the forms that version knows. A
repository without one, or with a version it cannot read, is read in every form, and says that the version was not known.

What package.json holds is a range ("^15.2.0"), not the version that is installed; the major version is what is used here.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Stack:
    dir: str  # the directory of the package.json, relative to the repository ("." for the root)
    framework: str  # angular | angularjs | react | vue | other
    version: str | None  # as written in package.json: a range, not the installed version
    major: int | None


@dataclass(frozen=True)
class Rules:
    """The forms of a framework that the scanner reads, for the version it found."""

    lazy_string: bool = True  # loadChildren: './x/x.module#XModule'
    lazy_import: bool = True  # loadChildren: () => import('./x/x.module').then(...)
    standalone: bool = True  # loadComponent, inject()
    note: str = "The version of Angular is not known: every form is read."


def _major(spec: str | None) -> int | None:
    m = re.search(r"\d+", spec or "")
    return int(m.group()) if m else None


def read_manifest(path: Path, rel_dir: str) -> Stack | None:
    try:
        data = json.loads(path.read_text(errors="ignore"))
    except (OSError, ValueError):
        return None
    deps = {**(data.get("devDependencies") or {}), **(data.get("dependencies") or {})} if isinstance(data, dict) else {}
    if "@angular/core" in deps:
        return Stack(rel_dir, "angular", str(deps["@angular/core"]), _major(str(deps["@angular/core"])))
    if "angular" in deps:  # the package "angular" is AngularJS (1.x), a different framework
        return Stack(rel_dir, "angularjs", str(deps["angular"]), _major(str(deps["angular"])))
    for name, fw in (("react", "react"), ("vue", "vue")):
        if name in deps:
            return Stack(rel_dir, fw, str(deps[name]), _major(str(deps[name])))
    return Stack(rel_dir, "other", None, None) if deps else None


def stack_for(stacks: list[Stack], rel: str) -> Stack | None:
    """The package.json that governs a file: the nearest one above it."""
    above = [s for s in stacks if s.dir == "." or rel == s.dir or rel.startswith(s.dir + "/")]
    return max(above, key=lambda s: 0 if s.dir == "." else len(s.dir.split("/")), default=None)


def rules_for(stack: Stack | None) -> Rules:
    if stack is None or stack.framework != "angular" or stack.major is None:
        return Rules()
    m = stack.major
    lazy_string, lazy_import, standalone = m < 9, m >= 8, m >= 14
    forms = ["NgModule routing", "constructor injection"]
    if lazy_string:
        forms.append("lazy modules written 'path#Module'")
    if lazy_import:
        forms.append("lazy modules with import()")
    if standalone:
        forms += ["standalone components (loadComponent)", "inject()"]
    else:
        forms.append("no standalone components or inject() (they are from Angular 14)")
    return Rules(lazy_string, lazy_import, standalone, f"Angular {m} (from package.json, {stack.version}): " + ", ".join(forms) + ".")


def describe(stack: Stack) -> str:
    if stack.framework == "angularjs":
        return f"AngularJS {stack.version} (from package.json in {stack.dir}): the old framework, its routes and templates are not read."
    if stack.framework == "angular":
        return rules_for(stack).note if stack.major else "Angular (version not readable from package.json): every form is read."
    if stack.framework == "other":
        return f"package.json in {stack.dir} names no frontend framework the scanner knows."
    return f"{stack.framework.capitalize()} {stack.version} (from package.json in {stack.dir})."


def resolve(from_file: str, target: str) -> str:
    """`./customers/customers.module` written in a file, as a path in the repository (without an extension)."""
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(from_file), target))
    return re.sub(r"\.(?:ts|js|html)$", "", joined)
