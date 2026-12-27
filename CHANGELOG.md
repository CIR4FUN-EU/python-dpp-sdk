# Changelog

All notable changes to `dpp-sdk` are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed (breaking for client consumers)

- `DppRegistryClient.read_dpp_by_registry_id()` and `read_dpp_by_dpp_id()` return a typed
  `RegistryRecord` or `None` when the registry answers HTTP 404, and `read_dpp_list()` returns
  `list[str]`. All three returned `DppApiResponse` before. This follows the Java client's typed
  registry lookups; the JSON is unchanged.

### Removed

- Removed the `dpp-sdk-mock-services-demo` example package. Its live contract scenarios are now
  plain pytest under `tests/integration/`, covering the repository routes, the registry's
  registration and typed lookups, and EN 18239 field-level authorization; the service definition
  moved to `deploy/compose.yaml`. Replace `python -m dpp_mock_services_demo …` with
  `python scripts/integration_test.py`, which starts the services from the images the Java SDK
  publishes, runs the suites and stops them again. `examples/consumer_lifecycle.py` is unchanged.
- Removed the `docs/` tree: the model guide, clients guide, extending guide, standards page, the
  generated DPP4Fun field reference with its generator, the architecture diagrams with their render
  script, and the three module READMEs. The passport model, the standards scope and the services
  are documented in the [Java SDK](https://github.com/CIR4FUN-EU/java-dpp-sdk), which the README
  now links to; `python -m dpp_sdk` answers what the generated reference answered. The source
  distribution no longer ships a `docs/` directory.

### Added

- `DppLifecycleEventRecord` and `DppLifecycleEventType` in `dpp_sdk.core`, mirroring where the
  Java SDK keeps them. `DppRepoClient.read_dpp_events()` still returns the API envelope, like its
  Java counterpart; `DppLifecycleEventRecord.from_payload(response.payload)` decodes it into typed
  records with `event_id`, `dpp_id`, `version_no`, `operation_id`, `event_type`, `occurred_at` and
  `data`. `version_no` and `operation_id` are populated by the PostgreSQL backends and empty for
  the in-memory one.
- `python -m dpp_sdk` inspects the installed package, offline and with `--json` for tools and
  agents: `clients` lists every client method with its route and result, `errors` the exception
  classes and when each is raised, `aspects` the DPP4Fun aspects, and `fields <aspect>` the
  keywords a typed builder accepts. A test asserts that the described client surface equals the
  clients' actual public methods, so the two cannot drift.
- `python scripts/integration_test.py` runs the live suites against the published Java SDK images,
  `--secured` adds the authorization contract with a local identity provider, and `--all` runs
  both. The secured run fetches the Java SDK's own deployment files rather than keeping copies
  here, and `deploy/compose.yaml` tracks the `latest` published tag.
- `RegistryRecord` in `dpp_sdk.clients`: one registry entry with `registry_identifier`,
  `dpp_identifier`, `product_identifier`, `operator_identifier`, `repo_url`, `registered_at` and
  `last_updated_at`.
- `python scripts/verify.py` runs every check tier in one command (format, lint, strict types,
  unit tests, secret scan) and is what CI runs; a test fails if CI gains a check that bypasses it.
- `python scripts/probe.py guardrail-probes.json` proves each lint rule still rejects a real
  violation in every file group, and that the per-directory exemptions lift only their own rules.
- A gitleaks secret scan over the whole working tree, pinned to the same image as the Java SDK,
  as a `verify.py` tier that skips without Docker locally and fails the build on CI.
- `scripts/check_test_shrink.py` fails a pull request whose test files lose lines while no shipped
  source changes, unless the body carries a `Test-Reduction:` explanation.
- Warnings now fail the test suite (`filterwarnings = ["error"]`), and CI builds every branch
  push rather than two named branches.
- Ruff now also enforces `T20`, `RUF`, `S`, `ASYNC`, `C4`, `PTH` and a `TID251` ban on `requests`,
  `aiohttp` and `urllib.request`, so the SDK keeps speaking HTTP only through `httpx`. The
  development extra installs `build`, which the packaging tests need.

### Changed

- `DppRepoClient.read_public_disclosure()` now reads the allowlisted public disclosure anonymously
  from `GET /v1/dpps/{dpp_id}` and returns the unwrapped envelope payload. The Java Repository
  removed the `/demo/views/dpps/{dppId}` compatibility route.
- In secured mode the anonymous canonical read answers with the allowlisted public projection
  instead of `401`, and the live authorization tests assert that.
- The release workflow runs `python scripts/verify.py`, the same gate as a pull request, so a
  release can no longer skip the secret scan. A checker rejects a release step that runs a narrower
  check directly.
- The release validation derives the expected package version from `__version__` instead of
  asserting a literal, so a version bump no longer has to edit a test; the release checklist in
  RELEASING.md lost that item.
- README states the pre-1.0 versioning policy: until 1.0.0 a breaking change is a minor bump, so
  pin with `~=` against the minor you tested.
- Continuous integration runs on pull requests into `main` only; a branch push builds nothing. A
  pull request must be green on `test (3.11)`, `test (3.12)`,
  `test-coverage-not-silently-reduced` and `integration`, the last of which runs the live contract
  tiers against the published images, before it can merge.
- Documentation calls the Java Repository's authenticated mode `secured`, following the Java SDK's
  rename of the former `required` mode. The configuration value is `DPP_REPO_SECURITY_MODE=secured`.

## [0.6.0] - 2026-12-07

### Added

- Added generic repository listing and lifecycle-event reads, explicit anonymous same-endpoint DPP reads, and metadata-only mock-registry list/lookups to the Java and Python clients.
- Added `DppRepoClient.read_public_disclosure()` for the backend's non-standard, allowlisted public disclosure endpoint.

### Changed

- Public disclosure requests now omit configured bearer credentials; the existing allowlisted compatibility route remains available across demo-open and required modes.

### Security

- Repository and Registry clients reject credentials in base URLs. Configure authentication on a caller-owned `httpx.Client`.

### Documentation

- Documented the complete repository and registry client endpoint/options inventory and confirmed that the proposed internal HEAD route is absent from the current API.
- The optional mock-services demo adds a `security` command for the matching local Java required-mode checkout.

## [0.5.0] - 2026-10-30

### Added
- A canonical `DigitalProductPassport` model with a `DppHeader` and typed DataElement variants,
  plus FULL and COMPRESSED JSON codecs and explicit semantic, format, and identifier validation.
- A typed DPP4Fun profile over the core passport, including its bundled 488-definition semantic catalog,
  typed aspects and Characteristics variants, reusable composites, profile validation, and transport codec.
- Generic JSON repository and registry clients that accept JSON-compatible request values and return
  response envelopes without owning domain codecs or validation.

### Changed
- The core model and furniture profile now use the final passport structure and current profile
  semantics; the earlier `Dpp`/`DppCore` and flat furniture model shapes are no longer accepted as
  current model APIs.
- Client methods return neutral response DTOs. Repository payloads are exposed through
  `DppApiResponse.payload`; clients do not parse them into caller-selected model types.
- Public model and client attributes use Python `snake_case` while JSON aliases retain the API's
  canonical field names.
- Repository and registry clients require explicit service base URLs. Callers own model parsing,
  serialization, and validation.

### Fixed
- Reject malformed HTTP base URLs before sending a request, and require `messageType` and `text`
  for each API message while allowing the outer `message` list to be absent or empty.
- Preserve numeric DataElement equality and hashing across nested integer, float, and Decimal values.
- Apply the approved DPP4Fun profile bindings, unit handling, and semantic-resolution behavior.

### Documentation
- Added a generated DPP4Fun field reference, a guide for building your own profile on Core, a
  standards and validation-rules page, and a contributing guide.
- Reorganized the model guide around tasks (build, read, edit, validate, convert) and documented
  the read API (`typed_aspect()`, `field()`, `quantity()`, `selected_characteristics()`).
- The README quickstart now reads the passport back as a typed object and lists the exceptions.

### Breaking changes and migration

The released `v0.4.0` repository client accepted a model codec and validator and returned typed model
objects. The `0.5.0` client takes only a service URL (and optionally a caller-supplied HTTPX client),
accepts JSON-compatible values, and returns response envelopes. Move validation and codec work to the
application boundary:

```python
# v0.4.0
repo = DppRepoClient(base_url, codec, validate_dpp4fun)
created = repo.create_dpp(passport)
loaded = repo.read_dpp_by_id(created.dppId)

# 0.5.0
import json
from dpp_sdk import Dpp4FunJsonCodec, validate_dpp4fun
from dpp_sdk.clients import DppRepresentation, DppRepoClient

codec = Dpp4FunJsonCodec()
validation = validate_dpp4fun(passport)
if not validation.is_valid:
    raise ValueError(validation.issues)
with DppRepoClient(base_url) as repo:
    created = repo.create_dpp(json.loads(codec.to_json(passport)))
    if created.digital_product_passport_id is None:
        raise RuntimeError("repository did not return a passport ID")
    response = repo.read_dpp_by_id(
        created.digital_product_passport_id,
        DppRepresentation.FULL,
    )
    loaded = codec.from_json(json.dumps(response.payload))
```

`DppApiResponse` carries `status_code`, `payload`, and `message`. API failures raise
`DppApiClientError`; malformed JSON or payload mapping raises `DppMappingClientError`; unstructured
HTTP failures and transport failures use `DppHttpClientError` and `DppNetworkClientError`. Semantic
validation is performed explicitly before a request with the relevant core or DPP4Fun validator.

The former `Dpp`/`DppCore` model family and flat furniture classes were replaced by
`DigitalProductPassport`, `DppHeader`, five DataElement variants, and a DPP4Fun aggregate over the
canonical passport. Python object attributes also changed from camelCase to `snake_case`; for
example, `dpp.passportMetadata.uniqueProductIdentifier` is now
`passport.dpp_header.unique_product_identifier`, while the JSON key remains
`uniqueProductIdentifier`. Map stored legacy fields to the current model explicitly; no general
legacy model converter is provided. Use `DppJsonCodec.to_expanded_json()` or
`DppJsonCodec.to_compressed_json()` for core transport, and `Dpp4FunJsonCodec` for typed profile
views. FULL responses can be decoded with the codec; COMPRESSED responses may need prior metadata or
semantic resolution to restore typed details.

The `for_local_mock()` factories, default endpoint helpers/constants, `health_check()`, typed
`read_compressed_dpp_by_id()`, product-ID historical-read helper, the `dpp_sdk.clients.DppCodec`
and `dpp_sdk.clients.DppValidator` typing protocols, `DppValidationClientError`, and the
`UpdateDataElementRequest` compatibility DTO are not part of the current client API. (The model
validator `dpp_sdk.core.DppValidator` is unaffected.) Pass local service URLs directly, check service health independently, use
`read_dpp_version_by_id_and_date()` for supported history reads, and pass direct JSON-compatible
DataElement bodies to fine-grained update methods.

### Compatibility
- The generic JSON client API is a breaking change from the released typed-client API; see the
  migration examples above.
- The legacy product-ID history route and legacy registry request aliases are not part of the
  current public Python client surface.

## [0.4.0] - 2026-08-11

### Added
- An isolated `examples/mock-services-demo` consumer project with reproducible Mock image
  profiles, pull-only memory-mode Compose infrastructure, SDK-01 through SDK-17, complete public
  repository/registry interoperability scenarios, controlled edge contracts, installed-import
  proof, dynamic image identity evidence, and retained verification reports.
- A fresh-installed-wheel cross-component proof covering validated immutable updates,
  DPP4Fun codec round-trips, captured repository/registry requests, and client error
  translation without source-tree imports.
- Python-only local-endpoint helpers and factories, with explicit `base_url` and
  environment overrides (`DPP_REPO_BASE_URL` / `DPP_REGISTRY_BASE_URL`). They do
  not provide or operate any service.
- `health_check()` on both clients (probes `GET /health`).
- Default endpoint constants and helpers exported from `dpp_sdk.clients`:
  `DEFAULT_REPO_BASE_URL`, `DEFAULT_REGISTRY_BASE_URL`, `DEFAULT_REPO_PORT`,
  `DEFAULT_REGISTRY_PORT`, `local_repo_base_url()`, `local_registry_base_url()`.
- `integration` pytest marker and opt-in live conformance tests for an
  externally supplied endpoint.

### Fixed
- The installed Mock-services demo's SDK-only modes now defer service-profile loading, so `sdk`
  and `sdk --json` run from an installed nested wheel without a checkout or `env/pinned.env`.
- Mock-services demo configuration tests now isolate service environment variables, so documented
  alternate host-port overrides cannot contaminate profile/default assertions.
- Bill-of-materials validation now rejects null material, component, and part members
  with fail-fast indexed `DppValidationError` paths instead of leaking `AttributeError`.
- History reads now normalize timezone-aware datetimes to the Mock-compatible canonical UTC
  `Z` query wire, including Mock-compatible fractional-second precision.
- Repository identifiers and element paths now use exact dynamic-segment percent encoding,
  preserving literal `*` while encoding `~`, `%`, `?`, and `#`.
- Repository and registry clients now reject null response payloads, null codec results, and
  invalid registry requests through causal `DppMappingClientError` failures before invalid
  values or raw implementation exceptions can escape.
- Contracted text fields use an explicit frozen Unicode White_Space table in construction,
  semantic validation, duplicate comparison, and cross-object comparison.
- Contracted floating-point values are finite and non-negative; strict JSON mapping rejects
  non-finite input, overflow, and output with preserved causes.
- Standalone codec roots and null string-list members follow the approved structural mapping
  boundary, while direct defensive validators retain indexed semantic errors.

### Changed
- `README.md`: full lifecycle Quickstart (build → validate → store → register → read → update →
  delete) now uses application-provided endpoints and no-network examples.
- Domain models expose `with_updates()` for revalidated immutable updates; contracted collections
  are immutable tuples in memory and continue to serialize as JSON arrays.
- Validation documentation now describes the tested fail-fast behavior rather than aggregation.
- Canonical repository and registry documentation uses `/v1` routes, canonical registration
  fields and `registrationId`, compressed/versioned reads, direct data-element JSON bodies, and
  distinct client error categories.
- Both SDK clients support explicit `close()` and context-manager cleanup for SDK-owned HTTPX
  resources; caller-supplied clients remain caller-owned.
- Aggregate validators document and test their supported public boundary and fail-fast order;
  arbitrary `model_construct()` corruption is not a public compatibility contract.
- Root and module READMEs now use plain-language entry points, explain Python client payload models,
  distinguish optional Mock-demo prerequisites, and include focused Mermaid diagrams with captions.

### Compatibility
- `UpdateDataElementRequest` remains importable only as a compatibility DTO; it does not affect
  canonical direct data-element PATCH bodies.
- Legacy registry aliases and the unversioned product-ID history route are retained compatibility
  surfaces only. New integrations should use canonical field names and versioned routes.

## [0.2.1] — Previous package baseline

- Package metadata and `dpp_sdk.__version__` identified version `0.2.1`.
- Commit history remains the provenance source for changes predating the `0.2.1` baseline.

## [0.1.1]

### Changed
- Documentation update: streamlined `README.md` and project metadata.

## [0.1.0] — Initial release

First public release of the Python port of the Mock DPP SDK.

### Added
- `dpp_sdk.core` — core DPP model, validation, and identifiers (Pydantic v2).
- `dpp_sdk.dpp4fun` — furniture-specific DPP aggregate, validation, and flat/nested JSON transport.
- `dpp_sdk.clients` — `httpx`-based HTTP clients for the DPP repository and registry APIs.
- Packaging: PEP 621 `pyproject.toml`, `src/` layout, `py.typed` marker, sdist + wheel build.

[Unreleased]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.6.0...main
[0.6.0]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.2.1...v0.4.0
[0.2.1]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.1.1...v0.2.1
[0.1.1]: https://github.com/CIR4FUN-EU/python-dpp-sdk/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/CIR4FUN-EU/python-dpp-sdk/releases/tag/v0.1.0
