"""Lifecycle event records describing what happened to a passport.

A repository records these as it creates, updates and deletes passports, and serves them
from ``GET /internal/dpps/{dppId}/events``. They describe the passport's history and carry
nothing storage-specific, which is why they live with the data model rather than with a
backend or a client; the Java SDK keeps them in ``dpp-core`` for the same reason.

``DppRepoClient.read_dpp_events()`` returns the API envelope, like its Java counterpart.
Decode the payload when you want typed records:

    response = repository.read_dpp_events(dpp_id)
    events = DppLifecycleEventRecord.from_payload(response.payload)
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from .errors import DppMappingError


class DppLifecycleEventType(StrEnum):
    """The event types a repository records."""

    DPP_CREATED = "DPP_CREATED"
    DPP_UPDATED = "DPP_UPDATED"
    DATA_ELEMENT_UPDATED = "DATA_ELEMENT_UPDATED"
    DPP_DELETED = "DPP_DELETED"


class DppLifecycleEventRecord(BaseModel):
    """One recorded change to a passport.

    ``version_no`` and ``operation_id`` are populated by the PostgreSQL backends and left
    empty by the in-memory one, so both are optional. ``data`` holds whatever additional
    strings the recording backend attached.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)

    event_id: str | None = Field(default=None, alias="eventId")
    dpp_id: str | None = Field(default=None, alias="dppId")
    version_no: int | None = Field(default=None, alias="versionNo")
    operation_id: str | None = Field(default=None, alias="operationId")
    event_type: DppLifecycleEventType | None = Field(default=None, alias="eventType")
    occurred_at: AwareDatetime | None = Field(default=None, alias="occurredAt")
    data: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: Any) -> tuple[DppLifecycleEventRecord, ...]:
        """Decode the payload of a lifecycle-events response into typed records.

        Raises ``DppMappingError`` when the payload is not a list of event objects.
        """
        if not isinstance(payload, list):
            raise DppMappingError("Lifecycle event payload is not a list")
        try:
            return tuple(cls.model_validate(item) for item in payload)
        except ValidationError as exc:
            raise DppMappingError("Lifecycle event payload could not be mapped") from exc
