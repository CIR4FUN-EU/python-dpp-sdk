"""Live secured-mode contract: EN 18239 field-level authorization over HTTP.

Folded from the demo's `security` journey. It needs a repository in ``secured`` mode and
an identity provider; ``python scripts/integration_test.py --secured`` starts both from
the Java SDK's own deployment files. The ``secured`` marker keeps the module out of the
demo-open phase; inside the secured phase missing secrets or a refusing identity provider
fail the run, because a skipped authorization check proves nothing.

The credentials are the disposable ones published in the Java SDK's demo realm; the stack
is loopback-only and holds no real data.
"""

from __future__ import annotations

import json
import os
from collections.abc import Generator, Iterator
from typing import Any

import httpx
import pytest

from dpp_sdk import Dpp4FunJsonCodec
from dpp_sdk.clients import (
    DppApiClientError,
    DppHttpClientError,
    DppRepoClient,
    DppRepresentation,
)
from dpp_sdk.dpp4fun import Nameplate

from .passports import DemoIdentity, build_complete_passport

pytestmark = pytest.mark.secured

SEEDED_DPP_ID = os.environ.get("DPP_SECURITY_SEEDED_DPP_ID", "49192c87-20c8-4b6f-88de-48b56ca4c211")
CLIENT_SECRETS = {
    "dpp-reader": "DPP_DEMO_READER_SECRET",
    "dpp-editor": "DPP_DEMO_EDITOR_SECRET",
    "foreign-reader": "DPP_DEMO_FOREIGN_SECRET",
}


class _Bearer(httpx.Auth):
    """A token the test can swap, so one client can act as several callers."""

    def __init__(self) -> None:
        self.token: str | None = None

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        if self.token is not None:
            request.headers["Authorization"] = f"Bearer {self.token}"
        yield request


@pytest.fixture(scope="session")
def token_endpoint() -> str:
    configured = os.environ.get("DPP_SECURITY_TOKEN_URL", "").strip()
    if configured:
        return configured
    port = os.environ.get("DPP_IDP_PORT", "8180")
    return f"http://127.0.0.1:{port}/realms/cir4fun/protocol/openid-connect/token"


@pytest.fixture(scope="session")
def tokens(token_endpoint: str) -> dict[str, str]:
    """Client-credentials tokens for the three demo callers, or fail the secured phase."""
    missing = [name for name in CLIENT_SECRETS.values() if not os.environ.get(name, "").strip()]
    if missing:
        pytest.fail(f"secured mode needs {', '.join(missing)}")

    issued: dict[str, str] = {}
    with httpx.Client(timeout=15.0, follow_redirects=False) as client:
        for client_id, secret_name in CLIENT_SECRETS.items():
            response = client.post(
                token_endpoint,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": os.environ[secret_name].strip(),
                },
                headers={"Accept": "application/json"},
            )
            if response.status_code != 200:
                pytest.fail(f"the identity provider rejected {client_id}")
            token = response.json().get("access_token")
            if not isinstance(token, str) or not token.strip():
                pytest.fail(f"the identity provider issued no token for {client_id}")
            issued[client_id] = token
    return issued


@pytest.fixture
def caller(repository_ready: str) -> Iterator[tuple[DppRepoClient, _Bearer]]:
    bearer = _Bearer()
    with (
        httpx.Client(auth=bearer, follow_redirects=False) as http,
        DppRepoClient(repository_ready, client=http) as repository,
    ):
        yield repository, bearer


def _owned_passport(identity: DemoIdentity) -> dict[str, Any]:
    """A passport the editor's organization owns, carrying the brand its grant covers.

    ``nameplate.brand`` is the field the demo policy lets an editor write and the public
    projection discloses, and the shared fixture does not set it.
    """
    passport = build_complete_passport(identity)
    nameplate = passport.typed_aspect(Nameplate)
    assert nameplate is not None
    passport = passport.with_updates(
        aspects=(nameplate.with_field("brand", "Secured contract test"),)
    )
    wire: dict[str, Any] = json.loads(Dpp4FunJsonCodec().to_json(passport))
    wire["economicOperatorId"] = "urn:example:operator:cir4fun"
    return wire


def _status_of(call: Any) -> int:
    try:
        call()
    except DppApiClientError as exc:
        return exc.http_status
    except DppHttpClientError as exc:
        return exc.status_code
    raise AssertionError("the request was expected to be denied, but succeeded")


