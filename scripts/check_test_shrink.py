"""Fail when a change removes test coverage without saying why.

Deleting a test file or relaxing assertions is legitimate during a refactor, so this
check asks for an explanation rather than forbidding the change. A diff that removes
test lines passes when either

* the same diff changes code under ``src/`` or the demo's ``src/`` (the tests follow a
  real change), or
* the explanation text contains a ``Test-Reduction:`` line saying what moved where.

Usage:

    python scripts/check_test_shrink.py <base-ref> [--explanation-file <path>]

The explanation file is the pull request body on CI; locally, pass the branch's commit
messages or leave it out.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = "Test-Reduction:"
SOURCE_PREFIXES = ("src/", "examples/mock-services-demo/src/")


def _is_test_path(path: str) -> bool:
    return "/tests/" in f"/{path}" or path.startswith("tests/")


def shrinking_test_files(numstat: str) -> dict[str, int]:
    """Return test files that lost more lines than they gained, with the net loss."""
    shrinking: dict[str, int] = {}
    for line in numstat.splitlines():
        fields = line.split("\t")
        if len(fields) != 3:
            continue
        added, removed, path = fields
        if added == "-" or removed == "-" or not _is_test_path(path):
            continue
        net = int(removed) - int(added)
        if net > 0:
            shrinking[path] = net
    return shrinking


def touches_source(numstat: str) -> bool:
    """Return whether the same diff also changes shipped source code."""
    return any(
        line.split("\t")[-1].startswith(SOURCE_PREFIXES)
        for line in numstat.splitlines()
        if len(line.split("\t")) == 3
    )


def verdict(numstat: str, explanation: str) -> str:
    """Return the failure message, or an empty string when the change is acceptable."""
    shrinking = shrinking_test_files(numstat)
    if not shrinking or touches_source(numstat) or MARKER in explanation:
        return ""
    listed = "\n".join(f"  {path}: -{net} lines" for path, net in sorted(shrinking.items()))
    return (
        "Tests lost lines while no shipped source changed:\n"
        f"{listed}\n"
        f"If that is intended, add a '{MARKER} <what moved where>' line to the pull request "
        "body (or a commit message). If it is not, restore the assertions instead of "
        "weakening them to get a green build."
    )


def _numstat(base: str) -> str:
    return subprocess.run(  # noqa: S603
        ["git", "diff", "--numstat", f"{base}...HEAD"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def main(arguments: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="the ref this branch is compared against, e.g. origin/main")
    parser.add_argument("--explanation-file", type=Path, default=None)
    parsed = parser.parse_args(arguments)

    explanation = ""
    if parsed.explanation_file is not None and parsed.explanation_file.is_file():
        explanation = parsed.explanation_file.read_text(encoding="utf-8", errors="replace")

    problem = verdict(_numstat(parsed.base), explanation)
    if problem:
        print(problem)
        return 1
    print("OK: no unexplained loss of test coverage")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
