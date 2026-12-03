"""Contract checks for the opt-in Python client against the Java secure-demo API."""

from __future__ import annotations

import json
from urllib.parse import parse_qs

import httpx
import pytest

from dpp_mock_services_demo.__main__ import main
from dpp_mock_services_demo.security_demo import (
    SecurityDemoConfig,
    SecurityDemoError,
    run_security_demo,
)


def test_security_journey_uses_java_routes_and_never_leaks_tokens() -> None:
    api_requests: list[httpx.Request] = []
    token_requests: list[httpx.Request] = []

    def token_handler(request: httpx.Request) -> httpx.Response:
        token_requests.append(request)
        form = parse_qs(request.content.decode())
        assert form["grant_type"] == ["client_credentials"]
        assert form["client_secret"] == [f"secret-{form['client_id'][0]}"]
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"access_token": f"token-{form['client_id'][0]}"})

    def api_handler(request: httpx.Request) -> httpx.Response:
        api_requests.append(request)
        path = request.url.path
        token = request.headers.get("authorization", "")
        if path == "/demo/views/dpps/seeded-dpp":
            return httpx.Response(
                200,
                json={"disclosureVersion": "1", "data": {"nameplate": {"brand": "Cir4Fun"}}},
            )
        if path == "/v1/dpps/seeded-dpp":
            if token == "Bearer token-foreign-reader":
                return httpx.Response(
                    404,
                    json={"statusCode": "ClientErrorResourceNotFound", "message": []},
                )
            if token not in {"Bearer token-dpp-reader", "Bearer token-dpp-editor"}:
                return httpx.Response(401)
            representation = request.url.params.get("representation", "compressed")
            complete_payload = (
                {
                    "digitalProductPassportId": "seeded-dpp",
                    "economicOperatorId": "urn:example:operator:cir4fun",
                    "elements": [
                        {"elementId": "billOfMaterials"},
                        {"elementId": "nameplate"},
                        {"elementId": "characteristics"},
                    ],
                }
                if representation == "full"
                else {
                    "digitalProductPassportId": "seeded-dpp",
                    "economicOperatorId": "urn:example:operator:cir4fun",
                    "billOfMaterials": {},
                    "nameplate": {},
                    "characteristics": {},
                }
            )
            return httpx.Response(
                200,
                json={
                    "statusCode": "Success",
                    "payload": complete_payload,
                    "message": [],
                },
            )
        if request.method == "POST" and path == "/v1/dpps":
            created = json.loads(request.content)
            assert created["economicOperatorId"] == "urn:example:operator:cir4fun"
            assert any(e["elementId"] == "nameplate" for e in created["elements"])
            return httpx.Response(
                201,
                json={
                    "statusCode": "SuccessCreated",
                    "payload": {"digitalProductPassportId": "created-dpp"},
                    "message": [],
                },
            )
        if request.method == "PATCH" and "/elements/" in path:
            leaf = json.loads(request.content)
            assert leaf["elementId"] == "brand"
            assert leaf["value"] == "Secure Python Demo Updated"
            return httpx.Response(
                200,
                json={"statusCode": "Success", "payload": leaf, "message": []},
            )
        if path == "/v1/dpps/created-dpp" and request.method in {"PATCH", "DELETE"}:
            assert token == "Bearer token-dpp-reader"
            return httpx.Response(403)
        raise AssertionError(f"unexpected Java API request: {request.method} {request.url}")

    config = SecurityDemoConfig(
        repository_url="http://127.0.0.1:8080",
        token_url="http://127.0.0.1:8180/realms/cir4fun/protocol/openid-connect/token",
        seeded_dpp_id="seeded-dpp",
        reader_secret="secret-dpp-reader",
        editor_secret="secret-dpp-editor",
        foreign_reader_secret="secret-foreign-reader",
    )
    assert "secret-dpp-reader" not in repr(config)
    assert "secret-dpp-editor" not in repr(config)
    assert "secret-foreign-reader" not in repr(config)
    result = run_security_demo(
        config,
        api_transport=httpx.MockTransport(api_handler),
        token_transport=httpx.MockTransport(token_handler),
    )

    assert result.passed
    assert len(token_requests) == 3
    assert [request.method for request in api_requests] == [
        "GET",  # public disclosure
        "GET",  # required-mode proof, no token
        "GET",  # missing token
        "GET",  # invalid token
        "GET",  # foreign organization
        "GET",  # compressed read
        "GET",  # full read
        "POST",  # create
        "PATCH",  # exact leaf
        "PATCH",  # forbidden whole document
        "DELETE",  # forbidden delete
    ]
    assert str(api_requests[0].url) == (
        "http://127.0.0.1:8080/demo/views/dpps/seeded-dpp"
    )
    assert api_requests[0].headers.get("authorization") is None
    assert api_requests[1].headers.get("authorization") is None
    assert api_requests[2].headers.get("authorization") is None
    assert api_requests[3].headers["authorization"] == "Bearer invalid"
    assert str(api_requests[5].url) == "http://127.0.0.1:8080/v1/dpps/seeded-dpp"
    assert str(api_requests[6].url) == (
        "http://127.0.0.1:8080/v1/dpps/seeded-dpp?representation=full"
    )
    assert api_requests[8].url.raw_path.decode() == (
        "/v1/dpps/created-dpp/elements/%24.elements%5B5%5D.elements%5B3%5D"
        "?representation=full"
    )
    assert api_requests[9].headers["authorization"] == "Bearer token-dpp-reader"
    assert api_requests[10].headers["authorization"] == "Bearer token-dpp-reader"
    output = repr(result)
    for token in ("token-dpp-reader", "token-dpp-editor", "token-foreign-reader"):
        assert token not in output
    assert result.steps == (
        "public-disclosure",
        "required-mode-proof",
        "missing-token-denied",
        "invalid-token-denied",
        "cross-organization-denied",
        "compressed-read",
        "full-read",
        "create",
        "targeted-update",
        "whole-patch-denied",
        "delete-denied",
    )


