"""Run every static check and unit-test tier of this repository, cheapest first.

Usage (from the repository root, inside the development environment):

    python scripts/verify.py                       # every tier
    python scripts/verify.py --list                # show the tiers without running them
    python scripts/verify.py --only "secret scan"  # one tier, by name

A tier whose tool is not installed prints ``skipped: <tier> (<reason>)`` and does not
fail locally, so a partial environment still reports the checks it could run. On CI
(``CI=true``) a tier that cannot run fails the build instead: a green result that
silently skipped a tier is a false green.

Slow or environment-dependent suites stay out of this command: the unit tier deselects
everything marked ``integration`` (all of tests/integration/) and fails on any skip, so a
green unit tier means every unit test ran. Run the live tests with
``python scripts/integration_test.py``, which starts the services they need.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Pinned to the same image the Java SDK scans with, so a finding means the same thing.
GITLEAKS_IMAGE = "ghcr.io/gitleaks/gitleaks:v8.21.2"


@dataclass(frozen=True)
class Tier:
    """One verification step and the tool it needs before it can run."""

    name: str
    command: tuple[str, ...]
    module: str = ""
    executable: str = ""

    def resolved(self) -> list[str]:
        if self.module:
            return [sys.executable, "-m", self.module, *self.command]
        return list(self.command)

    def shown(self) -> str:
        if self.module:
            return f"python -m {self.module} {' '.join(self.command)}".rstrip()
        return " ".join(self.command)


TIERS: tuple[Tier, ...] = (
    Tier("format", ("format", "--check", "."), module="ruff"),
    Tier("lint", ("check", "."), module="ruff"),
    Tier("types", (), module="mypy"),
    Tier("unit tests", ("-m", "not integration", "--fail-on-skip"), module="pytest"),
    Tier(
        "secret scan",
        (
            "docker",
            "run",
            "--rm",
            "-v",
            f"{ROOT}:/repo:ro",
            GITLEAKS_IMAGE,
            "dir",
            "/repo",
            "--config=/repo/.gitleaks.toml",
            "--no-banner",
            "--redact",
            "--exit-code=3",
        ),
        executable="docker",
    ),
)


def _is_ci() -> bool:
    return os.environ.get("CI", "").strip().lower() in {"1", "true", "yes"}


def _unavailable(tier: Tier) -> str:
    """Return why the tier cannot run, or an empty string when it can."""
    if tier.module:
        probe = subprocess.run(  # noqa: S603
            [sys.executable, "-c", f"import {tier.module}"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        if probe.returncode != 0:
            return f"{tier.module} is not installed; run python -m pip install -e '.[dev]'"
        return ""
    if not shutil.which(tier.executable):
        return f"{tier.executable} is not on PATH"
    probe = subprocess.run(  # noqa: S603
        [tier.executable, "version"], cwd=ROOT, capture_output=True, check=False
    )
    if probe.returncode != 0:
        return f"{tier.executable} is installed but not usable here"
    return ""


def _run(tier: Tier) -> int:
    print(f"\n=== {tier.name}: {tier.shown()} ===", flush=True)
    return subprocess.run(tier.resolved(), cwd=ROOT, check=False).returncode  # noqa: S603


def main(arguments: Sequence[str]) -> int:
    if "--list" in arguments:
        for tier in TIERS:
            print(f"{tier.name}: {tier.shown()}")
        return 0

    selected = TIERS
    if "--only" in arguments:
        wanted = list(arguments)[list(arguments).index("--only") + 1 :]
        if not wanted:
            print("--only needs a tier name; see --list", file=sys.stderr)
            return 2
        selected = tuple(tier for tier in TIERS if tier.name == wanted[0])
        if not selected:
            print(f"unknown tier {wanted[0]!r}; see --list", file=sys.stderr)
            return 2

    failed: list[str] = []
    skipped: list[str] = []
    for tier in selected:
        reason = _unavailable(tier)
        if reason:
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
