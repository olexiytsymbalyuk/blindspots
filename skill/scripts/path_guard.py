#!/usr/bin/env python3
"""Claude Code hook: lets the blindspots agents read only inside the allowed folders.

Reads the hook's JSON from stdin. Exit 0 allows the read, exit 2 blocks it.
Claude Code allows a call when a hook breaks, so every failure here must exit 2.
"""
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

ROOTS_FILE = Path(__file__).resolve().parent / "allowed_roots.txt"


def denial(payload: dict, roots: List[Path]) -> Optional[str]:
    """Why this call is blocked, or None when it is allowed."""
    if payload.get("tool_name") != "Read":
        return "only Read is allowed here"
    path = payload["tool_input"].get("file_path")
    if not path or not os.path.isabs(path):
        return "a full file path is needed"
    target = Path(os.path.realpath(path))
    if any(same_folder(folder, root) for folder in [target] + list(target.parents) for root in roots):
        return None
    return "%s is outside the allowed project folders" % path


def same_folder(one: Path, other: Path) -> bool:
    # asks the disk instead of comparing text, because one folder can be spelled in several ways
    try:
        return os.path.samefile(str(one), str(other))
    except OSError:
        return False


def load_roots(roots_file: Path) -> List[Path]:
    lines = [line.strip() for line in roots_file.read_text(encoding="utf-8").splitlines()]
    # a relative line or "/" would open far more than one projects folder
    roots = [Path(line) for line in lines if os.path.isabs(line) and os.path.realpath(line) != os.sep]
    if not roots:
        raise ValueError("no usable folder in %s" % roots_file)
    return roots


def main() -> int:
    try:
        reason = denial(json.load(sys.stdin), load_roots(ROOTS_FILE))
    except Exception as error:
        reason = "the guard could not run (%s: %s)" % (type(error).__name__, error)
    if reason is None:
        return 0
    print("blindspots guard: %s" % reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
