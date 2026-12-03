"""Opt-in caller-authenticated journey for the Java ``secure-demo`` stack."""

from __future__ import annotations

import json
import time
from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from dpp_sdk.clients import (
    DppApiClientError,
    DppHttpClientError,
    DppRepoClient,
    DppRepresentation,
)
from dpp_sdk.dpp4fun import Dpp4FunJsonCodec, Nameplate

from .fixtures import DemoIdentity, build_complete_fixture

_DEFAULT_REPOSITORY_URL = "http://127.0.0.1:8080"
_DEFAULT_TOKEN_URL = "http://127.0.0.1:8180/realms/cir4fun/protocol/openid-connect/token"
_DEFAULT_SEEDED_DPP_ID = "49192c87-20c8-4b6f-88de-48b56ca4c211"
_BRAND_PATH = "$.elements[{aspect}].elements[{leaf}]"


class SecurityDemoError(RuntimeError):
    """Safe-to-display failure without request bodies, tokens, or credentials."""


@dataclass(frozen=True)
class SecurityDemoConfig:
    """Local secure-demo endpoints and disposable Keycloak client secrets."""

    repository_url: str
    token_url: str
    seeded_dpp_id: str
    reader_secret: str = field(repr=False)
    editor_secret: str = field(repr=False)
    foreign_reader_secret: str = field(repr=False)

    def __post_init__(self) -> None:
        for endpoint in (self.repository_url, self.token_url):
            _require_loopback_url(endpoint)
        if not self.seeded_dpp_id.strip():
            raise SecurityDemoError("secure-demo requires a seeded DPP ID")
        if not all(
            secret.strip()
            for secret in (self.reader_secret, self.editor_secret, self.foreign_reader_secret)
        ):
            raise SecurityDemoError("secure-demo requires all three disposable client secrets")

    @classmethod
    def from_environment(cls, env_file: Path | None = None) -> SecurityDemoConfig:
        import os

        from .config import _parse_env_file

        try:
            values = _parse_env_file(env_file) if env_file is not None else {}
        except ValueError as exc:
            raise SecurityDemoError("security demo environment file could not be read") from exc

        def configured(name: str, default: str = "") -> str:
            return os.environ.get(name, values.get(name, default)).strip()

        return cls(
            repository_url=configured("DPP_SECURITY_REPO_URL", _DEFAULT_REPOSITORY_URL),
            token_url=configured("DPP_SECURITY_TOKEN_URL", _DEFAULT_TOKEN_URL),
            seeded_dpp_id=configured("DPP_SECURITY_SEEDED_DPP_ID", _DEFAULT_SEEDED_DPP_ID),
            reader_secret=configured("DPP_DEMO_READER_SECRET"),
            editor_secret=configured("DPP_DEMO_EDITOR_SECRET"),
            foreign_reader_secret=configured("DPP_DEMO_FOREIGN_SECRET"),
        )


@dataclass(frozen=True)
class SecurityDemoResult:
    """Token-free summary of successful assertions."""

    steps: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return len(self.steps) == 11


