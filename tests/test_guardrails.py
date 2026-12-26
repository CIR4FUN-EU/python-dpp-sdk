"""Checks that keep the repository's own guardrail configuration consistent."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _shrink_check() -> Any:
    spec = importlib.util.spec_from_file_location(
        "check_test_shrink", ROOT / "scripts" / "check_test_shrink.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
    assert check.verdict(shrink + "1\t0\tsrc/dpp_sdk/clients/registry.py\n", "") == ""


def test_growing_or_unrelated_changes_are_not_flagged() -> None:
    check = _shrink_check()

    assert check.verdict("40\t0\ttests/test_clients.py\n", explanation="") == ""
    assert check.verdict("0\t40\tdocs/clients-guide.md\n", explanation="") == ""
    assert check.verdict("-\t-\ttests/fixtures/image.png\n", explanation="") == ""


def test_nested_test_directories_count_as_tests() -> None:
    check = _shrink_check()
    numstat = "0\t12\ttests/integration/test_registry_contract.py\n"

    assert "test_registry_contract.py: -12 lines" in check.verdict(numstat, explanation="")
