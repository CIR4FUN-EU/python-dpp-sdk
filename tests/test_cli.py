"""The surface inspector must describe the code, not a snapshot of it."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from dpp_sdk import _cli
from dpp_sdk.clients import DppRegistryClient, DppRepoClient

ROOT = Path(__file__).resolve().parents[1]


def _public_methods(client: type) -> set[str]:
    reserved = {"close"}
    return {
        name
        for name in vars(client)
        if not name.startswith("_") and callable(getattr(client, name)) and name not in reserved
    }


@pytest.mark.parametrize(
    ("client", "surface"),
    [
        (DppRepoClient, _cli.REPOSITORY_SURFACE),
        (DppRegistryClient, _cli.REGISTRY_SURFACE),
    ],
)
def test_every_public_client_method_is_described(client: type, surface: tuple) -> None:
    described = {row[0] for row in surface}

    assert _public_methods(client) == described, (
        f"{client.__name__}: dpp_sdk/_cli.py and the client disagree about the public surface"
    )


def test_described_routes_name_a_method_and_a_path() -> None:
    for surface in (_cli.REPOSITORY_SURFACE, _cli.REGISTRY_SURFACE):
        for method, signature, http, returns in surface:
            assert signature.startswith("(") and signature.endswith(")"), method
            verb, _, path = http.partition(" ")
            assert verb in {"GET", "POST", "PATCH", "DELETE"}, http
            assert path.startswith("/v1/") or path.startswith("/internal/"), http
            assert returns


def test_described_errors_are_the_exported_ones() -> None:
    from dpp_sdk import clients

    described = {name for name, _ in _cli.ERRORS}
    exported = {name for name in clients.__all__ if name.endswith("Error")}

    assert described == exported


def _run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "dpp_sdk", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_each_command_answers_as_json_without_a_service_or_network() -> None:
    for arguments in (("clients",), ("errors",), ("aspects",), ("fields", "nameplate")):
        result = _run(*arguments, "--json")

        assert result.returncode == 0, result.stderr
        payload = json.loads(result.stdout)
        assert payload


def test_fields_reports_what_the_typed_aspect_accepts() -> None:
    payload = json.loads(_run("fields", "nameplate", "--json").stdout)

    names = {row["field"] for row in payload}
    assert {"gtinCode", "manufacturerName", "brand"} <= names


def test_an_unknown_aspect_and_a_missing_argument_are_usage_errors() -> None:
    assert _run("fields").returncode == 2
    assert _run("fields", "nonexistent").returncode == 2
    assert _run("nonsense").returncode == 2


def test_help_is_the_default_and_succeeds() -> None:
    result = _run()

    assert result.returncode == 0
    assert "python -m dpp_sdk clients" in result.stdout
