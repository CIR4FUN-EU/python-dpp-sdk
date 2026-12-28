"""Shared setup for the live contract tests.

These tests run only with ``--run-mock-services`` against a repository and registry that
are already running; ``python scripts/integration_test.py`` starts them from the images
published by the Java SDK. Base URLs come from the environment so the same tests can
target any deployment.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import httpx
import pytest

from dpp_sdk.clients import DppRegistryClient, DppRepoClient

from .passports import DemoIdentity

READINESS_TIMEOUT_SECONDS = float(os.environ.get("DPP_STARTUP_TIMEOUT_SECONDS", "120"))
HERE = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Everything in this folder is live, so no test here can miss the opt-in gate."""
    for item in items:
        if item.path.is_relative_to(HERE):
            item.add_marker(pytest.mark.integration)


def _base_url(name: str, default: str) -> str:
    value = os.environ.get(name, default).strip()
    if not value:
        pytest.skip(f"{name} is empty")
    return value


def _await_health(base_url: str) -> None:
    """Poll ``GET /health`` until it succeeds, or fail with what the last attempt said."""
    url = base_url.rstrip("/") + "/health"
    deadline = monotonic() + READINESS_TIMEOUT_SECONDS
    attempts = 0
    last = "no attempt completed"
    with httpx.Client(timeout=2.0) as client:
        while monotonic() < deadline:
            attempts += 1
            try:
                response = client.get(url)
                if response.is_success:
                    return
                last = f"HTTP {response.status_code}"
            except httpx.HTTPError as exc:
                last = f"{type(exc).__name__}: {exc}"
            sleep(0.25)
    pytest.fail(f"{url} was not ready after {attempts} attempt(s): {last}")


@pytest.fixture(scope="session")
def live_services_requested(pytestconfig: pytest.Config) -> None:
    """Session fixtures resolve before the marker gate, so they check the flag themselves."""
    if not pytestconfig.getoption("--run-mock-services"):
        pytest.skip("requires --run-mock-services and running services")


@pytest.fixture(scope="session")
def repository_base_url(live_services_requested: None) -> str:
    return _base_url("DPP_REPO_BASE_URL", "http://localhost:8080")


@pytest.fixture(scope="session")
def registry_base_url(live_services_requested: None) -> str:
    return _base_url("DPP_REGISTRY_BASE_URL", "http://localhost:8081")


@pytest.fixture(scope="session")
def repository_ready(repository_base_url: str) -> str:
    """The repository answers its public health route (the old REP-01)."""
    _await_health(repository_base_url)
    return repository_base_url


@pytest.fixture(scope="session")
def registry_ready(registry_base_url: str) -> str:
    """The registry answers its public health route (the old REG-01)."""
    _await_health(registry_base_url)
    return registry_base_url


@pytest.fixture
def repository(repository_ready: str) -> Iterator[DppRepoClient]:
    with DppRepoClient(repository_ready) as client:
        yield client


@pytest.fixture
def registry(registry_ready: str) -> Iterator[DppRegistryClient]:
    with DppRegistryClient(registry_ready) as client:
        yield client


@pytest.fixture
def identity() -> DemoIdentity:
    """Fresh identifiers, so a rerun never collides with an earlier record."""
    return DemoIdentity.from_run_id(uuid4())
