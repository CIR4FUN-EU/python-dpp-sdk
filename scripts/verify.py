"""Run every static check and unit-test tier of this repository, cheapest first.

Usage (from the repository root, inside the development environment):

    python scripts/verify.py            # format, lint, types, unit tests, demo tests
    python scripts/verify.py --list     # show the tiers without running them

A tier whose tool is not installed prints ``skipped: <tier> (<reason>)`` and does not
fail locally, so a partial environment still reports the checks it could run. On CI
(``CI=true``) a tier that cannot run fails the build instead: a green result that
silently skipped a tier is a false green.

Slow or environment-dependent suites stay out of this command. Live mock-service runs
are opt-in; see examples/mock-services-demo/ADVANCED_OPERATIONS.md.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "mock-services-demo"


@dataclass(frozen=True)
class Tier:
    """One verification step: a name, the module it needs, and its arguments."""

    name: str
    module: str
    arguments: tuple[str, ...]


TIERS: tuple[Tier, ...] = (
    Tier("format", "ruff", ("format", "--check", ".")),
    Tier("lint", "ruff", ("check", ".")),
    Tier("types", "mypy", ()),
    Tier("unit tests", "pytest", ()),
    Tier("demo tests", "pytest", (str(DEMO.relative_to(ROOT)),)),
)


def _is_ci() -> bool:
    return os.environ.get("CI", "").strip().lower() in {"1", "true", "yes"}


def _missing(module: str) -> bool:
    probe = subprocess.run(  # noqa: S603
        [sys.executable, "-c", f"import {module}"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    return probe.returncode != 0


def _run(tier: Tier) -> int:
    command = [sys.executable, "-m", tier.module, *tier.arguments]
    print(f"\n=== {tier.name}: {' '.join(command[1:])} ===", flush=True)
    return subprocess.run(command, cwd=ROOT, check=False).returncode  # noqa: S603


def main(arguments: Sequence[str]) -> int:
    if "--list" in arguments:
        for tier in TIERS:
            print(f"{tier.name}: python -m {tier.module} {' '.join(tier.arguments)}".rstrip())
        return 0

    failed: list[str] = []
    skipped: list[str] = []
    for tier in TIERS:
        if _missing(tier.module):
            reason = f"{tier.module} is not installed; run python -m pip install -e '.[dev]'"
            if _is_ci():
                print(f"FAILED {tier.name}: {reason}")
                failed.append(tier.name)
            else:
                skipped.append(f"skipped: {tier.name} ({reason})")
            continue
        if _run(tier) != 0:
            failed.append(tier.name)

    print()
    for line in skipped:
        print(line)
    if failed:
        print(f"FAILED: {', '.join(failed)}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
