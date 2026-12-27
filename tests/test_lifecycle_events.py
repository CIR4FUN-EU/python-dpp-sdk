"""Typed decoding of the repository's lifecycle event records."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from dpp_sdk.core import DppLifecycleEventRecord, DppLifecycleEventType
from dpp_sdk.core.errors import DppMappingError

# The payload the repository's OpenAPI example documents for GET /internal/dpps/{id}/events.
DOCUMENTED_PAYLOAD = [
    {
        "eventId": "event-001",
        "dppId": "urn:example:dpp:chair-001",
        "eventType": "DPP_CREATED",
        "occurredAt": "2026-06-08T10:00:00Z",
    }
]


def test_the_documented_payload_decodes() -> None:
    (event,) = DppLifecycleEventRecord.from_payload(DOCUMENTED_PAYLOAD)

    assert event.event_id == "event-001"
    assert event.dpp_id == "urn:example:dpp:chair-001"
    assert event.event_type is DppLifecycleEventType.DPP_CREATED
    assert event.occurred_at == datetime(2026, 6, 8, 10, 0, tzinfo=UTC)


def test_the_postgres_only_fields_are_optional() -> None:
    """versionNo and operationId are populated by PostgreSQL and left null in memory."""
    in_memory, persisted = DppLifecycleEventRecord.from_payload(
        [
            DOCUMENTED_PAYLOAD[0],
            {**DOCUMENTED_PAYLOAD[0], "versionNo": 3, "operationId": "op-7"},
        ]
    )

    assert (in_memory.version_no, in_memory.operation_id) == (None, None)
    assert (persisted.version_no, persisted.operation_id) == (3, "op-7")


def test_every_event_type_the_repository_records_is_known() -> None:
    recorded = ["DPP_CREATED", "DPP_UPDATED", "DATA_ELEMENT_UPDATED", "DPP_DELETED"]

    assert [DppLifecycleEventType(value) for value in recorded] == list(DppLifecycleEventType)


def test_additional_data_is_kept_and_records_are_immutable() -> None:
    (event,) = DppLifecycleEventRecord.from_payload(
        [{**DOCUMENTED_PAYLOAD[0], "data": {"elementIdPath": "$.elements[1]"}}]
    )

    assert event.data == {"elementIdPath": "$.elements[1]"}
    with pytest.raises(ValidationError):
        event.event_id = "changed"  # type: ignore[misc]


def test_an_empty_history_decodes_to_no_records() -> None:
    assert DppLifecycleEventRecord.from_payload([]) == ()


@pytest.mark.parametrize(
    "payload",
    [
        {"eventId": "event-001"},
        "not a list",
        None,
        [{"occurredAt": "not a timestamp"}],
        [{"eventType": "DPP_TELEPORTED"}],
    ],
)
def test_a_payload_that_is_not_event_records_is_a_mapping_error(payload: object) -> None:
    with pytest.raises(DppMappingError):
        DppLifecycleEventRecord.from_payload(payload)


def test_unknown_fields_are_ignored_so_a_newer_service_still_decodes() -> None:
    (event,) = DppLifecycleEventRecord.from_payload(
        [{**DOCUMENTED_PAYLOAD[0], "somethingAddedLater": 42}]
    )

    assert event.event_id == "event-001"
