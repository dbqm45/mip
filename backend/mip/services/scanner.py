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

import hashlib
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..config import settings

EXCLUDED_DIRS = {
    ".git", "node_modules", "dist", "build", "target", ".venv", "venv", "__pycache__", ".idea", ".vscode",
    ".next", "coverage", ".gradle", ".mypy_cache", ".pytest_cache", "vendor",
}
CODE_EXT = {".py", ".java", ".kt", ".js", ".jsx", ".ts", ".tsx", ".vue", ".sql", ".go", ".cs"}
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


def _git(args: list[str], cwd: Path | None = None, timeout: int = 300) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    if proc.returncode != 0:
        raise ScanError(f"git {' '.join(args[:2])} failed: {proc.stderr.strip()[:500]}")
    return proc.stdout.strip()


def is_remote(url: str) -> bool:
    return bool(re.match(r"^(https?://|git@|ssh://)", url))


def checkout(repository_id: str, provider_url: str, branch: str | None) -> tuple[Path, str, str | None]:
    """Return (path, commit_sha, branch). Remote repos are shallow-cloned read-only."""
    if is_remote(provider_url):
        dest = settings.workdir / "repos" / repository_id
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            subprocess.run(["rm", "-rf", str(dest)], check=False)
        args = ["clone", "--depth", "1", "--single-branch"]
        if branch:
            args += ["--branch", branch]
        _git([*args, provider_url, str(dest)])
        sha = _git(["rev-parse", "HEAD"], cwd=dest)
        actual_branch = branch or _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=dest)
        return dest, sha, actual_branch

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
    h = hashlib.sha1()
    for f in sorted(_iter_files(root)):
        rel = f.relative_to(root).as_posix()
        h.update(rel.encode())
        try:
            h.update(f.read_bytes())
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
RE_FE_COMPONENT = re.compile(r"(?:element\s*=\s*\{\s*<\s*(\w+)|component\s*[:=]\s*\{?\s*(\w+))")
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
    return any(RE_SECURED.search(l) and "PermitAll" not in l for l in window)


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
    return (
        any(p in TEST_DIR_HINTS for p in parts[:-1])
        or name.startswith("test_")
        or re.search(r"(test|tests|spec|it)\.(py|java|kt|js|jsx|ts|tsx)$", name, re.IGNORECASE) is not None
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
        nxt = next((l for l in starts if l > a.line), None)
        begin = max(0, a.line - 4)  # include decorators/annotations above
        end = min(len(lines), a.line - 1 + SNIPPET_MAX_LINES, (nxt - 1) if nxt else len(lines))
        a.extra["snippet"] = redact("\n".join(lines[begin:end]))[:SNIPPET_MAX_CHARS]
        a.extra["snippet_start"] = begin + 1
    return arts


def extract_file(rel: str, text: str, service: str | None, repo_kind: str) -> list[Artifact]:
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
    for f in _iter_files(root):
        ext = f.suffix.lower()
        if ext not in CODE_EXT:
            continue
        try:
            if f.stat().st_size > settings.max_file_bytes:
                continue
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        files += 1
        langs[ext.lstrip(".")] = langs.get(ext.lstrip("."), 0) + 1
        rel = f.relative_to(root).as_posix()
        artifacts.extend(extract_file(rel, text, _service_for(rel, services), repo_kind))
    stats = {
        "files_scanned": files,
        "languages": langs,
        "endpoints": sum(a.kind == "endpoint" for a in artifacts),
        "routes": sum(a.kind == "route" for a in artifacts),
        "entities": sum(a.kind == "entity" for a in artifacts),
        "integrations": sum(a.kind == "integration" for a in artifacts),
        "tests": sum(a.kind == "test" for a in artifacts),
        "services": len(services),
    }
    return ScanResult(commit_sha=sha, branch=actual_branch, services=services, artifacts=artifacts, stats=stats)


def artifact_to_dict(a: Artifact) -> dict[str, Any]:
    return {k: v for k, v in asdict(a).items() if v not in (None, {}, [])}
