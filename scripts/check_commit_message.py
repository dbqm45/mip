#!/usr/bin/env python3
"""Check a commit message or PR title against Conventional Commits.

Usage:
  python3 scripts/check_commit_message.py "<message>"
  python3 scripts/check_commit_message.py --file <path>     (for the commit-msg hook)
Exit codes: 0 valid, 1 invalid, 2 bad usage.
"""
import sys
from pathlib import Path

import conventional as cv

USAGE = __doc__


def main(argv):
    cv.use_utf8()
    if len(argv) == 2 and argv[0] == "--file":
        text = Path(argv[1]).read_text(encoding="utf-8")
        message = "\n".join(l for l in text.splitlines() if not l.startswith("#")).strip()
    elif len(argv) == 1 and argv[0] not in ("-h", "--help", "--file"):
        message = argv[0]
    else:
        print(USAGE)
        return 2
    errors = cv.lint(message)
    if not errors:
        print("✓ Conventional Commit")
        return 0
    print("✗ Not a valid Conventional Commit:")
    for e in errors:
        print(f"  - {e}")
    print(f"\nFormat:  {cv.FORMAT}")
    print(f"Example: {cv.EXAMPLE}")
    print(f"Types:   {', '.join(cv.TYPES)}")
    print("Breaking change: add `!` after the type/scope or a `BREAKING CHANGE: <what and how to migrate>` footer.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
