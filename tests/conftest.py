"""Shared pytest fixtures (port of TestDataFactory / CoreTestDataFactory)."""

from __future__ import annotations

from collections.abc import Generator

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    options = {
        "--run-mock-services": (
            "run integration tests against already-running Mock repository and registry services"
        ),
        "--fail-on-skip": "report every skipped or xfailed test as a failure (the live tiers)",
    }
    for name, help_text in options.items():
        try:
            parser.addoption(name, action="store_true", default=False, help=help_text)
        except ValueError as exc:
            if name not in str(exc):
                raise


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """In a live tier a skip proves nothing, so it fails with the reason it gave."""
    report = yield
    if report.skipped and item.config.getoption("--fail-on-skip"):
        reason = getattr(report, "wasxfail", None) or report.longrepr
        if isinstance(reason, tuple):
            reason = reason[2]
        report.outcome = "failed"
        report.longrepr = f"--fail-on-skip: the test did not run ({reason})"
    return report


@pytest.fixture(autouse=True)
def require_mock_services_for_integration(
    request: pytest.FixtureRequest, pytestconfig: pytest.Config
) -> None:
    """Block every integration-marked test before it can construct a live client."""
    if request.node.get_closest_marker("integration") and not pytestconfig.getoption(
        "--run-mock-services"
    ):
        pytest.skip("requires --run-mock-services and running mock services")
