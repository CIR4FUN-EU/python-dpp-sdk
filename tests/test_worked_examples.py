"""Worked examples, kept as tests.

These were the executed code blocks of the model and profile guides. The guides were
removed because they restated the data model that the Java SDK documents; the code paths
they demonstrated are covered here instead, so they still have to keep working.
"""

from __future__ import annotations

import pytest


def test_build_read_edit_validate_and_convert_a_dpp4fun_passport() -> None:
    from datetime import UTC, datetime

    from dpp_sdk.core import (
        DataElementCollection,
        DigitalProductPassport,
        DppHeader,
        Granularity,
        MultiLanguageDataElement,
        MultiLanguageValue,
        SingleValuedDataElement,
    )

    header = DppHeader(
        digital_product_passport_id="urn:example:dpp:chair-1",
        unique_product_identifier="urn:example:product:chair-1",
        granularity=Granularity.ITEM,
        dpp_schema_version="1.0",
        dpp_status="active",
        last_updated=datetime(2026, 1, 1, tzinfo=UTC),
        economic_operator_id="urn:example:operator:example-furniture",
    )
    core_passport = DigitalProductPassport(
        dpp_header=header,
        data_elements=(
            DataElementCollection(
                element_id="nameplate",
                elements=(
                    SingleValuedDataElement(
                        element_id="manufacturerName",
                        value="Example Furniture",
                        value_data_type="xsd:string",
                    ),
                    MultiLanguageDataElement(
                        element_id="productDescription",
                        value=(MultiLanguageValue(value="Chair", language="en"),),
                    ),
                ),
            ),
        ),
    )

    from dpp_sdk.dpp4fun import (
        BillOfMaterials,
        ChairCharacteristics,
        Dpp4Fun,
        Dpp4FunQuantity,
        LengthUnit,
        Material,
        Nameplate,
    )

    passport = Dpp4Fun.create(
        header,
        Nameplate.create(manufacturerName="Example Furniture", gtinCode="04012345678901"),
        BillOfMaterials.create(
            materialSet=(
                Material.create(name="Oak", portion=0.75).element,
                Material.create(name="Steel", portion=0.25).element,
            )
        ),
        ChairCharacteristics.create(color="blue").with_quantity(
            "height", Dpp4FunQuantity(value=80.0, unit=LengthUnit.CENTIMETER)
        ),
    )

    nameplate = passport.typed_aspect(Nameplate)  # None if the passport has no nameplate
    assert nameplate is not None
    assert nameplate.field("manufacturerName").value == "Example Furniture"

    chair = passport.selected_characteristics()  # the product type, or None
    assert isinstance(chair, ChairCharacteristics)
    height = chair.quantity("height")
    assert height is not None and height.value == 80.0 and height.unit is LengthUnit.CENTIMETER

    bill = passport.typed_aspect(BillOfMaterials)
    assert bill is not None
    materials = bill.field("materialSet").value  # tuple of DataElementCollections
    names = [Material.from_element(item).field("name").value for item in materials]
    assert names == ["Oak", "Steel"]

    assert passport.header.digital_product_passport_id == "urn:example:dpp:chair-1"

    renamed = nameplate.with_field("manufacturerName", "Example Furniture GmbH")
    updated = passport.with_updates(aspects=(renamed,))  # replaces the nameplate, keeps the rest
    renamed_value = updated.typed_aspect(Nameplate).field("manufacturerName").value
    assert renamed_value == "Example Furniture GmbH"
    assert passport.typed_aspect(Nameplate).field("manufacturerName").value == "Example Furniture"

    retired = core_passport.with_updates(
        dpp_header=core_passport.dpp_header.with_updates(dpp_status="inactive")
    )
    assert retired.dpp_header.dpp_status == "inactive"

    from dpp_sdk import validate_dpp4fun
    from dpp_sdk.core import DppValidator, ValidationStatus

    report = validate_dpp4fun(updated)
    assert report.is_valid

    empty = DppValidator().validate(DigitalProductPassport(dpp_header=DppHeader()))
    assert empty.status is ValidationStatus.INVALID
    first = empty.issues[0]
    assert first.path == "header.digitalProductPassportId"
    assert first.rule == "EN18223_HEADER_DPP_ID_REQUIRED"

    from dpp_sdk.core import (
        EconomicOperatorIdentifierMethod,
        IdentifierValidationContext,
        ProductIdentifierMethod,
    )

    context = IdentifierValidationContext(
        product_identifier_method=ProductIdentifierMethod.GS1_DIGITAL_LINK,
        economic_operator_identifier_method=EconomicOperatorIdentifierMethod.GS1_GLN,
    )
    identifier_report = validate_dpp4fun(updated, context)
    assert not identifier_report.is_valid  # the urn:example identifiers are not GS1 identifiers

    import json

    from dpp_sdk import Dpp4FunJsonCodec
    from dpp_sdk.core import DppJsonCodec

    codec = Dpp4FunJsonCodec()
    full_json = codec.to_json(updated)
    assert codec.from_json(full_json) == updated

    compressed_json = codec.to_compressed_json(updated)
    assert codec.from_compressed_json(compressed_json) == updated  # the profile supplies metadata

    core_full = DppJsonCodec().to_expanded_json(core_passport)
    assert json.loads(core_full)["elements"][0]["elementId"] == "nameplate"

    from dpp_sdk import DppMappingError, DppValidationError, from_json_and_validate

    assert from_json_and_validate(full_json) is not None
    with pytest.raises((DppMappingError, DppValidationError)):
        from_json_and_validate("{not json")


