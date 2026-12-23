"""Checks that keep the repository's own guardrail configuration consistent."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "mock-services-demo"


def _ruff_lint(pyproject: Path) -> dict[str, Any]:
    with pyproject.open("rb") as handle:
        return tomllib.load(handle)["tool"]["ruff"]["lint"]


def test_demo_package_enforces_the_same_ruff_rules_as_the_sdk() -> None:
    """The demo ships its own pyproject, so its rule set has to be kept in step by hand.

    Only ``per-file-ignores`` may differ: the demo is a console journey that prints,
    holds disposable demo secrets and drives Docker Compose.
    """
    sdk = _ruff_lint(ROOT / "pyproject.toml")
    demo = _ruff_lint(DEMO / "pyproject.toml")

    assert demo["select"] == sdk["select"]
    assert demo["flake8-tidy-imports"] == sdk["flake8-tidy-imports"]
