"""Strict MCP media pagination and operation list input contracts."""

import json

import pytest
from pydantic import ValidationError

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.mcp.discovery import PublicOperationCatalog, PublicOperationDefinition
from astrophoto.mcp.operations.media import AssetOperationLookupInput, OperationGetInput, PlanReadInput
from astrophoto.schemas.media import MediaPageInput, OperationListInput
from astrophoto.schemas.schema_models import EmptyInputModel, ProtocolInputModel, ProtocolQueryModel


@pytest.mark.parametrize("has_preview_identifier", [False, True])
@pytest.mark.parametrize("has_operation_kind", [False, True])
@pytest.mark.parametrize("has_idempotency_key", [False, True])
def test_operation_lookup_accepts_only_one_complete_selector(has_preview_identifier, has_operation_kind, has_idempotency_key):
    operation_lookup_arguments = {}
    if has_preview_identifier:
        operation_lookup_arguments["preview_id"] = "a" * 32
    if has_operation_kind:
        operation_lookup_arguments["kind"] = "import"
    if has_idempotency_key:
        operation_lookup_arguments["idempotency_key"] = "import-1"
    if set(operation_lookup_arguments) in ({"preview_id"}, {"kind", "idempotency_key"}):
        validated_lookup_input = AssetOperationLookupInput.model_validate(operation_lookup_arguments)
        assert validated_lookup_input.model_dump(by_alias=True, exclude_unset=True) == operation_lookup_arguments
    else:
        with pytest.raises(ValidationError, match="Provide preview_id or kind and idempotency_key"):
            AssetOperationLookupInput.model_validate(operation_lookup_arguments)


@pytest.mark.parametrize("invalid_limit_value", ["10", "010", True, 10.0, 0, 201])
def test_media_page_input_rejects_non_integer_and_out_of_range_limits(invalid_limit_value):
    with pytest.raises(ValidationError):
        MediaPageInput.model_validate({"limit": invalid_limit_value})
    with pytest.raises(ValidationError):
        MediaPageInput.model_validate_json(json.dumps({"limit": invalid_limit_value}))


def test_media_page_input_preserves_wire_fields_and_defaults():
    validated_page_input = MediaPageInput.model_validate({"after": "cursor", "limit": 10})
    assert validated_page_input.model_dump(by_alias=True) == {"after": "cursor", "limit": 10}
    assert MediaPageInput().model_dump(by_alias=True) == {"after": None, "limit": 50}


def test_operation_list_input_preserves_kind_and_view_fields():
    validated_list_input = OperationListInput.model_validate({"after": "cursor", "limit": 25, "kind": "import", "view": "attention"})
    assert validated_list_input.model_dump(by_alias=True) == {
        "after": "cursor",
        "limit": 25,
        "kind": "import",
        "view": "attention",
    }


def test_media_page_input_is_strict_input_model():
    assert issubclass(MediaPageInput, ProtocolInputModel)
    assert not issubclass(MediaPageInput, ProtocolQueryModel)
    assert issubclass(OperationListInput, MediaPageInput)
    assert issubclass(PlanReadInput, ProtocolInputModel)
    assert issubclass(OperationGetInput, ProtocolInputModel)
    assert not issubclass(PlanReadInput, ProtocolQueryModel)
    assert not issubclass(OperationGetInput, ProtocolQueryModel)
    with pytest.raises(ValidationError):
        PlanReadInput.model_validate({"preview_id": "a" * 32, "limit": "10"})
    with pytest.raises(ValidationError):
        OperationGetInput.model_validate({"operation_id": 1, "limit": True})


def test_operation_list_catalog_rejects_text_and_boolean_limits():
    listed_operation_definition = PublicOperationDefinition(
        public_operation_name="asset_operation_list",
        operation_category_name="assets",
        operation_description_text="List media operations.",
        operation_input_model=OperationListInput,
        operation_output_model=EmptyInputModel,
        operation_execution_callback=lambda _: EmptyInputModel(),
        is_read_only=True,
        operation_visibility_predicate=lambda: True,
        operation_allowed_predicate=lambda: True,
    )
    public_operation_catalog = PublicOperationCatalog(
        {"assets": "Assets"},
        [listed_operation_definition],
    )
    listed_tool_schema = public_operation_catalog.describe_category_operations(
        "assets",
        ["asset_operation_list"],
        should_include_output_schema=True,
    )
    input_schema_properties = listed_tool_schema["tools"][0]["inputSchema"]["properties"]
    after_schema_property = input_schema_properties["after"]
    after_schema_variants = after_schema_property.get("anyOf", [after_schema_property])
    assert any(after_schema_variant.get("type") == "integer" for after_schema_variant in after_schema_variants)
    assert all(after_schema_variant.get("type") in {"integer", "null"} for after_schema_variant in after_schema_variants)
    assert input_schema_properties["limit"]["type"] == "integer"
    assert {"kind", "view"} <= input_schema_properties.keys()
    for invalid_limit_value in ("10", "010", True):
        with pytest.raises(AstroPhotoError) as operation_validation_error:
            public_operation_catalog.invoke_declared_operation(
                "asset_operation_list",
                {"limit": invalid_limit_value},
            )
        assert operation_validation_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
