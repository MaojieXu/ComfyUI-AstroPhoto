"""The four public protocol tools and their sanitized error boundary."""

from base64 import b64encode
from collections.abc import Callable
from typing import Annotated, Self
from uuid import uuid4

from fastmcp import FastMCP
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import Tool, ToolResult
from mcp_types import CallToolRequestParams, ImageContent, ToolAnnotations
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
from pydantic import Field, model_validator
from pydantic_core import PydanticCustomError

from ..core.concurrency import run_blocking_work
from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..core.logging import bind_log_context, get_current_request_id, get_module_logger, write_fallback_message
from ..schemas.schema_models import EmptyInputModel, ProtocolInputModel
from .discovery import (
    RESERVED_PUBLIC_TOOL_NAMES,
    PublicOperationCatalog,
    PublicToolKind,
    ToolImageResponse,
    validate_input_model,
)
from .recovery import format_tool_error
from .references import mcp_session_scope


class ToolCategoryRequest(ProtocolInputModel):
    """Describe the category tool-list request payload."""

    operation_category_name: str = Field(pattern=r"\S", alias="category")
    requested_operation_names: list[Annotated[str, Field(pattern=r"\S")]] | None = Field(
        default=None,
        min_length=1,
        alias="names",
    )
    should_include_output_schema: bool = Field(default=False, alias="include_output")

    @model_validator(mode="after")
    def validate_category_selection(self) -> Self:
        """Require names for output schemas and reject duplicate names."""
        if self.requested_operation_names is None:
            if self.should_include_output_schema:
                raise PydanticCustomError("names_required", "Output schemas require operation names")
        elif len(set(self.requested_operation_names)) != len(self.requested_operation_names):
            raise PydanticCustomError("duplicate_names", "Operation names must be unique")
        return self


class ToolCallRequest(ProtocolInputModel):
    """Describe one public call_tool request payload."""

    public_operation_name: str = Field(pattern=r"\S", alias="name")
    public_operation_arguments: dict[str, object] = Field(default_factory=dict, alias="arguments")


async def format_tool_failure_result(
    application_failure_error: AstroPhotoError,
    public_field_names: frozenset[str] = frozenset(),
    public_operation_name: str = "",
) -> ToolResult:
    """Build a sanitized MCP tool failure while logging through the worker boundary.

    Args:
        application_failure_error: Application failure to project as a tool error.
        public_field_names: Public input field names permitted in error details.
        public_operation_name: Public operation name used for recovery hints.

    Returns:
        MCP tool result carrying the safe error payload and request ID.
    """
    tool_failure_request_id = get_current_request_id()
    public_error_payload = format_tool_error(application_failure_error, public_field_names, public_operation_name)
    try:
        await run_blocking_work(
            lambda: get_module_logger(__name__).warning(
                "mcp.tool_failed",
                source="mcp",
                request_id=tool_failure_request_id,
                error=application_failure_error,
            ),
            worker_event_source="mcp",
        )
    except Exception as fallback_logging_error:
        write_fallback_message(f"stage=mcp_tool_log request_id={tool_failure_request_id} exception={type(fallback_logging_error).__name__}")
    return ToolResult(
        is_error=True,
        structured_content={"error": public_error_payload, "request_id": tool_failure_request_id},
    )


class PublicToolController(Middleware):
    """Bind request logging context for all public MCP tools."""

    async def on_call_tool(
        self, context: MiddlewareContext[CallToolRequestParams], call_next: CallNext[CallToolRequestParams, ToolResult]
    ) -> ToolResult:
        """Bind request-scoped logging and session references around one tool call.

        Args:
            context: FastMCP middleware context for the current tool call.
            call_next: Continuation that invokes the next middleware or tool.
        """
        with bind_log_context(request_id=str(uuid4())):
            if context.message.name not in RESERVED_PUBLIC_TOOL_NAMES:
                return await format_tool_failure_result(AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL))
            fastmcp_request_context = context.fastmcp_context
            # Modern HTTP is sessionless. Its request ID changes on every call.
            reference_session_scope = None
            if (
                fastmcp_request_context
                and (protocol_request_context := fastmcp_request_context.request_context)
                and protocol_request_context.protocol_version not in MODERN_PROTOCOL_VERSIONS
            ):
                reference_session_scope = fastmcp_request_context.session_id
            session_scope_token = mcp_session_scope.set(reference_session_scope)
            try:
                return await call_next(context)
            finally:
                mcp_session_scope.reset(session_scope_token)


