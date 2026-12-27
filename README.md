# dpp-sdk

Python client for Digital Product Passport infrastructure. Build and validate passports,
and talk to a DPP repository and registry over HTTP.

**The services, the data model and the standards work live in the Java SDK:
[CIR4FUN-EU/java-dpp-sdk](https://github.com/CIR4FUN-EU/java-dpp-sdk).** That repository holds
the repository and registry you talk to and their container images, the EN 18222/18223/18219 and
DPP4Fun model reference, and EN 18239 field-level authorization. This repository is only the
Python client for that infrastructure, so anything about the passport model, the standards or the
services themselves is documented there and deliberately not repeated here.

## Install

```bash
pip install dpp-sdk
```

Python 3.11 or newer. The only dependencies are `pydantic` and `httpx`.

## Inspect the SDK without reading its source

The package answers questions about itself, offline and in under a second. Add `--json` to any
command for machine-readable output.

```bash
python -m dpp_sdk clients             # every client method, its route and its result
python -m dpp_sdk errors              # the exceptions and when each is raised
python -m dpp_sdk aspects             # the DPP4Fun aspects and how many fields each has
python -m dpp_sdk fields nameplate    # the keywords that aspect's create() accepts
```

## Start the services

The images are published by the Java SDK; this repository only carries the Compose file.

```bash
docker compose -f deploy/compose.yaml up -d --wait --pull always
```

The repository then listens on `http://localhost:8080` and the registry on
`http://localhost:8081`. `docker compose -f deploy/compose.yaml down` stops them and keeps the
data; add `-v` to discard it.

## Create, validate, save and read a passport

```python
import json
from datetime import UTC, datetime
from uuid import uuid4

from dpp_sdk import Dpp4FunJsonCodec, DppHeader, Granularity, validate_dpp4fun
from dpp_sdk.clients import DppRepoClient, DppRepresentation
from dpp_sdk.dpp4fun import ChairCharacteristics, Dpp4Fun, Nameplate

token = uuid4().hex
passport = Dpp4Fun.create(
    DppHeader(
        digital_product_passport_id=f"urn:example:dpp:{token}",
        unique_product_identifier=f"urn:example:product:{token}",
        granularity=Granularity.ITEM,
        last_updated=datetime.now(UTC),
        dpp_status="active",
        economic_operator_id="urn:example:operator:demo",
    ),
    Nameplate.create(manufacturerName="Example Furniture"),
    ChairCharacteristics.create(color="blue"),
)

report = validate_dpp4fun(passport)
assert report.is_valid, report.issues

with DppRepoClient("http://localhost:8080") as repository:
    created = repository.create_dpp(
        json.loads(Dpp4FunJsonCodec().to_json(passport)), DppRepresentation.FULL
    )
    response = repository.read_dpp_by_id(
        created.digital_product_passport_id, DppRepresentation.FULL
    )

loaded = Dpp4FunJsonCodec().from_json(json.dumps(response.payload))
assert loaded.typed_aspect(Nameplate).field("manufacturerName").value == "Example Furniture"
```

Building and validating need no service; only the client calls do. The clients send and return
plain JSON, which is why the codec output is passed through `json.loads()`. A longer run through
update, history and delete is in
[examples/consumer_lifecycle.py](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/examples/consumer_lifecycle.py).

## What this package contains

| Module | Holds |
| --- | --- |
| `dpp_sdk.core` | The canonical passport, its header and the EN 18223 data-element types, with JSON codecs and validators |
| `dpp_sdk.dpp4fun` | The typed DPP4Fun furniture profile over that core model |
| `dpp_sdk.clients` | `DppRepoClient` and `DppRegistryClient`, which send and return plain JSON |

`DppRepresentation.FULL` is the canonical JSON a codec can read back; `COMPRESSED` is the default
operational shape. Authentication is the caller's: pass your own authenticated `httpx.Client` to a
client, and it uses it for every request. `python -m dpp_sdk clients` prints the full surface.

## Versioning: the 0.x policy

`dpp-sdk` is pre-1.0, and until 1.0.0 it follows the
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) pre-1.0 clause rather than the usual
major/minor/patch promise:

| Change | Version bump |
| --- | --- |
| A breaking change to the public API, including a removal or a changed return type | **minor**, the middle number |
| A new capability that breaks nothing | minor |
| A fix, or anything that leaves the public API as it was | patch, the last number |

So **a minor bump may break you**. Pin with `~=` against the minor version you tested, which
allows patches and refuses the next minor; an open `>=` constraint will eventually pick up a
breaking release. Every breaking change is listed in the
[changelog](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/CHANGELOG.md) under the
version that introduced it, with what to change.

The public API is what `dpp_sdk`, `dpp_sdk.core`, `dpp_sdk.dpp4fun` and `dpp_sdk.clients` export.
Anything else, including every name starting with `_`, is internal and may change in a patch
release without notice. Once the package reaches 1.0.0, breaking changes move to major versions.

The SDK implements selected parts of EN 18222, EN 18223, EN 18219 and DPP4Fun D4.1. It is not a
claim of conformance or certification, it issues no identifiers, and it performs no token
acquisition, retries or automatic pagination. The
[Java SDK](https://github.com/CIR4FUN-EU/java-dpp-sdk) states the clause-level scope.

## Contributing and license

Working on the SDK itself:
[CONTRIBUTING.md](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/CONTRIBUTING.md).
Releases: [RELEASING.md](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/RELEASING.md).
Licensed under Apache-2.0
([LICENSE](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/LICENSE)); report
vulnerabilities as described in
[SECURITY.md](https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/SECURITY.md).