def test_anonymous_read_returns_only_the_public_projection(
    caller: tuple[DppRepoClient, _Bearer],
) -> None:
    # Only meaningful against a secured stack, which the module marker guarantees: a
    # demo-open repository answers the same read with the whole passport, correctly.
    repository, _ = caller

    disclosure = repository.read_public_disclosure(SEEDED_DPP_ID)

    assert set(disclosure) == {"disclosureVersion", "data"}
    assert disclosure["disclosureVersion"] == "1"
    data = disclosure["data"]
    assert set(data) == {"nameplate"}
    assert set(data["nameplate"]) == {"brand"}
    serialized = json.dumps(disclosure, sort_keys=True).casefold()
    assert "economicoperatorid" not in serialized
    assert "serialnumber" not in serialized


def test_an_invalid_token_is_rejected(
    caller: tuple[DppRepoClient, _Bearer], tokens: dict[str, str]
) -> None:
    repository, bearer = caller
    bearer.token = "invalid"  # noqa: S105  # a deliberately malformed bearer token

    assert _status_of(lambda: repository.read_dpp_by_id(SEEDED_DPP_ID)) == 401


def test_another_organizations_passport_is_concealed(
    caller: tuple[DppRepoClient, _Bearer], tokens: dict[str, str]
) -> None:
    repository, bearer = caller
    bearer.token = tokens["foreign-reader"]

    assert _status_of(lambda: repository.read_dpp_by_id(SEEDED_DPP_ID)) == 404


@pytest.mark.parametrize("representation", [DppRepresentation.COMPRESSED, DppRepresentation.FULL])
def test_a_granted_reader_sees_the_passport(
    caller: tuple[DppRepoClient, _Bearer],
    tokens: dict[str, str],
    representation: DppRepresentation,
) -> None:
    repository, bearer = caller
    bearer.token = tokens["dpp-reader"]

    payload = repository.read_dpp_by_id(SEEDED_DPP_ID, representation).payload

    assert isinstance(payload, dict)
    assert payload["digitalProductPassportId"] == SEEDED_DPP_ID
    assert "economicOperatorId" in payload
    expected = {"billOfMaterials", "nameplate", "characteristics"}
    if representation is DppRepresentation.FULL:
        present = {
            element.get("elementId") for element in payload["elements"] if isinstance(element, dict)
        }
        assert expected <= present
    else:
        assert all(isinstance(payload.get(aspect), dict) for aspect in expected)


def test_an_editor_creates_and_updates_within_its_grant(
    caller: tuple[DppRepoClient, _Bearer], tokens: dict[str, str], identity: DemoIdentity
) -> None:
    repository, bearer = caller
    bearer.token = tokens["dpp-editor"]
    wire = _owned_passport(identity)

    created = repository.create_dpp(wire, DppRepresentation.FULL)
    dpp_id = created.digital_product_passport_id
    assert isinstance(dpp_id, str) and dpp_id.strip()

    try:
        aspect_index = next(
            index
            for index, element in enumerate(wire["elements"])
            if element["elementId"] == "nameplate"
        )
        leaves = wire["elements"][aspect_index]["elements"]
        leaf_index = next(
            index for index, element in enumerate(leaves) if element["elementId"] == "brand"
        )
        path = f"$.elements[{aspect_index}].elements[{leaf_index}]"

        repository.update_data_element(
            dpp_id,
            path,
            {**leaves[leaf_index], "value": "Secured contract test"},
            DppRepresentation.FULL,
        )

        reread = repository.read_data_element(dpp_id, path, DppRepresentation.FULL).payload
        assert isinstance(reread, dict)
        assert reread.get("value") == "Secured contract test"
    finally:
        repository.delete_dpp_by_id(dpp_id)


def test_a_reader_may_not_rewrite_or_delete_a_passport(
    caller: tuple[DppRepoClient, _Bearer], tokens: dict[str, str], identity: DemoIdentity
) -> None:
    repository, bearer = caller
    bearer.token = tokens["dpp-editor"]
    wire = _owned_passport(identity)
    dpp_id = repository.create_dpp(wire, DppRepresentation.FULL).digital_product_passport_id
    assert isinstance(dpp_id, str)

    try:
        bearer.token = tokens["dpp-reader"]
        assert _status_of(lambda: repository.update_dpp_by_id(dpp_id, {})) == 403
        assert _status_of(lambda: repository.delete_dpp_by_id(dpp_id)) == 403
    finally:
        bearer.token = tokens["dpp-editor"]
        repository.delete_dpp_by_id(dpp_id)
