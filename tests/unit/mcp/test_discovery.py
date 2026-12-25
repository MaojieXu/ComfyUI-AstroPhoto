"""Unit contracts for MCP operation declarations, catalogs and schema generation."""

from dataclasses import replace
from typing import get_type_hints

import pytest
from pydantic import BaseModel
from tests.support.mcp import build_sample_operation

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.mcp.discovery import PublicOperationCatalog, PublicOperationDefinition
from astrophoto.mcp.operations.assets import AssetRepairResult
from astrophoto.mcp.operations.media import MediaOperationResult
from astrophoto.schemas.schema_models import ProtocolOutputModel


@pytest.mark.parametrize(
    "public_operation_name, declared_operation_category",
    [(" ", "a"), ("call_tool", "a"), ("get", "missing"), ("get", "b")],
)
def test_invalid_declarations_and_global_name_collisions(
    public_operation_name,
    declared_operation_category,
):
    with pytest.raises(ValueError):
        PublicOperationCatalog(
            {"a": "First", "b": "Second"},
            [
                build_sample_operation("get", "a"),
                build_sample_operation(public_operation_name, declared_operation_category),
            ],
        )


def test_visibility_and_permissions_are_evaluated_again_for_each_instance():
    runtime_permission_state = {"is_operation_visible": True, "is_operation_allowed": True}
    sample_operation_definition = build_sample_operation("item")
    other_operation_catalog = PublicOperationCatalog(
        {"example": "Example"},
        [sample_operation_definition],
    )
    public_operation_catalog = PublicOperationCatalog(
        {"example": "Example", "empty": "Empty"},
        [
            replace(
                sample_operation_definition,
                operation_visibility_predicate=lambda: runtime_permission_state["is_operation_visible"],
                operation_allowed_predicate=lambda: runtime_permission_state["is_operation_allowed"],
            )
        ],
    )
    assert public_operation_catalog.list_available_categories() == [{"name": "example", "description": "Example"}]
    described_tool_payload = public_operation_catalog.describe_category_operations(
        "example",
        ["item"],
        should_include_output_schema=True,
    )
    described_tool_payload["tools"][0]["outputSchema"].clear()
    assert (
        "properties"
        in public_operation_catalog.describe_category_operations(
            "example",
            ["item"],
            should_include_output_schema=True,
        )["tools"][0]["outputSchema"]
    )
    runtime_permission_state["is_operation_allowed"] = False
    with pytest.raises(AstroPhotoError) as denied_error_context:
        public_operation_catalog.invoke_declared_operation("item", {})
    assert denied_error_context.value.application_error_code is ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION
    runtime_permission_state["is_operation_visible"] = False
    assert not public_operation_catalog.list_available_categories()
    with pytest.raises(AstroPhotoError) as hidden_error_context:
        public_operation_catalog.invoke_declared_operation("item", {})
    assert hidden_error_context.value.application_error_code is ApplicationErrorCode.UNKNOWN_TOOL
    assert other_operation_catalog.invoke_declared_operation("item", {})["value"] == "item"


def test_schema_generation_is_lazy_and_atomic(monkeypatch):
    sample_operation_definition = build_sample_operation("item")
    schema_generation_call_records = []

    def record_schema_generation(**schema_generation_options):
        """Record one requested model schema generation mode.

        Args:
            schema_generation_options: Keyword arguments from model_json_schema.

        Returns:
            Minimal object schema used by the caller.
        """
        schema_generation_call_records.append(schema_generation_options.get("mode", "validation"))
        return {"type": "object"}

    monkeypatch.setattr(
        sample_operation_definition.operation_input_model,
        "model_json_schema",
        record_schema_generation,
    )
    monkeypatch.setattr(
        sample_operation_definition.operation_output_model,
        "model_json_schema",
        record_schema_generation,
    )
    public_operation_catalog = PublicOperationCatalog(
        {"example": "Example"},
        [sample_operation_definition, build_sample_operation("other")],
    )
    public_operation_catalog.describe_category_operations("example")
    with pytest.raises(AstroPhotoError):
        public_operation_catalog.describe_category_operations(
            "example",
            ["item", "unknown"],
            should_include_output_schema=True,
        )
    assert not schema_generation_call_records
    public_operation_catalog.describe_category_operations("example", ["item"])
    assert schema_generation_call_records == ["validation"]
    public_operation_catalog.describe_category_operations(
        "example",
        ["other"],
        should_include_output_schema=True,
    )
    assert schema_generation_call_records == [
        "validation",
        "validation",
        "serialization",
    ]


def test_operation_output_accepts_root_model_outputs():
    operation_type_hints = get_type_hints(PublicOperationDefinition)
    assert operation_type_hints["operation_output_model"] == type[BaseModel]
    assert issubclass(AssetRepairResult, BaseModel)
    assert issubclass(MediaOperationResult, BaseModel)
    assert not issubclass(AssetRepairResult, ProtocolOutputModel)
    assert not issubclass(MediaOperationResult, ProtocolOutputModel)
