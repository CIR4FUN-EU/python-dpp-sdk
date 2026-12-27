"""Live registry contract: registration and the metadata-only lookups.

Folded from the demo's REG-01 to REG-04 scenario matrix, plus the typed lookups the
client gained when the Java registry client started returning ``RegistryRecord``.
"""

from __future__ import annotations

import pytest

from dpp_sdk.clients import (
    DppApiClientError,
    DppRegistryClient,
    RegisterDppRequest,
    RegistryRecord,
)

from .passports import DemoIdentity

pytestmark = pytest.mark.integration


@pytest.fixture
def registration(identity: DemoIdentity, repository_base_url: str) -> RegisterDppRequest:
    return RegisterDppRequest(
        unique_product_identifier=identity.product_id,
        digital_product_passport_id=str(identity.dpp_id),
        unique_economic_operator_identifier=f"operator-{identity.run_id.hex}",
        dpp_api_endpoint=repository_base_url,
    )


@pytest.fixture
def registered(registry: DppRegistryClient, registration: RegisterDppRequest) -> str:
    """Register the passport and hand over the registry record identifier.

    The registry API has no delete, so every run uses fresh identifiers instead.
    """
    response = registry.post_new_dpp_to_registry(registration)
    registration_id = response.registration_id
    assert isinstance(registration_id, str) and registration_id.strip()
    return registration_id


def test_registration_returns_a_registry_identifier(registered: str) -> None:
    assert registered


def test_registering_the_same_passport_twice_is_rejected(
    registry: DppRegistryClient, registration: RegisterDppRequest, registered: str
) -> None:
    with pytest.raises(DppApiClientError) as rejected:
        registry.post_new_dpp_to_registry(registration)

    assert rejected.value.http_status == 409


def test_registration_without_a_product_identifier_is_rejected(
    registry: DppRegistryClient, registration: RegisterDppRequest
) -> None:
    invalid = registration.model_copy(update={"unique_product_identifier": ""})

    with pytest.raises(DppApiClientError) as rejected:
        registry.post_new_dpp_to_registry(invalid)

    assert rejected.value.http_status == 400


def test_lookup_by_registry_identifier_returns_a_typed_record(
    registry: DppRegistryClient,
    registered: str,
    identity: DemoIdentity,
    repository_base_url: str,
) -> None:
    record = registry.read_dpp_by_registry_id(registered)

    assert isinstance(record, RegistryRecord)
    assert record.registry_identifier == registered
    assert record.dpp_identifier == str(identity.dpp_id)
    assert record.product_identifier == identity.product_id
    assert record.repo_url == repository_base_url
    assert record.registered_at is not None
    assert record.last_updated_at is not None


def test_lookup_by_dpp_identifier_returns_the_same_record(
    registry: DppRegistryClient, registered: str, identity: DemoIdentity
) -> None:
    record = registry.read_dpp_by_dpp_id(str(identity.dpp_id))

    assert isinstance(record, RegistryRecord)
    assert record.registry_identifier == registered


def test_lookup_of_an_unknown_record_returns_none(
    registry: DppRegistryClient, identity: DemoIdentity
) -> None:
    assert registry.read_dpp_by_registry_id(f"missing-{identity.run_id.hex}") is None
    assert registry.read_dpp_by_dpp_id(f"missing-{identity.run_id.hex}") is None


def test_listing_contains_the_registered_passport(
    registry: DppRegistryClient, registered: str, identity: DemoIdentity
) -> None:
    identifiers = registry.read_dpp_list()

    assert isinstance(identifiers, list)
    assert all(isinstance(item, str) for item in identifiers)
    assert str(identity.dpp_id) in identifiers