def test_build_a_typed_profile_on_the_core_model() -> None:
    from datetime import UTC, datetime

    from dpp_sdk.core import (
        DataElementCollection,
        DigitalProductPassport,
        DppHeader,
        Granularity,
        SingleValuedDataElement,
    )

    PROFILE_ID = "urn:example:profile:battery:v1"

    passport = DigitalProductPassport(
        dpp_header=DppHeader(
            digital_product_passport_id="urn:example:dpp:battery-1",
            unique_product_identifier="urn:example:product:battery-1",
            granularity=Granularity.ITEM,
            dpp_schema_version="1.0",
            dpp_status="active",
            last_updated=datetime(2026, 1, 1, tzinfo=UTC),
            economic_operator_id="urn:example:operator:acme",
            content_specification_ids=(PROFILE_ID,),
        ),
        data_elements=(
            DataElementCollection(
                element_id="battery",
                dictionary_reference="https://example.com/battery#Battery",
                elements=(
                    SingleValuedDataElement(
                        element_id="chemistry",
                        value="LFP",
                        value_data_type="xsd:string",
                    ),
                    SingleValuedDataElement(
                        element_id="capacityKwh",
                        value=12.5,
                        value_data_type="xsd:double",
                    ),
                ),
            ),
        ),
    )

    from collections.abc import Sequence

    from dpp_sdk.core import DataElementKind, DppJsonCodec, SemanticDefinition, SemanticPath

    BATTERY_FIELDS = {
        ("battery",): SemanticDefinition(
            kind=DataElementKind.COLLECTION,
            element_id="battery",
            dictionary_reference="https://example.com/battery#Battery",
        ),
        ("battery", "chemistry"): SemanticDefinition(
            kind=DataElementKind.SINGLE,
            element_id="chemistry",
            value_data_type="xsd:string",
            dictionary_reference_resolved=True,  # no dictionary reference, on purpose
        ),
        ("battery", "capacityKwh"): SemanticDefinition(
            kind=DataElementKind.SINGLE,
            element_id="capacityKwh",
            value_data_type="xsd:double",
            dictionary_reference_resolved=True,  # no dictionary reference, on purpose
        ),
    }

    class BatteryResolver:
        def resolve(
            self, content_specification_ids: Sequence[str], path: SemanticPath
        ) -> SemanticDefinition | None:
            if PROFILE_ID not in content_specification_ids:
                return None
            return BATTERY_FIELDS.get(path.segments)

    codec = DppJsonCodec()
    compressed = codec.to_compressed_json(passport)
    result = codec.expand_compressed_json_with_resolver(compressed, BatteryResolver())
    assert result.issues == ()
    assert result.passport.data_elements[0].element_id == "battery"
    assert codec.to_expanded_json(result.passport) == codec.to_expanded_json(passport)

    from dpp_sdk.core import DppValidator, ValidationIssue, ValidationResult

    def validate_battery(dpp: DigitalProductPassport) -> ValidationResult:
        issues = list(DppValidator().validate(dpp).issues)
        battery = next((e for e in dpp.data_elements if e.element_id == "battery"), None)
        capacity = None
        if isinstance(battery, DataElementCollection):
            capacity = next((e for e in battery.elements if e.element_id == "capacityKwh"), None)
        if capacity is None:
            issues.append(
                ValidationIssue(
                    path="elements.battery.capacityKwh",
                    rule="BATTERY_CAPACITY_REQUIRED",
                    message="battery capacity is required",
                )
            )
        return ValidationResult(issues)

    assert validate_battery(passport).is_valid
    assert not validate_battery(passport.with_updates(data_elements=())).is_valid
