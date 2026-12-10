#!/usr/bin/env python3
"""Print one version's CHANGELOG entry (without its heading), for use as GitHub Release notes.

Usage: python3 scripts/release_notes.py X.Y.Z      (run from the repository root)
Exit codes: 0 printed, 1 no such entry, 2 bad usage.
"""
import sys
from pathlib import Path

import conventional as cv


def main(argv):
    cv.use_utf8()
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    path = Path("CHANGELOG.md")
    body = cv.extract_entry(path.read_text(encoding="utf-8"), argv[0]) if path.exists() else None
    if not body:
        print(f"error: no CHANGELOG entry for {argv[0]}")
        return 1
    print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
