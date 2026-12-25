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
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPage
from astrophoto.schemas.equipment_common import DeleteInput, DeletionImpact, EquipmentUsageInput, UsagePage
from astrophoto.schemas.equipment_setup import SetupListInput, SetupUsageInput

RESOURCE_IDENTIFIER_VALUE = 1


@pytest.mark.parametrize(
    ("profile_field_name", "maximum_character_count"),
    [("name", 128), ("product_name", 256), ("notes", 2000)],
)
def test_normalize_before_counting_code_points(
    profile_field_name,
    maximum_character_count,
):
    profile_request_payload = {
        "equipment_type": "camera",
        "name": "X",
        "product_name": "Y",
    }
    profile_request_payload[profile_field_name] = (
        " " + "星" * maximum_character_count + " "
    )
    assert getattr(
        EquipmentCreate.model_validate(profile_request_payload),
        profile_field_name,
    ) == "星" * maximum_character_count
    profile_request_payload[profile_field_name] = "星" * (
        maximum_character_count + 1
    )
    with pytest.raises(ValidationError):
        EquipmentCreate.model_validate(profile_request_payload)


def test_display_fields_keep_internal_spacing_and_notes_allow_lines():
    created_equipment_profile = EquipmentCreate(
        equipment_type="filter",
        name=" Ha  1 ",
        product_name=" A ",
        notes=" a\nb ",
    )
    assert (
        created_equipment_profile.name,
        created_equipment_profile.product_name,
        created_equipment_profile.notes,
    ) == ("Ha  1", "A", "a\nb")
    for profile_field_name in ("name", "product_name"):
        for invalid_profile_text in (" ", "a\nb", "a\rb", "a\u2028b"):
            with pytest.raises(ValidationError):
                EquipmentCreate.model_validate(
                    {
                        **created_equipment_profile.model_dump(),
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
    def parse_limit_value(declared_limit_value):
        """Parse one query-string limit value through the HTTP schema."""
        return (
            HttpRequestData({}, (("limit", declared_limit_value),), b"")
            .parse_request_input(
                path_input_model=None,
                query_input_model=query_request_model,
                body_input_model=None,
                is_body_required=False,
            )
            .validated_query_input
        )

    assert parse_limit_value("1").limit == 1
    if query_request_model is not EquipmentListQueryModel:
        with pytest.raises(AstroPhotoError):
            parse_limit_value("1.0")
        return
    assert parse_limit_value("200").limit == 200
    for invalid_limit_text in ("", " 1", "+1", "1.0", "1e2", "１", "0", "201"):
        with pytest.raises(AstroPhotoError):
            parse_limit_value(invalid_limit_text)


def test_list_and_usage_filters_are_distinct():
    assert EquipmentListInput().model_dump() == {"limit": 50, "q": "", "sort": "created", "direction": "desc", "status": "active"}
    assert SetupListInput(q="  %_  ", status="all", sort="name", direction="asc").q == "%_"
    assert EquipmentUsageInput(relation="equipment_setup").relation == "equipment_setup"
    for query_schema_model, invalid_query_payload in (
        (EquipmentListInput, {"q": "cam", "exact_name": "Main"}),
        (EquipmentListInput, {"status": "archived"}),
        (EquipmentListInput, {"type": "camera,other"}),
        (EquipmentListInput, {"sort": "original"}),
        (SetupListInput, {"direction": "newest"}),
        (EquipmentListInput, {"q": "x" * 257}),
        (SetupListInput, {"type": "filter"}),
        (SetupUsageInput, {"relation": "equipment_setup"}),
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
    assert UsagePage(counts={}, items=[], next_cursor=None).model_dump() == {"counts": {}, "items": [], "next_cursor": None}
    assert UsagePage(counts={"asset": 0}, items=[], next_cursor=None).counts == {"asset": 0}
    for page_schema_model, invalid_page_payload in (
        (UsagePage, {"counts": {"equipment_setup": -1}, "items": [], "next_cursor": None}),
        (UsagePage, {"counts": {"unknown": 0}, "items": [], "next_cursor": None}),
        (EquipmentPage, {"items": [], "next_cursor": None}),
        (EquipmentPage, {"items": [], "total": 0}),
        (EquipmentPage, {"items": [], "total": -1, "next_cursor": None}),
    ):
        with pytest.raises(ValidationError):
            page_schema_model.model_validate(invalid_page_payload)


@pytest.mark.parametrize("invalid_version_value", [0, -1, True, "1", 1.0, None])
def test_version_rejects_non_positive_non_integer_values(invalid_version_value):
    with pytest.raises(ValidationError):
        DeleteInput(
            expected_version=invalid_version_value,
            confirmation="opaque",
        )


def test_delete_requires_confirmation_and_consistent_impact():
    assert DeleteInput(expected_version=1, confirmation="opaque").confirmation == "opaque"
    for invalid_delete_extra_fields in (
        {},
        {"token": "old"},
        {"confirmation": " "},
        {"confirmation": None},
    ):
        with pytest.raises(ValidationError):
            DeleteInput(expected_version=1, **invalid_delete_extra_fields)
    for invalid_impact_fields in (
        {"allowed": True, "blockers": []},
        {"allowed": True, "blockers": ["capture_history"], "confirmation": "opaque"},
        {"allowed": False, "blockers": []},
        {"allowed": False, "blockers": ["equipment_setup"], "confirmation": "opaque"},
        {"allowed": False, "blockers": ["capture_history"], "confirmation": None},
    ):
        with pytest.raises(ValidationError):
            DeletionImpact(
                id=RESOURCE_IDENTIFIER_VALUE,
                row_version=1,
                counts={},
                **invalid_impact_fields,
            )
