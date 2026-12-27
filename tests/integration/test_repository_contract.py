"""Live repository contract: every supported route against a running service.

Folded from the demo's REP-01 to REP-15 scenario matrix. Readiness (REP-01) is the
``repository_ready`` fixture; each remaining scenario is one test, so a failure names the
operation that broke instead of an index into a report.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

import pytest

from dpp_sdk import Dpp4FunJsonCodec
from dpp_sdk.clients import (
    DppApiClientError,
    DppMappingClientError,
    DppRepoClient,
    DppRepresentation,
)
from dpp_sdk.core import DppLifecycleEventRecord, DppLifecycleEventType

from .passports import DemoIdentity, build_complete_passport

pytestmark = pytest.mark.integration


@pytest.fixture
def wire(identity: DemoIdentity) -> dict[str, Any]:
    """The passport as FULL JSON, which is also what a read must give back."""
    document: dict[str, Any] = json.loads(
        Dpp4FunJsonCodec().to_json(build_complete_passport(identity))
    )
    return document


@pytest.fixture
def stored(
    repository: DppRepoClient, identity: DemoIdentity, wire: dict[str, Any]
) -> Iterator[str]:
    """Create the passport, hand over its identifier, and delete it afterwards."""
    created = repository.create_dpp(wire, DppRepresentation.FULL)
    assert created.digital_product_passport_id == str(identity.dpp_id)
    try:
        yield str(identity.dpp_id)
    finally:
        # A test may have deleted it already; that is the point of one of them.
        with suppress(DppApiClientError):
            repository.delete_dpp_by_id(str(identity.dpp_id))


def _element_path(wire: dict[str, Any], aspect: str, leaf: str) -> tuple[str, dict[str, Any]]:
    aspect_index = next(
        index for index, element in enumerate(wire["elements"]) if element["elementId"] == aspect
    )
    leaves = wire["elements"][aspect_index]["elements"]
    leaf_index = next(index for index, element in enumerate(leaves) if element["elementId"] == leaf)
    return f"$.elements[{aspect_index}].elements[{leaf_index}]", leaves[leaf_index]


def test_create_returns_the_submitted_identifier(
    repository: DppRepoClient, identity: DemoIdentity, wire: dict[str, Any]
) -> None:
    created = repository.create_dpp(wire, DppRepresentation.FULL)
    try:
        assert created.digital_product_passport_id == str(identity.dpp_id)
    finally:
        repository.delete_dpp_by_id(str(identity.dpp_id))


def test_read_compressed_returns_the_passport(repository: DppRepoClient, stored: str) -> None:
    payload = repository.read_dpp_by_id(stored, DppRepresentation.COMPRESSED).payload

    assert isinstance(payload, dict)
    assert payload["digitalProductPassportId"] == stored


def test_read_full_returns_the_submitted_document_unchanged(
    repository: DppRepoClient, stored: str, wire: dict[str, Any]
) -> None:
    payload = repository.read_dpp_by_id(stored, DppRepresentation.FULL).payload

    assert payload == wire


def test_read_by_product_identifier(
    repository: DppRepoClient, stored: str, identity: DemoIdentity
) -> None:
    payload = repository.read_dpp_by_product_id(identity.product_id).payload

    assert isinstance(payload, dict)
    assert payload["digitalProductPassportId"] == stored


def test_read_version_by_identifier_and_date(repository: DppRepoClient, stored: str) -> None:
    response = repository.read_dpp_version_by_id_and_date(
        stored, datetime.now(UTC), DppRepresentation.FULL
    )

    assert isinstance(response.payload, dict)
    assert response.payload["digitalProductPassportId"] == stored


def test_bulk_lookup_by_product_identifiers(
    repository: DppRepoClient, stored: str, identity: DemoIdentity
) -> None:
    response = repository.read_dpp_ids_by_product_ids([identity.product_id], limit=10, cursor="0")

    assert stored in (response.dpp_identifiers or [])


def test_patch_whole_passport(repository: DppRepoClient, stored: str) -> None:
    response = repository.update_dpp_by_id(stored, {"dppStatus": "active"}, DppRepresentation.FULL)

    assert isinstance(response.payload, dict)
    assert response.payload["digitalProductPassportId"] == stored


def test_read_one_data_element(
    repository: DppRepoClient, stored: str, wire: dict[str, Any]
) -> None:
    path, _ = _element_path(wire, "characteristics", "color")

    response = repository.read_data_element(stored, path, DppRepresentation.FULL)

    assert response.payload is not None


def test_patch_one_data_element(
    repository: DppRepoClient, stored: str, wire: dict[str, Any]
) -> None:
    path, element = _element_path(wire, "characteristics", "color")

    response = repository.update_data_element(
        stored, path, {**element, "value": "green"}, DppRepresentation.FULL
    )

    assert response.payload is not None
    reread = repository.read_data_element(stored, path, DppRepresentation.FULL).payload
    assert isinstance(reread, dict)
    assert reread.get("value") == "green"


def test_delete_hides_the_passport(
    repository: DppRepoClient, identity: DemoIdentity, wire: dict[str, Any]
) -> None:
    repository.create_dpp(wire, DppRepresentation.FULL)
    dpp_id = str(identity.dpp_id)

    repository.delete_dpp_by_id(dpp_id)

    with pytest.raises(DppApiClientError):
        repository.read_dpp_by_id(dpp_id)


def test_creating_the_same_passport_twice_is_rejected(
    repository: DppRepoClient, stored: str, wire: dict[str, Any]
) -> None:
    with pytest.raises(DppApiClientError):
        repository.create_dpp(wire, DppRepresentation.FULL)


def test_reading_an_unknown_passport_is_rejected(
    repository: DppRepoClient, identity: DemoIdentity
) -> None:
    with pytest.raises(DppApiClientError):
        repository.read_dpp_by_id(f"missing-{identity.run_id.hex}")


def test_null_passport_is_rejected_before_the_request(repository: DppRepoClient) -> None:
    with pytest.raises(TypeError):
        repository.create_dpp(None)


def test_blank_element_path_is_rejected_before_the_request(
    repository: DppRepoClient, stored: str
) -> None:
    with pytest.raises(ValueError):
        repository.read_data_element(stored, " ")


def test_unknown_element_path_is_rejected_by_the_service(
    repository: DppRepoClient, stored: str
) -> None:
    with pytest.raises((DppApiClientError, DppMappingClientError)):
        repository.read_data_element(stored, "$.elements[999]")


def test_the_listing_contains_the_stored_passport(repository: DppRepoClient, stored: str) -> None:
    payload = repository.read_dpp_list().payload

    assert isinstance(payload, list)
    assert stored in payload


def test_lifecycle_events_record_what_happened_to_the_passport(
    repository: DppRepoClient, stored: str, wire: dict[str, Any]
) -> None:
    """The events endpoint is only useful if its payload decodes into the SDK's records."""
    path, element = _element_path(wire, "characteristics", "color")
    repository.update_data_element(
        stored, path, {**element, "value": "green"}, DppRepresentation.FULL
    )

    events = DppLifecycleEventRecord.from_payload(repository.read_dpp_events(stored).payload)

    assert events, "a created and updated passport has a history"
    assert all(event.dpp_id == stored for event in events)
    assert all(isinstance(event.event_type, DppLifecycleEventType) for event in events)
    assert all(event.occurred_at is not None for event in events)
    recorded = {event.event_type for event in events}
    assert DppLifecycleEventType.DPP_CREATED in recorded
    assert DppLifecycleEventType.DATA_ELEMENT_UPDATED in recorded
