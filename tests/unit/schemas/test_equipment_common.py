"""Validate shared equipment queries, pagination, and deletion schemas."""

import pytest
from pydantic import ValidationError

from astrophoto.api.request import HttpRequestData
from astrophoto.api.routes.equipment_queries import (
    EquipmentListQueryModel,
    EquipmentUsageQueryModel,
    SetupListQueryModel,
    SetupUsageQueryModel,
)
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.equipment import EquipmentListInput, EquipmentPageResponse, EquipmentProfileCreateInput
from astrophoto.schemas.equipment_common import (
    EquipmentDeletionImpactRecord,
    EquipmentDeletionInput,
    EquipmentUsageInput,
    EquipmentUsagePage,
)
from astrophoto.schemas.equipment_setup import EquipmentSetupListInput, EquipmentSetupUsageInput

RESOURCE_IDENTIFIER_VALUE = 1


@pytest.mark.parametrize(
    ("payload_field_name", "profile_attribute_name", "maximum_character_count"),
    [
        ("name", "profile_display_name", 128),
        ("product_name", "product_name_text", 256),
        ("notes", "profile_notes_text", 2000),
    ],
)
def test_normalize_before_counting_code_points(
    payload_field_name,
    profile_attribute_name,
    maximum_character_count,
):
    profile_request_payload = {
        "equipment_type": "camera",
        "name": "X",
        "product_name": "Y",
    }
    profile_request_payload[payload_field_name] = (
        " " + "星" * maximum_character_count + " "
    )
    assert getattr(
        EquipmentProfileCreateInput.model_validate(profile_request_payload),
        profile_attribute_name,
    ) == "星" * maximum_character_count
    profile_request_payload[payload_field_name] = "星" * (
        maximum_character_count + 1
    )
    with pytest.raises(ValidationError):
        EquipmentProfileCreateInput.model_validate(profile_request_payload)


def test_display_fields_keep_internal_spacing_and_notes_allow_lines():
    created_equipment_profile = EquipmentProfileCreateInput(
        equipment_type="filter",
        name=" Ha  1 ",
        product_name=" A ",
        notes=" a\nb ",
    )
    assert (
        created_equipment_profile.profile_display_name,
        created_equipment_profile.product_name_text,
        created_equipment_profile.profile_notes_text,
    ) == ("Ha  1", "A", "a\nb")
    for profile_field_name in ("name", "product_name"):
        for invalid_profile_text in (" ", "a\nb", "a\rb", "a\u2028b"):
            with pytest.raises(ValidationError):
                EquipmentProfileCreateInput.model_validate(
                    {
                        **created_equipment_profile.model_dump(by_alias=True),
                        profile_field_name: invalid_profile_text,
                    }
                )


@pytest.mark.parametrize(
    "query_request_model",
    [
        EquipmentListQueryModel,
        SetupListQueryModel,
        EquipmentUsageQueryModel,
        SetupUsageQueryModel,
    ],
)
def test_http_limit_requires_canonical_decimal_text(query_request_model):
    def parse_equipment_query(encoded_limit_text):
        """Return the validated equipment query for the supplied limit text."""
        return (
            HttpRequestData({}, (("limit", encoded_limit_text),), b"")
            .parse_request_input(
                path_input_model=None,
                query_input_model=query_request_model,
                body_input_model=None,
                is_body_required=False,
            )
            .validated_query_input
        )

    assert parse_equipment_query("1").maximum_item_count == 1
    if query_request_model is not EquipmentListQueryModel:
        with pytest.raises(AstroPhotoError):
            parse_equipment_query("1.0")
        return
    assert parse_equipment_query("200").maximum_item_count == 200
    for invalid_limit_text in ("", " 1", "+1", "1.0", "1e2", "１", "0", "201"):
        with pytest.raises(AstroPhotoError):
            parse_equipment_query(invalid_limit_text)