def test_security_demo_refuses_non_loopback_targets() -> None:
    with pytest.raises(SecurityDemoError, match="loopback"):
        SecurityDemoConfig(
            repository_url="https://repo.example",
            token_url="http://127.0.0.1:8180/token",
            seeded_dpp_id="seeded-dpp",
            reader_secret="reader",
            editor_secret="editor",
            foreign_reader_secret="foreign",
        )


def test_unsecured_target_fails_closed_without_token_workaround() -> None:
    api_requests: list[httpx.Request] = []

    def api_handler(request: httpx.Request) -> httpx.Response:
        api_requests.append(request)
        if request.url.path.startswith("/demo/views/"):
            return httpx.Response(
                200,
                json={"disclosureVersion": "1", "data": {"nameplate": {"brand": "Cir4Fun"}}},
            )
        # A demo-open server returning a complete DPP anonymously is rejected.
        return httpx.Response(
            200,
            json={"statusCode": "Success", "payload": {}, "message": []},
        )

    config = SecurityDemoConfig(
        repository_url="http://127.0.0.1:8080",
        token_url="http://127.0.0.1:8180/token",
        seeded_dpp_id="seeded-dpp",
        reader_secret="reader",
        editor_secret="editor",
        foreign_reader_secret="foreign",
    )
    with pytest.raises(SecurityDemoError, match="required-mode"):
        run_security_demo(config, api_transport=httpx.MockTransport(api_handler))
    assert len(api_requests) == 2
    assert all("authorization" not in request.headers for request in api_requests)


def test_security_mode_never_writes_a_report(tmp_path, capsys) -> None:
    report = tmp_path / "security-report.json"
    assert main(["security", "--report-file", str(report)]) == 2
    assert not report.exists()
    assert "does not write reports" in capsys.readouterr().err


def test_token_redirect_is_not_followed_or_used_as_an_auth_fallback() -> None:
    api_requests: list[httpx.Request] = []
    token_requests: list[httpx.Request] = []

    def api_handler(request: httpx.Request) -> httpx.Response:
        api_requests.append(request)
        if request.url.path.startswith("/demo/views/"):
            return httpx.Response(
                200,
                json={"disclosureVersion": "1", "data": {"nameplate": {"brand": "Cir4Fun"}}},
            )
        return httpx.Response(401)

    def token_handler(request: httpx.Request) -> httpx.Response:
        token_requests.append(request)
        assert "authorization" not in request.headers
        return httpx.Response(302, headers={"Location": "https://other.example/token"})

    config = SecurityDemoConfig(
        repository_url="http://127.0.0.1:8080",
        token_url="http://127.0.0.1:8180/token",
        seeded_dpp_id="seeded-dpp",
        reader_secret="reader",
        editor_secret="editor",
        foreign_reader_secret="foreign",
    )
    with pytest.raises(SecurityDemoError, match="identity provider"):
        run_security_demo(
            config,
            api_transport=httpx.MockTransport(api_handler),
            token_transport=httpx.MockTransport(token_handler),
        )
    assert len(token_requests) == 1
    assert len(api_requests) == 4
    assert all("authorization" not in request.headers for request in api_requests[:3])
    assert api_requests[3].headers["authorization"] == "Bearer invalid"
