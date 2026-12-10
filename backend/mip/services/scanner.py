"""Repository Scanner + Code Intelligence (C4 containers "Repository Scanner" and "Code Intelligence").

Read-only: repositories are never modified. Remote repositories are cloned (shallow) into
MIP_WORKDIR; local paths are read in place.

Extraction is pattern based (MVP). Each artifact carries evidence: path, symbol and line.
Supported out of the box:
  * HTTP endpoints: Spring (Java/Kotlin), FastAPI/Flask (Python), Express/Nest-like (JS/TS)
  * Frontend routes: React Router (JSX + object config), Angular/Vue router configs
  * Data entities: JPA @Entity, SQLAlchemy/Django models, CREATE TABLE in SQL migrations
  * Integrations: Kafka/Rabbit/JMS listeners, @Scheduled, Celery tasks, queue/topic names
  * Tests: files in test directories / named *test*, *spec*
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..config import settings
from . import angular_ui, api_spec, codeowners, frontend_stack, secret_findings

EXCLUDED_DIRS = {
    ".git", "node_modules", "dist", "build", "target", ".venv", "venv", "__pycache__", ".idea", ".vscode",
    ".next", "coverage", ".gradle", ".mypy_cache", ".pytest_cache", "vendor",
}
CODE_EXT = {".py", ".java", ".kt", ".js", ".jsx", ".ts", ".tsx", ".vue", ".sql", ".go", ".cs"}
# Files that are not code of the application (documents, pictures, styles, archives, data): not worth saying "not read" about.
NOT_CODE_EXT = {".md", ".txt", ".rst", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp", ".lock", ".map", ".woff", ".woff2", ".ttf",
                ".eot", ".otf", ".pdf", ".zip", ".gz", ".tgz", ".jar", ".war", ".class", ".css", ".scss", ".sass", ".less", ".csv", ".log",
                ".json", ".xml", ".iml", ".gitignore", ".gitattributes", ".editorconfig", ".sh", ".bat", ".cmd", ".ps1", ".dockerignore", ".license"}
MANIFESTS = {
    "pom.xml": ("java", "maven"),
    "build.gradle": ("java", "gradle"),
    "build.gradle.kts": ("kotlin", "gradle"),
    "package.json": ("javascript", "node"),
    "pyproject.toml": ("python", "python"),
    "requirements.txt": ("python", "python"),
    "go.mod": ("go", "go"),
}


@dataclass
class Artifact:
    kind: str  # endpoint | route | entity | integration | test
    file: str
    line: int
    symbol: str | None = None
    method: str | None = None
    path: str | None = None
    name: str | None = None
    service: str | None = None
    component: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ServiceInfo:
    name: str
    path: str
    language: str | None
    framework: str | None
    kind: str


@dataclass
class ScanResult:
    commit_sha: str
    branch: str | None
    services: list[ServiceInfo]
    artifacts: list[Artifact]
    stats: dict[str, Any]


class ScanError(RuntimeError):
    pass


# --------------------------------------------------------------------------- checkout


def git_environment() -> dict[str, str]:
    """The environment of every git command.

    With `MIP_GIT_TOKEN` git gets an `Authorization` header for `MIP_GIT_TOKEN_HOST` (and for no other host), as
    configuration given through the environment: the token is not in the command line (visible to every process of
    the machine), not in the URL, and not written to the `.git/config` of the clone.
    """
    # GIT_OPTIONAL_LOCKS=0: `git status` in a repository of somebody else does not even refresh its index; nothing is written there
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    if settings.git_token:
        basic = base64.b64encode(f"x-access-token:{settings.git_token}".encode()).decode()
        n = int(env.get("GIT_CONFIG_COUNT") or 0)  # keep what the operator has set already
        env["GIT_CONFIG_COUNT"] = str(n + 1)
        env[f"GIT_CONFIG_KEY_{n}"] = f"http.https://{settings.git_token_host}/.extraheader"
        env[f"GIT_CONFIG_VALUE_{n}"] = f"AUTHORIZATION: basic {basic}"
    return env


def _scrub(text: str) -> str:
    """The message of a failed git command, without the token in any form git might print it."""
    if settings.git_token:
        basic = base64.b64encode(f"x-access-token:{settings.git_token}".encode()).decode()
        text = text.replace(basic, "***").replace(settings.git_token, "***")
    return text


# The scanner reads. These are the only git commands it may run: `clone` writes into the working directory of this application (never
# into the repository that is analysed), the others only ask. Anything else, a push above all, is refused before git is started.
READ_ONLY_GIT = frozenset({"clone", "rev-parse", "status"})


def _git(args: list[str], cwd: Path | None = None, timeout: int = 300) -> str:
    if not args or args[0] not in READ_ONLY_GIT:
        raise ScanError(f"git {args[0] if args else ''} is not allowed: the scanner only reads the repositories it analyses")
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=git_environment())
    if proc.returncode != 0:
        raise ScanError(_scrub(f"git {' '.join(args[:2])} failed: {proc.stderr.strip()[:500]}"))
    return proc.stdout.strip()


def remove_tree(path: Path) -> None:
    """Delete a directory tree on any OS, without an external `rm`.

    git writes its pack files read-only, and Windows refuses to delete those: on such an error make the file
    writable and try again. Any other failure is a ScanError, since a clone cannot go on top of the old one.
    """
    def make_writable_and_retry(func, p, _exc) -> None:
        os.chmod(p, stat.S_IWRITE)
        func(p)

    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=make_writable_and_retry)
        else:  # `onerror` is deprecated from 3.12, `onexc` does not exist before it
            shutil.rmtree(path, onerror=make_writable_and_retry)
    except OSError as e:
        raise ScanError(f"Cannot remove the previous clone {path}: {e}") from e


def is_remote(url: str) -> bool:
    return bool(re.match(r"^(https?://|git@|ssh://)", url))


class RepositoryNotAllowed(ValueError):
    pass


_SCP_LIKE = re.compile(r"^[\w.-]+@(?P<host>[^:/\s]+):(?P<path>.+)$")  # git@github.com:org/repo.git


def repository_location(url: str) -> tuple[str, list[str]]:
    """Host (lower case) and path segments of a remote repository, whatever form the URL has."""
    scp = _SCP_LIKE.match(url.strip())
    if scp:
        host, path = scp["host"], scp["path"]
    else:
        parts = urlsplit(url.strip())
        host, path = parts.hostname or "", parts.path
    path = re.sub(r"\.git/?$", "", path.strip("/"), flags=re.IGNORECASE)
    return host.lower(), [s for s in path.lower().split("/") if s]


def check_repository_allowed(url: str) -> None:
    """With `MIP_ALLOWED_REPO_HOSTS` set (`github.com/circlek-global`), only repositories under those entries."""
    allowed = settings.allowed_repo_hosts
    if not allowed or not is_remote(url):
        return
    host, segments = repository_location(url)
    for entry in allowed:
        entry_host, *entry_segments = entry.split("/")
        if host == entry_host and segments[:len(entry_segments)] == entry_segments:
            return
    raise RepositoryNotAllowed(f"Repositories of {host or 'this address'} are not allowed on this server; allowed: {', '.join(allowed)}")


def checkout(repository_id: str, provider_url: str, branch: str | None) -> tuple[Path, str, str | None]:
    """Return (path, commit_sha, branch). Remote repos are shallow-cloned read-only."""
    if is_remote(provider_url):
        try:
            check_repository_allowed(provider_url)  # also for a repository registered before the list was set
        except RepositoryNotAllowed as e:
            raise ScanError(str(e)) from e
        dest = settings.workdir / "repos" / repository_id
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            remove_tree(dest)
        args = ["clone", "--depth", "1", "--single-branch"]
        if branch:
            args += ["--branch", branch]
        _git([*args, provider_url, str(dest)])
        sha = _git(["rev-parse", "HEAD"], cwd=dest)
        actual_branch = branch or _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=dest)
        return dest, sha, actual_branch

    if not settings.allow_local_paths:  # also for repositories registered before the switch was turned off
        raise ScanError(f"Local paths are switched off on this server (MIP_ALLOW_LOCAL_PATHS=false): {provider_url}")
    path = Path(provider_url).expanduser()
    if not path.is_absolute():
        from ..config import REPO_ROOT

        path = (REPO_ROOT / path).resolve()
    if not path.is_dir():
        raise ScanError(f"Repository path not found: {provider_url}")
    # Use the real commit only when the directory is itself the root of a git repository;
    # otherwise fingerprint the content so the snapshot is still immutable & reproducible.
    try:
        top = Path(_git(["rev-parse", "--show-toplevel"], cwd=path, timeout=20)).resolve()
        if top == path.resolve():
            dirty = _git(["status", "--porcelain"], cwd=path, timeout=20)
            sha = _git(["rev-parse", "HEAD"], cwd=path, timeout=20)
            br = _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path, timeout=20)
            return path, (sha + ("-dirty" if dirty else "")), br
    except (ScanError, FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return path, "tree-" + _content_hash(path), branch


def _content_hash(root: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(_iter_files(root)):
        rel = f.relative_to(root).as_posix()
        h.update(rel.encode())
        try:
            h.update(f.read_bytes())
        except OSError:
            continue
    for rel in codeowners.LOCATIONS:  # hidden directories are not walked, but who owns what is part of what was scanned
        try:
            if (root / rel).is_file():
                h.update(rel.encode() + (root / rel).read_bytes())
        except OSError:
            continue
    return h.hexdigest()[:16]


def _iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS and not d.startswith(".")]
        for name in filenames:
            yield Path(dirpath) / name


# --------------------------------------------------------------------------- extraction

RE_SPRING_CLASS_MAPPING = re.compile(r"@RequestMapping\(\s*(?:value\s*=\s*|path\s*=\s*)?\"([^\"]*)\"")
RE_SPRING_METHOD = re.compile(
    r"@(Get|Post|Put|Patch|Delete)Mapping(?:\(\s*(?:value\s*=\s*|path\s*=\s*)?(?:\"([^\"]*)\")?[^)]*\))?"
)
RE_JAVA_METHOD_NAME = re.compile(r"\b(?:public|private|protected)?\s*[\w<>\[\], ?]+\s+(\w+)\s*\(")
RE_JAVA_CLASS = re.compile(r"\bclass\s+(\w+)")
RE_PY_ROUTE = re.compile(r"@(\w+)\.(get|post|put|patch|delete|route)\(\s*[\"']([^\"']*)[\"']")
RE_PY_PREFIX = re.compile(r"(\w+)\s*=\s*(?:APIRouter|Blueprint)\(([^)]*)\)")
RE_PY_PREFIX_ARG = re.compile(r"(?:prefix|url_prefix)\s*=\s*[\"']([^\"']*)[\"']")
RE_PY_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)")
RE_JS_ROUTE = re.compile(r"\b(\w+)\.(get|post|put|patch|delete)\(\s*[\"'`]([^\"'`]+)[\"'`]")
RE_JS_USE_PREFIX = re.compile(r"\.use\(\s*[\"'`]([^\"'`]+)[\"'`]\s*,\s*(\w+)")
RE_FE_ROUTE = re.compile(r"\bpath\s*[:=]\s*\{?\s*[\"'`]([^\"'`]*)[\"'`]")
RE_FE_COMPONENT = re.compile(r"(?:element\s*[:=]\s*\{?\s*<\s*(\w+)|component\s*[:=]\s*\{?\s*(\w+))")
RE_JPA_TABLE = re.compile(r"@Table\(\s*name\s*=\s*\"(\w+)\"")
RE_PY_MODEL = re.compile(r"^\s*class\s+(\w+)\s*\(([^)]*)\)\s*:")
RE_PY_TABLENAME = re.compile(r"__tablename__\s*=\s*[\"'](\w+)[\"']")
RE_SQL_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)[`\"]?", re.IGNORECASE)
RE_INTEGRATION = [
    (re.compile(r"@KafkaListener\([^)]*topics\s*=\s*\{?\s*\"([^\"]+)\""), "kafka-consumer"),
    (re.compile(r"@RabbitListener\([^)]*queues\s*=\s*\{?\s*\"([^\"]+)\""), "rabbit-consumer"),
    (re.compile(r"@JmsListener\([^)]*destination\s*=\s*\"([^\"]+)\""), "jms-consumer"),
    (re.compile(r"(?:kafkaTemplate|rabbitTemplate|jmsTemplate)\.(?:send|convertAndSend)\(\s*\"([^\"]+)\""), "producer"),
    (re.compile(r"@Scheduled\(([^)]*)\)"), "scheduled-job"),
    (re.compile(r"@(?:shared_task|celery\.task|app\.task)\b(.*)"), "async-task"),
    (re.compile(r"\b(?:queue|topic)(?:Name)?\s*[:=]\s*[\"']([\w.\-]+)[\"']", re.IGNORECASE), "queue"),
    (re.compile(r"\bcron\.schedule\(\s*[\"']([^\"']+)[\"']"), "scheduled-job"),
]
RE_SECURED = re.compile(
    r"@(PreAuthorize|Secured|RolesAllowed|PermitAll)\b|Depends\(\s*\w*(auth|role|permission|current_user|require)\w*"
    r"|\b(authorize|requireRole|requirePermission|isAuthenticated|authMiddleware|checkRole)\b",
    re.IGNORECASE,
)


def _secured(lines: list[str], i: int, before: int = 3, after: int = 3) -> bool:
    window = lines[max(0, i - before) : min(len(lines), i + after + 1)]
    return any(RE_SECURED.search(w) and "PermitAll" not in w for w in window)


def _secured_annotations(lines: list[str], i: int) -> bool:
    """Java/Kotlin: inspect only the contiguous annotation block directly above/at the mapping."""
    j = i
    while j >= 0 and (j == i or lines[j].strip().startswith("@")):
        if RE_SECURED.search(lines[j]) and "PermitAll" not in lines[j]:
            return True
        j -= 1
    return False


TEST_DIR_HINTS = ("test", "tests", "__tests__", "spec", "e2e")


def _is_test_file(rel: str) -> bool:
    parts = rel.lower().split("/")
    name = parts[-1]
    original = rel.split("/")[-1]
    return (
        any(p in TEST_DIR_HINTS for p in parts[:-1])
        or name.startswith("test_")
        or re.search(r"(test|tests|spec)\.(py|java|kt|js|jsx|ts|tsx)$", name) is not None
        # an integration test is named `FooIT.java` or `foo.it.ts`; a file that merely ends in "it" (CustomerEdit.jsx, Submit.tsx) is not one
        or re.search(r"(?:^|[._-])it\.(py|java|kt|js|jsx|ts|tsx)$", name) is not None
        or re.search(r"[a-z0-9]IT\.(java|kt)$", original) is not None
    )


def _join(prefix: str, path: str) -> str:
    joined = "/" + "/".join(p for p in (prefix.strip("/"), path.strip("/")) if p)
    return joined


def _next_symbol(lines: list[str], start: int, regex: re.Pattern, lookahead: int = 6) -> str | None:
    for j in range(start, min(start + lookahead, len(lines))):
        m = regex.search(lines[j])
        if m and not lines[j].lstrip().startswith("@"):
            return m.group(1)
    return None


SNIPPET_MAX_LINES = 30
SNIPPET_MAX_CHARS = 2500
RE_SECRET = re.compile(
    r"(?i)((?:password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)s?\s*[:=]\s*)([\"'][^\"']{4,}[\"']|\S{8,})"
)
RE_SECRET_LITERAL = re.compile(r"\b(?:AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9-]{10,})\b")


def redact(text: str) -> str:
    """Secrets must never reach prompts or the knowledge base."""
    text = RE_SECRET.sub(lambda m: m.group(1) + "\"<redacted>\"", text)
    return RE_SECRET_LITERAL.sub("<redacted>", text)


def _attach_snippets(arts: list[Artifact], lines: list[str]) -> list[Artifact]:
    """Store a short, redacted code excerpt for endpoints and entities (input for semantic mapping)."""
    starts = sorted(a.line for a in arts if a.kind in ("endpoint", "entity"))
    for a in arts:
        if a.kind not in ("endpoint", "entity"):
            continue
        nxt = next((s for s in starts if s > a.line), None)
        begin = max(0, a.line - 4)  # include decorators/annotations above
        end = min(len(lines), a.line - 1 + SNIPPET_MAX_LINES, (nxt - 1) if nxt else len(lines))
        a.extra["snippet"] = redact("\n".join(lines[begin:end]))[:SNIPPET_MAX_CHARS]
        a.extra["snippet_start"] = begin + 1
    return arts


# ----- what a screen of a frontend does: the components it is made of, the API it calls, the screens it leads to (UI journey)
RE_UI_DECL = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(?:async\s+)?(?:function|class|const)\s+([A-Z][A-Za-z0-9_]*)")
RE_UI_VERB_CALL = re.compile(r"\b(?:axios|http|api|client|httpClient|ky|\$http)\s*\.\s*(get|post|put|patch|delete)\s*(?:<[^>()]*>)?\s*\(\s*([`'\"])([^`'\"]+)\2")
RE_UI_FETCH = re.compile(r"\bfetch\s*\(\s*([`'\"])([^`'\"]+)\1(?:\s*,\s*\{([^}]*)\})?")
RE_UI_LINK = re.compile(r"(?:\bto|\bhref|\brouterLink)\s*=\s*\{?\s*([`'\"])(/[^`'\"]*)\1")
RE_UI_NAV = re.compile(r"\b(?:navigate|navigateByUrl|push|replace)\s*\(\s*\[?\s*([`'\"])(/[^`'\"]*)\1")
RE_UI_METHOD = re.compile(r"method\s*:\s*[`'\"](\w+)")
RE_UI_TEMPLATE = re.compile(r"\$\{[^}]*\}")
UI_FILE_TYPES = (".js", ".jsx", ".ts", ".tsx", ".vue", ".mjs")


def ui_path(raw: str, after: str = "") -> str | None:
    """A path in a call or a link, as a path: no host, no query, a part that is computed written as `{}`; None when it is not one.
    `'/api/customers/' + id` is the path of one customer, not of the list. A computed base in front (`${this.baseUrl}/customers`) is
    not a part of the path."""
    raw = re.sub(r"^https?://[^/]+", "", raw.strip())
    raw = RE_UI_TEMPLATE.sub("{}", raw).split("?")[0].split("#")[0]
    if raw.startswith("{}/"):
        raw = raw[2:]
    if not raw.startswith("/") or re.search(r"\.(?:js|css|png|jpe?g|svg|ico|json|map|woff2?)$", raw):
        return None
    if after.lstrip().startswith("+") and raw.endswith("/"):
        raw += "{}"
    return "/" + raw.strip("/") if raw.strip("/") else "/"


def ui_artifacts(rel: str, lines: list[str], service: str | None, rules: Any = None) -> list[Artifact]:
    """The components declared in a file of a frontend, the calls of the API it makes and the screens it links to, with their lines.
    What it finds is the chain a user's click follows: a screen, the API it calls, the screens it leads to. For Angular it also finds
    what a class is (component, service), where its template is, what it takes in its constructor, and which of those it calls."""
    rules = rules or frontend_stack.Rules()
    out: list[Artifact] = []
    decls = [(i, m.group(1)) for i, line in enumerate(lines) if (m := RE_UI_DECL.match(line))]
    if rel.endswith(".vue") and not decls:
        decls = [(0, rel.rsplit("/", 1)[-1].rsplit(".", 1)[0])]
    classes = angular_ui.describe_classes(rel, lines)
    for i, name in decls:
        info = classes.get(name, {})
        extra = {k: v for k, v in (("angular", info.get("angular")), ("template", info.get("template"))) if v}
        out.append(Artifact(kind="ui_component", file=rel, line=i + 1, name=name, symbol=name, service=service, extra=extra))

    def owner(i: int) -> str | None:  # the component a line belongs to: the last one declared above it, or the first
        above = [n for j, n in decls if j <= i]
        return above[-1] if above else (decls[0][1] if decls else None)

    injected = angular_ui.injections(lines, rules) if classes else {}
    for prop, kind in injected.items():
        out.append(Artifact(kind="ui_inject", file=rel, line=1, name=prop, symbol=kind, service=service, extra={"type": kind}))
    for i, prop, member in angular_ui.uses(lines, injected):
        out.append(Artifact(kind="ui_use", file=rel, line=i + 1, name=member, service=service,
                            extra={"component": owner(i), "prop": prop, "type": injected[prop], "caller": angular_ui.member_at(lines, i)}))

    for i, line in enumerate(lines):
        for m in RE_UI_VERB_CALL.finditer(line):
            if p := ui_path(m.group(3), line[m.end():]):
                out.append(Artifact(kind="ui_call", file=rel, line=i + 1, method=m.group(1).upper(), path=p, service=service,
                                    extra={"component": owner(i), "member": angular_ui.member_at(lines, i)}))
        for m in RE_UI_FETCH.finditer(line):
            if p := ui_path(m.group(2), line[m.end():]):
                verb = RE_UI_METHOD.search(m.group(3) or "")
                out.append(Artifact(kind="ui_call", file=rel, line=i + 1, method=(verb.group(1) if verb else "GET").upper(), path=p,
                                    service=service, extra={"component": owner(i), "member": angular_ui.member_at(lines, i)}))
        for regex in (RE_UI_LINK, RE_UI_NAV):
            for m in regex.finditer(line):
                p = ui_path(m.group(2))
                if p and not p.startswith("/api/") and p != "/api":
                    out.append(Artifact(kind="ui_link", file=rel, line=i + 1, path=p, service=service, extra={"component": owner(i)}))
        for m in angular_ui.RE_NAVIGATE_ARRAY.finditer(line):  # this.router.navigate(['/customers', id, 'edit'])
            got = angular_ui.link_from_array(m.group(1))
            if got and got[0] and not got[0].startswith("/api/"):
                out.append(Artifact(kind="ui_link", file=rel, line=i + 1, path=got[0], service=service,
                                    extra={"component": owner(i), **({"relative": True} if got[1] else {})}))
    return out


def template_artifacts(rel: str, text: str, service: str | None) -> list[Artifact]:
    """The links of an Angular template (`routerLink`, `href`): the screen they belong to is the component whose templateUrl names the file."""
    return [Artifact(kind="ui_link", file=rel, line=line, path=path, service=service, extra={"relative": True} if relative else {})
            for line, path, relative in angular_ui.template_links(text) if not path.startswith("/api/")]

def extract_file(rel: str, text: str, service: str | None, repo_kind: str, rules: frontend_stack.Rules | None = None) -> list[Artifact]:
    lines = text.splitlines()
    ext = Path(rel).suffix.lower()
    out: list[Artifact] = []

    if _is_test_file(rel):
        out.append(Artifact(kind="test", file=rel, line=1, name=Path(rel).stem, service=service,
                            extra={"tokens": sorted(_tokens_of_text(text))[:200]}))
        return out

    if ext in {".java", ".kt"}:
        prefix = ""
        cls = None
        for i, line in enumerate(lines):
            if cls is None and (m := RE_JAVA_CLASS.search(line)):
                cls = m.group(1)
            if (m := RE_SPRING_CLASS_MAPPING.search(line)) and not RE_SPRING_METHOD.search(line):
                # class-level mapping precedes the class declaration
                if cls is None or "class" in "".join(lines[i : i + 3]):
                    prefix = m.group(1)
            if m := RE_SPRING_METHOD.search(line):
                method = m.group(1).upper()
                path = _join(prefix, m.group(2) or "")
                sym = _next_symbol(lines, i + 1, RE_JAVA_METHOD_NAME)
                out.append(Artifact(kind="endpoint", file=rel, line=i + 1, method=method, path=path,
                                    symbol=f"{cls}.{sym}" if cls and sym else sym, service=service,
                                    extra={"secured": _secured_annotations(lines, i)}))
            if "@Entity" in line:
                table = None
                for j in range(i, min(i + 5, len(lines))):
                    if t := RE_JPA_TABLE.search(lines[j]):
                        table = t.group(1)
                    if c := RE_JAVA_CLASS.search(lines[j]):
                        out.append(Artifact(kind="entity", file=rel, line=j + 1, name=c.group(1), symbol=c.group(1),
                                            service=service, extra={"table": table}))
                        break

    if ext == ".py":
        prefixes: dict[str, str] = {}
        for m in RE_PY_PREFIX.finditer(text):
            if p := RE_PY_PREFIX_ARG.search(m.group(2)):
                prefixes[m.group(1)] = p.group(1)
        pending_model: str | None = None
        for i, line in enumerate(lines):
            if m := RE_PY_ROUTE.search(line):
                obj, verb, path = m.groups()
                method = "GET" if verb == "route" else verb.upper()
                if verb == "route" and (mm := re.search(r"methods\s*=\s*\[\s*[\"'](\w+)", line)):
                    method = mm.group(1).upper()
                sym = _next_symbol(lines, i + 1, RE_PY_DEF)
                out.append(Artifact(kind="endpoint", file=rel, line=i + 1, method=method,
                                    path=_join(prefixes.get(obj, ""), path), symbol=sym, service=service,
                                    extra={"secured": _secured(lines, i, before=1, after=2)}))
            if m := RE_PY_MODEL.match(line):
                bases = m.group(2)
                if re.search(r"\b(Base|Model|SQLModel|DeclarativeBase|models\.Model)\b", bases) and m.group(1) != "Base":
                    pending_model = m.group(1)
                    out.append(Artifact(kind="entity", file=rel, line=i + 1, name=m.group(1), symbol=m.group(1),
                                        service=service, extra={}))
            if pending_model and (t := RE_PY_TABLENAME.search(line)):
                out[-1].extra["table"] = t.group(1)
                pending_model = None

    if ext in {".js", ".jsx", ".ts", ".tsx", ".vue"}:
        is_frontend = repo_kind == "FRONTEND"
        if not is_frontend:
            prefixes = {var: pfx for pfx, var in RE_JS_USE_PREFIX.findall(text)}
            for i, line in enumerate(lines):
                if m := RE_JS_ROUTE.search(line):
                    obj, verb, path = m.groups()
                    if not path.startswith("/"):
                        continue
                    out.append(Artifact(kind="endpoint", file=rel, line=i + 1, method=verb.upper(),
                                        path=_join(prefixes.get(obj, ""), path), symbol=f"{obj}.{verb}", service=service,
                                        extra={"secured": _secured(lines, i, before=0, after=0)}))
        elif angular_ui.is_angular_routing(text):  # nested and lazily loaded routes, which a line by line reading cannot follow
            out.extend(angular_ui.route_artifacts(rel, text, service, rules or frontend_stack.Rules()))
            out.extend(ui_artifacts(rel, lines, service, rules))
        else:
            for i, line in enumerate(lines):
                if m := RE_FE_ROUTE.search(line):
                    path = m.group(1)
                    if path in {"", "*", "**"}:
                        continue
                    comp = None
                    for j in range(i, min(i + 3, len(lines))):
                        if c := RE_FE_COMPONENT.search(lines[j]):
                            comp = c.group(1) or c.group(2)
                            break
                    out.append(Artifact(kind="route", file=rel, line=i + 1, path="/" + path.lstrip("/"),
                                        component=comp, symbol=comp, service=service))
            out.extend(ui_artifacts(rel, lines, service, rules))

    if ext == ".sql":
        for i, line in enumerate(lines):
            if m := RE_SQL_TABLE.search(line):
                out.append(Artifact(kind="entity", file=rel, line=i + 1, name=m.group(1), symbol=m.group(1),
                                    service=service, extra={"table": m.group(1)}))

    if ext in CODE_EXT and ext != ".sql":
        for i, line in enumerate(lines):
            for regex, itype in RE_INTEGRATION:
                if m := regex.search(line):
                    name = (m.group(1) or "").strip().strip("\"'")[:120] or itype
                    near = _next_symbol(lines, i + 1, RE_JAVA_METHOD_NAME if ext in {".java", ".kt"} else RE_PY_DEF)
                    out.append(Artifact(kind="integration", file=rel, line=i + 1, name=name, symbol=near,
                                        service=service, extra={"type": itype}))
                    break
    return _attach_snippets(out, lines)


_TOKEN_SPLIT = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def _tokens_of_text(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_SPLIT.findall(text) if len(t) > 2}


def detect_services(root: Path, repo_name: str, repo_kind: str) -> list[ServiceInfo]:
    services: list[ServiceInfo] = []
    seen: set[str] = set()
    for f in _iter_files(root):
        if f.name not in MANIFESTS and f.name != "Dockerfile":
            continue
        d = f.parent
        rel = d.relative_to(root).as_posix() or "."
        if rel in seen:
            continue
        seen.add(rel)
        lang, fw = MANIFESTS.get(f.name, (None, None))
        content = ""
        try:
            content = f.read_text(errors="ignore")[:20000] if f.name in MANIFESTS else ""
        except OSError:
            pass
        framework = _detect_framework(content) or fw
        kind = "frontend" if repo_kind == "FRONTEND" or framework in {"react", "angular", "vue", "next"} else "backend"
        services.append(ServiceInfo(name=repo_name if rel == "." else d.name, path=rel, language=lang,
                                    framework=framework, kind=kind))
    if not services:
        services.append(ServiceInfo(name=repo_name, path=".", language=None, framework=None,
                                    kind="frontend" if repo_kind == "FRONTEND" else "backend"))
    # deduplicate nested manifests: keep shallowest per name
    services.sort(key=lambda s: s.path.count("/"))
    return services


def _detect_framework(content: str) -> str | None:
    c = content.lower()
    for marker, fw in (
        ("spring-boot", "spring-boot"), ("org.springframework", "spring"), ("fastapi", "fastapi"),
        ("flask", "flask"), ("django", "django"), ('"next"', "next"), ('"@angular/core"', "angular"),
        ('"vue"', "vue"), ('"react"', "react"), ('"express"', "express"), ("@nestjs/core", "nestjs"),
    ):
        if marker in c:
            return fw
    return None


def _service_for(rel: str, services: list[ServiceInfo]) -> str:
    best = services[0]
    for s in services:
        if s.path == "." or rel == s.path or rel.startswith(s.path + "/"):
            if s.path == "." and best.path != ".":
                continue
            if len(s.path) >= len(best.path) or best.path == ".":
                best = s
    return best.name


def scan(repository_id: str, repo_name: str, provider_url: str, branch: str | None, repo_kind: str) -> ScanResult:
    root, sha, actual_branch = checkout(repository_id, provider_url, branch)
    services = detect_services(root, repo_name, repo_kind)
    artifacts: list[Artifact] = []
    files = 0
    langs: dict[str, int] = {}
    unread: dict[str, int] = {}  # files of a kind the scanner has no reader for
    too_big = 0  # files over the size limit
    # which framework, in which version, as package.json says: it decides which forms of a frontend are read
    stacks = [s for f in _iter_files(root) if f.name == "package.json" and (s := frontend_stack.read_manifest(f, f.parent.relative_to(root).as_posix() or "."))]
    for f in _iter_files(root):
        ext = f.suffix.lower()
        if api_spec.is_spec_file(f.name):  # what an OpenAPI file declares, to compare with what the code serves
            try:
                spec_text = f.read_text(errors="ignore") if f.stat().st_size <= settings.max_file_bytes else ""
            except OSError:
                spec_text = ""
            spec_rel = f.relative_to(root).as_posix()
            artifacts.extend(Artifact(kind="spec_operation", file=spec_rel, line=1, method=o["method"], path=o["path"],
                                      service=_service_for(spec_rel, services), extra={"operation_id": o["operation_id"]})
                             for o in api_spec.operations(spec_text))
            continue
        code = ext in CODE_EXT
        if ext == ".html" and repo_kind == "FRONTEND":  # the templates of an Angular application: where its routerLinks are
            try:
                if f.stat().st_size <= settings.max_file_bytes:
                    html_rel = f.relative_to(root).as_posix()
                    artifacts.extend(template_artifacts(html_rel, f.read_text(errors="ignore"), _service_for(html_rel, services)))
            except OSError:
                pass
            continue
        if not code and not secret_findings.is_config_file(f.name):
            if ext and ext not in NOT_CODE_EXT:  # a kind of file the scanner does not know: said, not silently left out
                unread[ext.lstrip(".")] = unread.get(ext.lstrip("."), 0) + 1
            continue
        try:
            if f.stat().st_size > settings.max_file_bytes:
                too_big += 1
                continue
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        rel = f.relative_to(root).as_posix()
        artifacts.extend(Artifact(kind="secret", file=rel, line=n, name=kind) for n, kind in secret_findings.find(text))  # the place, never the value
        if not code:
            continue
        files += 1
        langs[ext.lstrip(".")] = langs.get(ext.lstrip("."), 0) + 1
        artifacts.extend(extract_file(rel, text, _service_for(rel, services), repo_kind, frontend_stack.rules_for(frontend_stack.stack_for(stacks, rel))))
    angular_ui.compose_routes(artifacts)  # the routes of a lazily loaded module go under the route that loads it
    stats = {
        "files_scanned": files,
        "languages": langs,
        "unread": dict(sorted(unread.items(), key=lambda kv: -kv[1])[:12]),
        "too_big": too_big,
        "endpoints": sum(a.kind == "endpoint" for a in artifacts),
        "routes": sum(a.kind == "route" for a in artifacts),
        "entities": sum(a.kind == "entity" for a in artifacts),
        "integrations": sum(a.kind == "integration" for a in artifacts),
        "tests": sum(a.kind == "test" for a in artifacts),
        "spec_operations": sum(a.kind == "spec_operation" for a in artifacts),
        "ui_calls": sum(a.kind == "ui_call" for a in artifacts),
        "ui_links": sum(a.kind == "ui_link" for a in artifacts),
        "frontend": [{"dir": s.dir, "framework": s.framework, "version": s.version, "major": s.major, "says": frontend_stack.describe(s)}
                     for s in stacks if s.framework != "other"],
        "secrets": sum(a.kind == "secret" for a in artifacts),
        "services": len(services),
        "codeowners": codeowners.read(root),  # who owns which files, for the owner of a feature (None when there is no file)
    }
    return ScanResult(commit_sha=sha, branch=actual_branch, services=services, artifacts=artifacts, stats=stats)


def artifact_to_dict(a: Artifact) -> dict[str, Any]:
    return {k: v for k, v in asdict(a).items() if v not in (None, {}, [])}
