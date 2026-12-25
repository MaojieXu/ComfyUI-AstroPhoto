"""Business operations are never registered as directly callable MCP tools."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_validation_failure
from ..core.errors.exceptions import AstroPhotoError
from ..core.receipts import CommittedWriteReceipt
from ..schemas.schema_models import ProtocolInputModel, collect_declared_public_field_names
from .references import WireReferenceRegistry, project_reference_schema


class PublicToolKind(StrEnum):
    """Declare the four stable public MCP tool names."""

    GUIDE = "usage_guide"
    CATEGORIES = "list_tool_categories"
    DESCRIBE = "list_category_tools"
    CALL = "call_tool"


RESERVED_PUBLIC_TOOL_NAMES = frozenset(PublicToolKind)


@dataclass(frozen=True)
class ToolImageResponse:
    """Carry a PNG response together with its serialized metadata payload."""

    image_png_bytes: bytes
    response_metadata_payload: BaseModel | dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class PublicOperationDefinition[T: ProtocolInputModel]:
    """Declare one discoverable MCP operation and its public schema."""

    public_operation_name: str
    operation_category_name: str
    operation_description_text: str
    operation_input_model: type[T]
    operation_output_model: type[BaseModel]
    operation_execution_callback: Callable[[T], BaseModel | CommittedWriteReceipt | ToolImageResponse]
    is_read_only: bool
    operation_visibility_predicate: Callable[[], bool]
    operation_allowed_predicate: Callable[[], bool]
    raw_protocol_fields: frozenset[str] = frozenset()


class PublicOperationCatalog:
    """Expose declared MCP operations with validation, permissions and references."""

    def __init__(
        self,
        public_category_descriptions: dict[str, str],
        declared_operation_definitions: Sequence[PublicOperationDefinition[Any]],
        *,
        library_instance_identifier_provider: Callable[[], str | None] = lambda: None,
    ) -> None:
        """Index declared operations by their public names.

        Args:
            public_category_descriptions: Category names mapped to public descriptions.
            declared_operation_definitions: Operation declarations exposed by the catalog.
            library_instance_identifier_provider: Provider for the active library instance ID.
        """
        self._library_instance_identifier_provider = library_instance_identifier_provider
        self._wire_reference_registry = WireReferenceRegistry()
        self._public_category_descriptions = public_category_descriptions.copy()
        self._operation_definitions_by_name: dict[str, PublicOperationDefinition[Any]] = {}
        for declared_operation_definition in declared_operation_definitions:
            if (
                not declared_operation_definition.public_operation_name.strip()
                or not declared_operation_definition.operation_category_name.strip()
                or declared_operation_definition.operation_category_name not in public_category_descriptions
            ):
                raise ValueError("Missing operation or category")
            if (
                declared_operation_definition.public_operation_name in RESERVED_PUBLIC_TOOL_NAMES
                or declared_operation_definition.public_operation_name in self._operation_definitions_by_name
            ):
                raise ValueError(f"Duplicate or reserved operation name: {declared_operation_definition.public_operation_name}")
            self._operation_definitions_by_name[declared_operation_definition.public_operation_name] = declared_operation_definition

    def list_available_categories(self) -> list[dict[str, str]]:
        """Return categories containing at least one visible operation."""
        visible_category_names = {
            declared_operation_definition.operation_category_name
            for declared_operation_definition in self._operation_definitions_by_name.values()
            if declared_operation_definition.operation_visibility_predicate()
        }
        return [
            {"name": public_category_name, "description": public_category_description}
            for public_category_name, public_category_description in self._public_category_descriptions.items()
            if public_category_name in visible_category_names
        ]

    def describe_category_operations(
        self,
        public_category_name: str,
        requested_tool_names: list[str] | None = None,
        *,
        should_include_output_schema: bool = False,
    ) -> dict[str, object]:
        """Describe visible operations in one category with optional schemas.

        Args:
            public_category_name: Category whose visible operations are requested.
            requested_tool_names: Optional ordered operation names within the category.
            should_include_output_schema: Whether detailed entries include output schemas.

        Returns:
            Category metadata and either summaries or detailed tool definitions.
        """
        visible_operation_definitions_by_name = {
            public_tool_name: declared_operation_definition
            for public_tool_name, declared_operation_definition in self._operation_definitions_by_name.items()
            if declared_operation_definition.operation_category_name == public_category_name
            and declared_operation_definition.operation_visibility_predicate()
        }
        if not visible_operation_definitions_by_name:
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_CATEGORY)
        if requested_tool_names is not None and any(
            public_tool_name not in visible_operation_definitions_by_name for public_tool_name in requested_tool_names
        ):
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL)
        tool_description_records = []
        for public_tool_name in visible_operation_definitions_by_name if requested_tool_names is None else requested_tool_names:
            declared_operation_definition = visible_operation_definitions_by_name[public_tool_name]
            tool_description_record: dict[str, object] = {
                "name": public_tool_name,
                "description": declared_operation_definition.operation_description_text,
            }
            if requested_tool_names is None:
                tool_description_record["readOnly"] = declared_operation_definition.is_read_only
            else:
                tool_description_record["inputSchema"] = project_reference_schema(
                    declared_operation_definition.operation_input_model.model_json_schema(),
                    is_output_schema=False,
                    raw_protocol_fields=declared_operation_definition.raw_protocol_fields,
                )
                if should_include_output_schema:
                    tool_description_record["outputSchema"] = project_reference_schema(
                        declared_operation_definition.operation_output_model.model_json_schema(mode="serialization"),
                        is_output_schema=True,
                    )
                tool_description_record["annotations"] = {
                    "readOnlyHint": declared_operation_definition.is_read_only,
                    "openWorldHint": False,
                }
            tool_description_records.append(tool_description_record)
        return {"category": public_category_name, "tools": tool_description_records}

    def get_parameter_field_names(self, public_tool_name: str) -> frozenset[str]:
        """Return declared input field names for one public operation.

        Args:
            public_tool_name: Public MCP operation name.

        Returns:
            Declared input field names, or an empty set for an unknown operation.
        """
        declared_operation_definition = self._operation_definitions_by_name.get(public_tool_name)
        return (
            collect_declared_public_field_names(declared_operation_definition.operation_input_model)
            if declared_operation_definition is not None
            else frozenset()
        )

    def invoke_declared_operation(
        self, public_tool_name: str, operation_input_arguments: dict[str, object]
    ) -> dict[str, object] | ToolImageResponse:
        """Validate and execute one declared operation under current permissions.

        Args:
            public_tool_name: Public MCP operation name to invoke.
            operation_input_arguments: Raw MCP arguments supplied by the caller.

        Returns:
            Serialized output payload or an image response envelope.

        Raises:
            AstroPhotoError: If the operation is hidden, denied, or badly supplied.
        """
        declared_operation_definition = self._operation_definitions_by_name.get(public_tool_name)
        if declared_operation_definition is None or not declared_operation_definition.operation_visibility_predicate():
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL)
        if not declared_operation_definition.operation_allowed_predicate():
            raise AstroPhotoError(ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION)
        library_instance_identifier = self._library_instance_identifier_provider()
        decoded_input_arguments = self._wire_reference_registry.decode_input_references(
            operation_input_arguments,
            library_instance_identifier,
            raw_protocol_fields=declared_operation_definition.raw_protocol_fields,
        )
        validated_operation_input = validate_input_model(
            declared_operation_definition.operation_input_model,
            decoded_input_arguments,
        )
        operation_execution_result = declared_operation_definition.operation_execution_callback(validated_operation_input)
        confirmed_write_receipt = operation_execution_result if isinstance(operation_execution_result, CommittedWriteReceipt) else None
        try:
            raw_output_payload = (
                operation_execution_result.response_metadata_payload
                if isinstance(operation_execution_result, ToolImageResponse)
                else confirmed_write_receipt.confirmed_write_result
                if confirmed_write_receipt
                else operation_execution_result
            )
            validated_output_payload = declared_operation_definition.operation_output_model.model_validate(raw_output_payload)
            serialized_output_payload = validated_output_payload.model_dump(mode="json", by_alias=True, warnings="error")
            encoded_output_payload = self._wire_reference_registry.encode_output_references(
                serialized_output_payload,
                library_instance_identifier,
            )
            return (
                ToolImageResponse(operation_execution_result.image_png_bytes, encoded_output_payload)
                if isinstance(operation_execution_result, ToolImageResponse)
                else encoded_output_payload
            )
        except Exception as output_serialization_error:
            if confirmed_write_receipt:
                raise confirmed_write_receipt.build_receipt_error() from output_serialization_error
            raise


def validate_input_model[T: ProtocolInputModel](input_model_type: type[T], raw_input_mapping: dict[str, object]) -> T:
    """Validate raw MCP arguments against one declared input model.

    Args:
        input_model_type: Input model class declared by the operation.
        raw_input_mapping: Raw argument mapping after reference decoding.

    Returns:
        Validated operation input model.

    Raises:
        AstroPhotoError: If validation fails with only declared public field facts.
    """
    try:
        return input_model_type.model_validate(raw_input_mapping)
    except ValidationError as input_validation_error:
        raise build_validation_failure(input_model_type, input_validation_error) from input_validation_error
