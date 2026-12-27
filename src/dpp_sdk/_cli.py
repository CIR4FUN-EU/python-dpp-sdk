"""Inspect this SDK's surface without reading its source or any documentation.

Everything here answers from the installed package, so it works offline, in a container,
and fast enough to be called repeatedly by a tool or an agent. ``--json`` makes every
command machine-readable.

    python -m dpp_sdk clients              # every client method, its route, its result
    python -m dpp_sdk aspects              # the DPP4Fun aspects and variants
    python -m dpp_sdk fields nameplate     # the keywords one aspect's create() takes
    python -m dpp_sdk errors               # the exceptions and when each is raised
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from typing import Any

KINDS = {
    "DataElementCollection": "collection",
    "SingleValuedDataElement": "single value",
    "MultiValuedDataElement": "list",
    "MultiLanguageDataElement": "multi-language text",
}

# method, signature, HTTP operation, result. A test asserts this covers every public
# client method, so it cannot drift away from the code.
REPOSITORY_SURFACE: tuple[tuple[str, str, str, str], ...] = (
    (
        "create_dpp",
        "(dpp, representation=COMPRESSED)",
        "POST /v1/dpps",
        "CreateDppResponse",
    ),
    (
        "read_dpp_by_id",
        "(dpp_id, representation=COMPRESSED, *, include_authorization=True)",
        "GET /v1/dpps/{dpp_id}",
        "DppApiResponse",
    ),
    (
        "read_public_disclosure",
        "(dpp_id)",
        "GET /v1/dpps/{dpp_id}, always anonymous",
        "dict (the unwrapped payload)",
    ),
    (
        "read_dpp_by_product_id",
        "(product_id, representation=COMPRESSED)",
        "GET /v1/dppsByProductId/{product_id}",
        "DppApiResponse",
    ),
    (
        "read_dpp_version_by_id_and_date",
        "(dpp_id, date, representation=COMPRESSED)",
        "GET /v1/dppsByIdAndDate/{dpp_id}?date=...",
        "DppApiResponse",
    ),
    (
        "read_dpp_ids_by_product_ids",
        "(product_ids, limit=None, cursor=None)",
        "POST /v1/dppsByProductIds",
        "ReadDppIdsResponse",
    ),
    (
        "read_dpp_list",
        "()",
        "GET /internal/dpps (secured mode checks LIST)",
        "DppApiResponse",
    ),
    (
        "read_dpp_events",
        "(dpp_id)",
        "GET /internal/dpps/{dpp_id}/events (secured mode checks EVENTS_READ)",
        "DppApiResponse",
    ),
    (
        "update_dpp_by_id",
        "(dpp_id, partial_dpp, representation=COMPRESSED)",
        "PATCH /v1/dpps/{dpp_id}",
        "DppApiResponse",
    ),
    (
        "delete_dpp_by_id",
        "(dpp_id)",
        "DELETE /v1/dpps/{dpp_id}",
        "DeleteDppResponse",
    ),
    (
        "read_data_element",
        "(dpp_id, element_id_path, representation=COMPRESSED)",
        "GET /v1/dpps/{dpp_id}/elements/{element_id_path}",
        "DppApiResponse",
    ),
    (
        "update_data_element",
        "(dpp_id, element_id_path, data_element, representation=COMPRESSED)",
        "PATCH /v1/dpps/{dpp_id}/elements/{element_id_path}",
        "DppApiResponse",
    ),
)

REGISTRY_SURFACE: tuple[tuple[str, str, str, str], ...] = (
    (
        "post_new_dpp_to_registry",
        "(request)",
        "POST /v1/registerDPP",
        "RegisterDppResponse",
    ),
    (
        "read_dpp_list",
        "()",
        "GET /internal/dpps",
        "list[str]",
    ),
    (
        "read_dpp_by_registry_id",
        "(registry_id)",
        "GET /internal/dpps/{registry_id}",
        "RegistryRecord | None (None on 404)",
    ),
    (
        "read_dpp_by_dpp_id",
        "(dpp_id)",
        "GET /internal/dpps/by-dpp-id/{dpp_id}",
        "RegistryRecord | None (None on 404)",
    ),
)

ERRORS: tuple[tuple[str, str], ...] = (
    ("DppClientError", "Base class for every client failure."),
    ("DppNetworkClientError", "The request never completed: timeout or transport failure."),
    ("DppHttpClientError", "A non-success HTTP status whose body is not an API envelope."),
    ("DppApiClientError", "An API envelope reporting an error statusCode; carries http_status."),
    ("DppMappingClientError", "A response that could not be mapped, or a missing payload field."),
)


def _profile() -> Any:
    from .dpp4fun.profile import DPP4FUN_PROFILE

    return DPP4FUN_PROFILE


def _aspects() -> list[dict[str, Any]]:
    profile = _profile()
    return [
        {
            "aspect": element_id,
            "fields": len([d for d in profile.definitions if d.path.startswith(f"{element_id}.")]),
        }
        for element_id in profile.root_element_ids
    ]


def _fields(aspect: str) -> list[dict[str, Any]]:
    profile = _profile()
    prefix = f"{aspect}."
    found = [
        {
            "field": definition.path[len(prefix) :],
            "kind": KINDS.get(definition.object_type, definition.object_type),
            "datatype": definition.value_data_type,
            "unit": definition.unit_dimension,
            "variants": list(definition.applies_to),
        }
        for definition in profile.definitions
        if definition.path.startswith(prefix)
    ]
    if not found:
        raise KeyError(aspect)
    return found


def _print_table(rows: Sequence[Sequence[str]], headers: Sequence[str]) -> None:
    widths = [
        max(len(str(headers[column])), *(len(str(row[column])) for row in rows))
        if rows
        else len(str(headers[column]))
        for column in range(len(headers))
    ]
    print("  ".join(str(headers[i]).ljust(widths[i]) for i in range(len(headers))).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        print("  ".join(str(row[i]).ljust(widths[i]) for i in range(len(headers))).rstrip())


def _emit(payload: Any, as_json: bool, render: Any) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=False))
    else:
        render(payload)
    return 0


def main(arguments: Sequence[str]) -> int:
    argv = list(arguments)
    as_json = "--json" in argv
    argv = [item for item in argv if item != "--json"]
    command = argv[0] if argv else "help"

    if command in {"help", "-h", "--help"}:
        print(__doc__.strip())
        return 0

    if command == "clients":
        payload: Any = {
            "DppRepoClient": [
                {"method": m, "signature": s, "http": h, "returns": r}
                for m, s, h, r in REPOSITORY_SURFACE
            ],
            "DppRegistryClient": [
                {"method": m, "signature": s, "http": h, "returns": r}
                for m, s, h, r in REGISTRY_SURFACE
            ],
        }

        def render(data: dict[str, list[dict[str, str]]]) -> None:
            for client, methods in data.items():
                print(f"\n{client}")
                _print_table(
                    [(m["method"] + m["signature"], m["http"], m["returns"]) for m in methods],
                    ("method", "http", "returns"),
                )

        return _emit(payload, as_json, render)

    if command == "errors":
        payload = [{"error": name, "raised_when": text} for name, text in ERRORS]
        return _emit(
            payload,
            as_json,
            lambda data: _print_table(
                [(row["error"], row["raised_when"]) for row in data], ("error", "raised when")
            ),
        )

    if command == "aspects":
        payload = _aspects()
        return _emit(
            payload,
            as_json,
            lambda data: _print_table(
                [(row["aspect"], str(row["fields"])) for row in data], ("aspect", "fields")
            ),
        )

    if command == "fields":
        if len(argv) < 2:
            print("fields needs an aspect; run `aspects` to list them", file=sys.stderr)
            return 2
        try:
            payload = _fields(argv[1])
        except KeyError:
            print(f"unknown aspect {argv[1]!r}; run `aspects` to list them", file=sys.stderr)
            return 2
        return _emit(
            payload,
            as_json,
            lambda data: _print_table(
                [
                    (
                        row["field"],
                        row["kind"],
                        row["datatype"] or "",
                        row["unit"] or "",
                        ",".join(row["variants"]),
                    )
                    for row in data
                ],
                ("field", "kind", "datatype", "unit", "variants"),
            ),
        )

    print(f"unknown command {command!r}; run `python -m dpp_sdk help`", file=sys.stderr)
    return 2
