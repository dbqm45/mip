"""Where a secret seems to sit in a scanned repository: file, line and kind. Never the value (todo T07).

The scan redacts secrets from the excerpts it keeps, so they do not reach prompts or the knowledge base. This is the other half: it
tells whoever owns the repository that there is something to remove from it. Only the place is kept, so the report is as safe to
read as the scan itself. It is a hint and not an audit: a value that is read from the environment is not a secret in the file, and
a secret in a shape this does not know is not found.
"""

from __future__ import annotations

import re

RE_KEY = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)s?\s*[:=]\s*([\"'][^\"']{4,}[\"']|\S{8,})"
)
LITERALS = [
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "aws-access-key"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "api-key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "github-token"),
    (re.compile(r"\bxox[abp]-[A-Za-z0-9-]{10,}\b"), "slack-token"),
]
# a value that is read from somewhere else, or a placeholder, is not a secret kept in the file
NOT_A_VALUE = re.compile(r"(?i)env|\$\{|\{\{|<|%\(|%s|\bnull\b|\bnone\b|\bundefined\b|^[\"']?[*x.\-_]+[\"']?$|\(\)|\[")
CONFIG_SUFFIXES = {".properties", ".yml", ".yaml", ".ini", ".toml", ".cfg", ".conf"}


def is_config_file(name: str) -> bool:
    return name.startswith(".env") or any(name.lower().endswith(s) for s in CONFIG_SUFFIXES)


def kind_of(word: str) -> str:
    return word.lower().replace("_", "-").replace("apikey", "api-key")


def find(text: str) -> list[tuple[int, str]]:
    """(line number, kind) of every place that looks like a secret kept in the text. One per line and kind."""
    out: list[tuple[int, str]] = []
    for n, line in enumerate(text.splitlines(), 1):
        seen: set[str] = set()
        for m in RE_KEY.finditer(line):
            if not NOT_A_VALUE.search(m.group(2)):
                seen.add(kind_of(m.group(1)))
        for rx, kind in LITERALS:
            if rx.search(line):
                seen.add(kind)
        out.extend((n, k) for k in sorted(seen))
    return out