class PublicToolEntry(Tool):
    """Expose one public MCP tool with project-specific invocation handling."""

    request_handler_callback: Callable[[dict[str, object]], str | dict[str, object] | ToolImageResponse] = Field(exclude=True)
    parameter_field_provider: Callable[[str], frozenset[str]] = Field(exclude=True)

    async def run(self, arguments: dict[str, object]) -> ToolResult:
        """Invoke one public tool and sanitize its failure response.

        Args:
            arguments: Raw public tool arguments supplied by FastMCP.
        """
        try:
            tool_execution_result = await run_blocking_work(
                lambda: self.request_handler_callback(arguments),
                worker_event_source="mcp",
            )
            if isinstance(tool_execution_result, str):
                return ToolResult(content=tool_execution_result)
            if isinstance(tool_execution_result, ToolImageResponse) and isinstance(tool_execution_result.response_metadata_payload, dict):
                tool_image_content = ImageContent(
                    type="image",
                    mime_type="image/png",
                    data=b64encode(tool_execution_result.image_png_bytes).decode("ascii"),
                )
                return ToolResult(
                    content=[tool_image_content],
                    structured_content=tool_execution_result.response_metadata_payload,
                )
            return ToolResult(structured_content=tool_execution_result)
        except AstroPhotoError as application_failure_error:
            raw_operation_name = arguments.get("name") if self.name == PublicToolKind.CALL else None
            if isinstance(raw_operation_name, str):
                requested_operation_name = raw_operation_name
                declared_public_fields = self.parameter_field_provider(requested_operation_name)
            else:
                requested_operation_name = ""
                declared_public_fields = frozenset()
            if application_failure_error.application_error_code == ApplicationErrorCode.INVALID_REQUEST:
                declared_public_fields = declared_public_fields.union(self.parameters["properties"])
            return await format_tool_failure_result(
                application_failure_error,
                declared_public_fields,
                requested_operation_name,
            )
        except Exception:
            return await format_tool_failure_result(
                AstroPhotoError(
                    ApplicationErrorCode.INTERNAL_ERROR,
                    failure_diagnostic_evidence=OperationFailureEvidence("execute_tool", "unexpected_exception"),
                )
            )


def register_public_entrypoints(
    fastmcp_server_instance: FastMCP,
    public_operation_catalog: PublicOperationCatalog,
    management_guide_text: str,
) -> None:
    """Register the four public MCP tools on one FastMCP server.

    Args:
        fastmcp_server_instance: FastMCP server receiving the public entries.
        public_operation_catalog: Declared operation catalog exposed by the tools.
        management_guide_text: Validated management guide body returned by usage_guide.
    """
    fastmcp_server_instance.add_middleware(PublicToolController())

    def read_usage_guide(raw_operation_arguments: dict[str, object]) -> str:
        """Validate guide arguments and append visible category names.

        Args:
            raw_operation_arguments: Public tool arguments supplied by the caller.

        Returns:
            Management guide text with current category names.
        """
        validate_input_model(EmptyInputModel, raw_operation_arguments)
        visible_category_records = public_operation_catalog.list_available_categories()
        available_categories_text = ", ".join(
            category_description_record["name"] for category_description_record in visible_category_records
        )
        return (
            management_guide_text
            + "\n\n"
            + (
                "Available categories: " + available_categories_text
                if available_categories_text
                else "No business operations are available."
            )
        )

    def list_operation_categories(raw_operation_arguments: dict[str, object]) -> dict[str, object]:
        """Validate empty arguments and return visible operation categories.

        Args:
            raw_operation_arguments: Public tool arguments supplied by the caller.

        Returns:
            Mapped visible category descriptions.
        """
        validate_input_model(EmptyInputModel, raw_operation_arguments)
        return {"categories": public_operation_catalog.list_available_categories()}

    def describe_category_tools(raw_operation_arguments: dict[str, object]) -> dict[str, object]:
        """Validate category selection and describe requested operations.

        Args:
            raw_operation_arguments: Public tool arguments supplied by the caller.

        Returns:
            Category summaries or selected tool definitions.
        """
        category_operation_request = validate_input_model(ToolCategoryRequest, raw_operation_arguments)
        return public_operation_catalog.describe_category_operations(
            category_operation_request.operation_category_name,
            category_operation_request.requested_operation_names,
            should_include_output_schema=category_operation_request.should_include_output_schema,
        )

    def invoke_catalog_operation(raw_operation_arguments: dict[str, object]) -> dict[str, object] | ToolImageResponse:
        """Validate a call_tool request and invoke the declared operation.

        Args:
            raw_operation_arguments: Public tool arguments supplied by the caller.

        Returns:
            Declared operation output payload or image response.
        """
        tool_call_request = validate_input_model(ToolCallRequest, raw_operation_arguments)
        return public_operation_catalog.invoke_declared_operation(
            tool_call_request.public_operation_name,
            tool_call_request.public_operation_arguments,
        )

    for public_tool_kind, tool_description_text, tool_input_model, tool_action_handler in (
        (
            PublicToolKind.GUIDE,
            "Read the guide and current categories.",
            EmptyInputModel,
            read_usage_guide,
        ),
        (
            PublicToolKind.CATEGORIES,
            "List available operation categories.",
            EmptyInputModel,
            list_operation_categories,
        ),
        (
            PublicToolKind.DESCRIBE,
            "List operation summaries or pass unique names for input schemas. include_output requires names.",
            ToolCategoryRequest,
            describe_category_tools,
        ),
        (
            PublicToolKind.CALL,
            "Call an available operation with its arguments.",
            ToolCallRequest,
            invoke_catalog_operation,
        ),
    ):
        fastmcp_server_instance.add_tool(
            PublicToolEntry(
                name=public_tool_kind,
                description=tool_description_text,
                parameters=tool_input_model.model_json_schema(),
                annotations=ToolAnnotations(
                    read_only_hint=public_tool_kind != PublicToolKind.CALL,
                    open_world_hint=False,
                ),
                request_handler_callback=tool_action_handler,
                parameter_field_provider=public_operation_catalog.get_parameter_field_names,
            )
        )