def run_security_demo(
    config: SecurityDemoConfig,
    *,
    api_transport: httpx.BaseTransport | None = None,
    token_transport: httpx.BaseTransport | None = None,
) -> SecurityDemoResult:
    """Exercise the Java secure-demo routes without altering normal demo modes."""

    steps: list[str] = []
    try:
        with (
            httpx.Client(transport=api_transport, follow_redirects=False) as api_http,
            httpx.Client(transport=token_transport, follow_redirects=False) as token_http,
        ):
            public = api_http.get(
                f"{config.repository_url}/demo/views/dpps/{config.seeded_dpp_id}",
                headers={"Accept": "application/json"},
            )
            _require(public.status_code == 200, "public disclosure returned an unexpected status")
            _check_public_disclosure(public.json())
            steps.append("public-disclosure")

            api = DppRepoClient(config.repository_url, client=api_http)
            bearer = _MutableBearer(None)
            api_http.auth = bearer
            _expect_denial("required-mode", 401, lambda: api.read_dpp_by_id(config.seeded_dpp_id))
            steps.append("required-mode-proof")
            _expect_denial("missing-token", 401, lambda: api.read_dpp_by_id(config.seeded_dpp_id))
            steps.append("missing-token-denied")

            bearer.token = "invalid"
            _expect_denial("invalid-token", 401, lambda: api.read_dpp_by_id(config.seeded_dpp_id))
            steps.append("invalid-token-denied")

            reader = _access_token(token_http, config, "dpp-reader", config.reader_secret)
            editor = _access_token(token_http, config, "dpp-editor", config.editor_secret)
            foreign = _access_token(
                token_http, config, "foreign-reader", config.foreign_reader_secret
            )

            bearer.token = foreign
            _expect_denial(
                "cross-organization", 404, lambda: api.read_dpp_by_id(config.seeded_dpp_id)
            )
            steps.append("cross-organization-denied")

            bearer.token = reader
            compressed = api.read_dpp_by_id(config.seeded_dpp_id, DppRepresentation.COMPRESSED)
            _check_complete_dpp(compressed.payload, config.seeded_dpp_id, "compressed")
            steps.append("compressed-read")
            full = api.read_dpp_by_id(config.seeded_dpp_id, DppRepresentation.FULL)
            _check_complete_dpp(full.payload, config.seeded_dpp_id, "full")
            steps.append("full-read")

            payload, brand_path, brand_element = _new_create_payload()
            bearer.token = editor
            created = api.create_dpp(payload, DppRepresentation.FULL)
            created_id = created.digital_product_passport_id
            if not isinstance(created_id, str) or not created_id.strip():
                raise SecurityDemoError("authorized create returned no DPP ID")
            steps.append("create")
            brand_element["value"] = "Secure Python Demo Updated"
            api.update_data_element(
                created_id,
                brand_path,
                brand_element,
                DppRepresentation.FULL,
            )
            steps.append("targeted-update")

            bearer.token = reader
            _expect_denial(
                "whole-patch",
                403,
                lambda: api.update_dpp_by_id(created_id, {}),
            )
            steps.append("whole-patch-denied")
            _expect_denial(
                "delete",
                403,
                lambda: api.delete_dpp_by_id(created_id),
            )
            steps.append("delete-denied")
            api.close()
    except SecurityDemoError:
        raise
    except Exception as exc:
        raise SecurityDemoError(
            "secure-demo journey failed; sensitive values were suppressed"
        ) from exc
    return SecurityDemoResult(tuple(steps))


def _require_loopback_url(value: str) -> None:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
        loopback = host == "localhost" or (host is not None and ip_address(host).is_loopback)
    except ValueError as exc:
        raise SecurityDemoError("secure-demo endpoint must be a valid loopback HTTP URL") from exc
    if (
        parsed.scheme != "http"
        or not loopback
        or port is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or "?" in value
        or "#" in value
    ):
        raise SecurityDemoError("secure-demo endpoints must use loopback HTTP URLs")


def _check_public_disclosure(payload: Any) -> None:
    if (
        not isinstance(payload, dict)
        or set(payload) != {"disclosureVersion", "data"}
        or payload.get("disclosureVersion") != "1"
    ):
        raise SecurityDemoError("public disclosure did not match the approved response envelope")
    data = payload.get("data")
    if (
        not isinstance(data, dict)
        or set(data) != {"nameplate"}
        or not isinstance(data.get("nameplate"), dict)
        or set(data["nameplate"]) != {"brand"}
    ):
        raise SecurityDemoError("public disclosure did not contain the approved brand field")
    if not isinstance(data["nameplate"].get("brand"), str):
        raise SecurityDemoError("public disclosure did not contain the approved brand field")
    serialized = json.dumps(payload, sort_keys=True).casefold()
    if any(field in serialized for field in ("economicoperatorid", "serialnumber")):
        raise SecurityDemoError("public disclosure included a confidential field")