def test_list_and_usage_filters_are_distinct():
    assert EquipmentListInput().model_dump(by_alias=True) == {
        "limit": 50,
        "q": "",
        "sort": "created",
        "direction": "desc",
        "status": "active",
    }
    assert EquipmentSetupListInput(q="  %_  ", status="all", sort="name", direction="asc").search_query_text == "%_"
    assert EquipmentUsageInput(relation="equipment_setup").usage_relation_kind == "equipment_setup"
    for query_schema_model, invalid_query_payload in (
        (EquipmentListInput, {"q": "cam", "exact_name": "Main"}),
        (EquipmentListInput, {"status": "archived"}),
        (EquipmentListInput, {"type": "camera,other"}),
        (EquipmentListInput, {"sort": "original"}),
        (EquipmentSetupListInput, {"direction": "newest"}),
        (EquipmentListInput, {"q": "x" * 257}),
        (EquipmentSetupListInput, {"type": "filter"}),
        (EquipmentSetupUsageInput, {"relation": "equipment_setup"}),
        (EquipmentUsageInput, {"relation": "asset"}),
    ):
        with pytest.raises(ValidationError):
            query_schema_model.model_validate(invalid_query_payload)


@pytest.mark.parametrize(
    "invalid_page_payload",
    [
        {"after": ""},
        {"after": " "},
        {"after": None},
        {"limit": True},
        {"limit": "1"},
        {"limit": 0},
        {"limit": 201},
    ],
)
def test_native_page_input_is_strict(invalid_page_payload):
    with pytest.raises(ValidationError):
        EquipmentListInput.model_validate(invalid_page_payload)


def test_empty_pages_still_require_counts_and_cursor():
    assert EquipmentUsagePage(counts={}, items=[], next_cursor=None).model_dump(by_alias=True) == {
        "counts": {},
        "items": [],
        "next_cursor": None,
    }
    assert EquipmentUsagePage(counts={"asset": 0}, items=[], next_cursor=None).usage_counts_by_relation == {"asset": 0}
    for page_schema_model, invalid_page_payload in (
        (EquipmentUsagePage, {"counts": {"equipment_setup": -1}, "items": [], "next_cursor": None}),
        (EquipmentUsagePage, {"counts": {"unknown": 0}, "items": [], "next_cursor": None}),
        (EquipmentPageResponse, {"items": [], "next_cursor": None}),
        (EquipmentPageResponse, {"items": [], "total": 0}),
        (EquipmentPageResponse, {"items": [], "total": -1, "next_cursor": None}),
    ):
        with pytest.raises(ValidationError):
            page_schema_model.model_validate(invalid_page_payload)


@pytest.mark.parametrize("invalid_version_value", [0, -1, True, "1", 1.0, None])
def test_version_rejects_non_positive_non_integer_values(invalid_version_value):
    with pytest.raises(ValidationError):
        EquipmentDeletionInput(
            expected_version=invalid_version_value,
            confirmation="opaque",
        )


def test_delete_requires_confirmation_and_consistent_impact():
    assert EquipmentDeletionInput(expected_version=1, confirmation="opaque").deletion_confirmation_token == "opaque"
    for invalid_delete_extra_fields in (
        {},
        {"token": "old"},
        {"confirmation": " "},
        {"confirmation": None},
    ):
        with pytest.raises(ValidationError):
            EquipmentDeletionInput(expected_version=1, **invalid_delete_extra_fields)
    for invalid_impact_fields in (
        {"allowed": True, "blockers": []},
        {"allowed": True, "blockers": ["capture_history"], "confirmation": "opaque"},
        {"allowed": False, "blockers": []},
        {"allowed": False, "blockers": ["equipment_setup"], "confirmation": "opaque"},
        {"allowed": False, "blockers": ["capture_history"], "confirmation": None},
    ):
        with pytest.raises(ValidationError):
            EquipmentDeletionImpactRecord(
                id=RESOURCE_IDENTIFIER_VALUE,
                row_version=1,
                counts={},
                **invalid_impact_fields,
            )
