"""Checks that keep the repository's own guardrail configuration consistent."""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "mock-services-demo"


def _shrink_check() -> Any:
    spec = importlib.util.spec_from_file_location(
        "check_test_shrink", ROOT / "scripts" / "check_test_shrink.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def test_unexplained_loss_of_test_lines_is_rejected() -> None:
    check = _shrink_check()
    numstat = "0\t40\ttests/test_clients.py\n2\t0\tdocs/clients-guide.md\n"

    problem = check.verdict(numstat, explanation="")

    assert "tests/test_clients.py: -40 lines" in problem
    assert "Test-Reduction:" in problem


def test_shrinking_tests_pass_with_a_source_change_or_an_explanation() -> None:
    check = _shrink_check()
    shrink = "0\t40\ttests/test_clients.py\n"

    assert check.verdict(shrink + "5\t1\tsrc/dpp_sdk/clients/repo.py\n", explanation="") == ""
    assert check.verdict(shrink, explanation="Test-Reduction: moved to test_guardrails.py") == ""
    assert check.verdict(shrink + "1\t0\texamples/mock-services-demo/src/x.py\n", "") == ""


def test_growing_or_unrelated_changes_are_not_flagged() -> None:
    check = _shrink_check()

    assert check.verdict("40\t0\ttests/test_clients.py\n", explanation="") == ""
    assert check.verdict("0\t40\tdocs/clients-guide.md\n", explanation="") == ""
    assert check.verdict("-\t-\ttests/fixtures/image.png\n", explanation="") == ""


def test_the_demo_packages_tests_count_as_tests() -> None:
    check = _shrink_check()
    numstat = "0\t12\texamples/mock-services-demo/tests/test_cli.py\n"

    assert "test_cli.py: -12 lines" in check.verdict(numstat, explanation="")
