from __future__ import annotations

from uuid import uuid4

import pytest

pytestmark = pytest.mark.integration


def test_repository_scenarios_against_published_mock_image(
    require_mock_services: None,
) -> None:
    from dpp_mock_services_demo.config import load_config
    from dpp_mock_services_demo.fixtures import DemoIdentity
    from dpp_mock_services_demo.reporting import ScenarioStatus
    from dpp_mock_services_demo.repository_scenarios import run_repository_scenarios

    run = run_repository_scenarios(load_config(), DemoIdentity.from_run_id(uuid4()))

    expected_errors = {"REP-12", "REP-13", "REP-14", "REP-15"}
    assert {result.scenario_id for result in run.results} == {
        f"REP-{index:02d}" for index in range(1, 16)
    }
    for result in run.results:
        expected = (
            ScenarioStatus.EXPECTED_ERROR
            if result.scenario_id in expected_errors
            else ScenarioStatus.PASSED
        )
        assert result.status is expected, result
    assert run.cleanup_warnings == ()


def test_registry_scenarios_against_published_mock_image(
    require_mock_services: None,
) -> None:
    from dpp_mock_services_demo.config import load_config
    from dpp_mock_services_demo.fixtures import DemoIdentity
    from dpp_mock_services_demo.registry_scenarios import run_registry_scenarios
    from dpp_mock_services_demo.reporting import ScenarioStatus

    run = run_registry_scenarios(load_config(), DemoIdentity.from_run_id(uuid4()))

    failures = [result for result in run.results if result.status is not ScenarioStatus.PASSED]
    assert failures == [], failures
    assert run.cleanup_warnings == ()
