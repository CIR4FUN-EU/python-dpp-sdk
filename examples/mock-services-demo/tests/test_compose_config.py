from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PINNED_REPO = (
    "ghcr.io/cir4fun-eu/dpp-repo-api:"
    "sha-4d3d280227b8349f4e6fa7af732803976615eef6"
    "@sha256:bf36c904a7af28bdf8c08c774007b0c224137b31bcbe92e70647f1386bd5a04a"
)
PINNED_REGISTRY = (
    "ghcr.io/cir4fun-eu/dpp-registry-api:"
    "sha-4d3d280227b8349f4e6fa7af732803976615eef6"
    "@sha256:3d25555e08c05f3462e45e8bc3f11b1bddd8d01541d7dfabd3240b8c03ca9560"
)


def _profile_values(name: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in (PROJECT_ROOT / "env" / name).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            key, value = line.split("=", maxsplit=1)
            values[key] = value
    return values


def test_compose_matches_mock_postgres_topology_with_public_api_images() -> None:
    text = (PROJECT_ROOT / "compose.yaml").read_text(encoding="utf-8")

    assert text.count("\n  dpp-repo-db:") == 1
    assert text.count("\n  dpp-registry-db:") == 1
    assert text.count("\n  dpp-repo-api:") == 1
    assert text.count("\n  dpp-registry-api:") == 1
    assert text.count("image: postgres:16") == 2
    assert "container_name:" not in text
    assert "dpp-repo-db-data:/var/lib/postgresql/data" in text
    assert "dpp-registry-db-data:/var/lib/postgresql/data" in text
    assert "dpp-repo-db-data:" in text
    assert "dpp-registry-db-data:" in text
    assert "${DPP_REPO_IMAGE:-ghcr.io/cir4fun-eu/dpp-repo-api:latest}" in text
    assert "${DPP_REGISTRY_IMAGE:-ghcr.io/cir4fun-eu/dpp-registry-api:latest}" in text
    assert '"127.0.0.1:${MOCK_REPO_PORT:-8080}:${MOCK_REPO_PORT:-8080}"' in text
    assert '"127.0.0.1:${MOCK_REGISTRY_PORT:-8081}:${MOCK_REGISTRY_PORT:-8081}"' in text
    assert '"127.0.0.1:${MOCK_REPO_POSTGRES_PORT:-5433}:5432"' in text
    assert '"127.0.0.1:${MOCK_REGISTRY_POSTGRES_PORT:-5434}:5432"' in text
    assert "DPP_REPO_BACKEND: postgres" in text
    assert "DPP_REGISTRY_BACKEND: postgres" in text
    assert (
        "SPRING_DATASOURCE_URL: "
        "jdbc:postgresql://dpp-repo-db:5432/${MOCK_REPO_POSTGRES_DB:-dpp_repo}"
    ) in text
    assert (
        "SPRING_DATASOURCE_URL: "
        "jdbc:postgresql://dpp-registry-db:5432/${MOCK_REGISTRY_POSTGRES_DB:-dpp_registry}"
    ) in text
    assert "condition: service_healthy" in text
    assert "condition: service_started" in text
    assert "DEMO_REPO_VERIFICATION_BASE_URL: http://dpp-repo-api:${MOCK_REPO_PORT:-8080}" in text
    assert "build:" not in text
    assert "container-registry.gitlab" not in text


def test_compose_selects_local_open_mode_for_required_default_images() -> None:
    text = (PROJECT_ROOT / "compose.yaml").read_text(encoding="utf-8")
    repository = text.split("\n  dpp-repo-api:\n", 1)[1].split("\n  dpp-registry-api:\n", 1)[0]

    assert "SPRING_PROFILES_ACTIVE: demo-open" in repository
    assert "DPP_REPO_SECURITY_MODE: demo-open" in repository
    assert "DPP_REPO_BIND_ADDRESS: 0.0.0.0" in repository
    registry = text.split("\n  dpp-registry-api:\n", 1)[1]
    assert "DPP_REGISTRY_BIND_ADDRESS: 0.0.0.0" in registry


def test_pinned_profile_uses_approved_tag_plus_digest_references() -> None:
    values = _profile_values("pinned.env")

    assert values["DPP_REPO_IMAGE"] == PINNED_REPO
    assert values["DPP_REGISTRY_IMAGE"] == PINNED_REGISTRY
    assert values["DPP_REPO_BASE_URL"] == "http://localhost:8080"
    assert values["DPP_REGISTRY_BASE_URL"] == "http://localhost:8081"
    assert values["MOCK_REPO_PORT"] == "8080"
    assert values["MOCK_REGISTRY_PORT"] == "8081"
    assert values["DPP_REPO_BACKEND"] == "postgres"
    assert values["DPP_REGISTRY_BACKEND"] == "postgres"


def test_current_maintained_and_legacy_profiles_have_distinct_policy() -> None:
    maintained = _profile_values("0.5.1.env")
    legacy = _profile_values("0.4.0.env")
    legacy_text = (PROJECT_ROOT / "env" / "0.4.0.env").read_text(encoding="utf-8")

    assert maintained["DPP_REPO_IMAGE"].endswith(":0.5.1")
    assert maintained["DPP_REGISTRY_IMAGE"].endswith(":0.5.1")
    assert legacy["DPP_REPO_IMAGE"].endswith(":0.4.0")
    assert legacy["DPP_REGISTRY_IMAGE"].endswith(":0.4.0")
    assert "optional legacy compatibility" in legacy_text.lower()
    assert "non-blocking" in legacy_text.lower()


@pytest.mark.parametrize("profile", ("pinned.env", "0.5.1.env", "0.5.0.env", "0.4.0.env"))
def test_profiles_supply_mock_postgres_runtime_defaults(profile: str) -> None:
    values = _profile_values(profile)

    assert values["MOCK_REPO_PORT"] == "8080"
    assert values["MOCK_REGISTRY_PORT"] == "8081"
    assert values["DPP_REPO_PORT"] == "8080"
    assert values["DPP_REGISTRY_PORT"] == "8081"
    assert values["DPP_REPO_BACKEND"] == "postgres"
    assert values["DPP_REGISTRY_BACKEND"] == "postgres"
    assert values["MOCK_REPO_POSTGRES_PORT"] == "5433"
    assert values["MOCK_REGISTRY_POSTGRES_PORT"] == "5434"


def test_current_maintained_profile_is_0_5_1() -> None:
    values = _profile_values("0.5.1.env")

    assert values["DPP_REPO_IMAGE"] == "ghcr.io/cir4fun-eu/dpp-repo-api:0.5.1"
    assert values["DPP_REGISTRY_IMAGE"] == "ghcr.io/cir4fun-eu/dpp-registry-api:0.5.1"