def _expect_denial(label: str, expected: int, operation: Any) -> None:
    try:
        operation()
    except DppHttpClientError as exc:
        actual = exc.status_code
    except DppApiClientError as exc:
        actual = exc.http_status
    else:
        raise SecurityDemoError(f"{label} was not denied")
    if actual != expected:
        raise SecurityDemoError(f"{label} returned HTTP {actual}, expected {expected}")


def _check_complete_dpp(payload: Any, dpp_id: str, representation: str) -> None:
    if not isinstance(payload, dict):
        raise SecurityDemoError(f"{representation} read did not return a canonical DPP object")
    expected_aspects = {"billOfMaterials", "nameplate", "characteristics"}
    if representation == "full":
        elements = payload.get("elements")
        actual_aspects = (
            {item.get("elementId") for item in elements if isinstance(item, dict)}
            if isinstance(elements, list)
            else set()
        )
        has_complete_shape = expected_aspects.issubset(actual_aspects)
    else:
        has_complete_shape = all(
            isinstance(payload.get(aspect), dict)
            for aspect in expected_aspects
        )
    if (
        payload.get("digitalProductPassportId") != dpp_id
        or "economicOperatorId" not in payload
        or not has_complete_shape
    ):
        raise SecurityDemoError(f"{representation} read did not return the complete canonical DPP")


def _access_token(
    http: httpx.Client, config: SecurityDemoConfig, client_id: str, secret: str
) -> str:
    try:
        response = http.post(
            config.token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": secret,
            },
            headers={"Accept": "application/json"},
        )
        if response.status_code != 200:
            raise SecurityDemoError("local identity provider rejected demo credentials")
        payload = response.json()
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token.strip():
            raise SecurityDemoError("local identity provider returned no access token")
        return token
    except SecurityDemoError:
        raise
    except Exception as exc:
        raise SecurityDemoError("local identity provider could not issue a demo token") from exc


def _new_create_payload() -> tuple[dict[str, Any], str, dict[str, Any]]:
    run_id = uuid4()
    identity = DemoIdentity.from_run_id(run_id)
    dpp = build_complete_fixture(identity)
    checksum_body = f"{time.time_ns() % 10**13:013d}"
    checksum = sum(
        int(digit) * (3 if index % 2 == 0 else 1)
        for index, digit in enumerate(reversed(checksum_body))
    )
    product_id = checksum_body + str((10 - checksum % 10) % 10)
    header = dpp.header.with_updates(
        digital_product_passport_id=str(run_id),
        unique_product_identifier=product_id,
        economic_operator_id="urn:example:operator:cir4fun",
        last_updated=datetime.now(UTC),
    )
    nameplate = dpp.typed_aspect(Nameplate)
    if nameplate is None:
        raise SecurityDemoError("create fixture has no Nameplate")
    dpp = dpp.with_updates(
        header=header,
        aspects=(nameplate.with_field("gtinCode", product_id).with_field("brand", "Cir4Fun"),),
    )
    payload = json.loads(Dpp4FunJsonCodec().to_expanded_json(dpp))
    aspects = payload["elements"]
    aspect_index = next(i for i, item in enumerate(aspects) if item["elementId"] == "nameplate")
    leaves = aspects[aspect_index]["elements"]
    brand_index = next(i for i, item in enumerate(leaves) if item["elementId"] == "brand")
    brand = json.loads(json.dumps(leaves[brand_index]))
    return payload, _BRAND_PATH.format(aspect=aspect_index, leaf=brand_index), brand


class _MutableBearer(httpx.Auth):
    def __init__(self, token: str | None) -> None:
        self.token = token

    def auth_flow(
        self, request: httpx.Request
    ) -> Generator[httpx.Request, httpx.Response, None]:
        if self.token is not None:
            request.headers["Authorization"] = f"Bearer {self.token}"
        yield request


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SecurityDemoError(message)
