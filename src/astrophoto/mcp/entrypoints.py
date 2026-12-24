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
from ..core.errors.exceptions import AstroPhotoError
from ..core.logging import bind_log_context, get_current_request_id, get_module_logger, write_fallback_message
from ..schemas.common import Empty, InputModel
from .discovery import ENTRIES, Catalog, ImageReply, PublicTool, validate
from .recovery import tool_error
from .references import session_scope


class CategoryRequest(InputModel):
    category: str = Field(pattern=r"\S")
    names: list[Annotated[str, Field(pattern=r"\S")]] | None = Field(default=None, min_length=1)
    include_output: bool = False

    @model_validator(mode="after")
    def check_selection(self) -> Self:
        if self.names is None:
            if self.include_output:
                raise PydanticCustomError("names_required", "Output schemas require operation names")
        elif len(set(self.names)) != len(self.names):
            raise PydanticCustomError("duplicate_names", "Operation names must be unique")
        return self


class Call(InputModel):
    name: str = Field(pattern=r"\S")
    arguments: dict[str, object] = Field(default_factory=dict)


async def failure(exc: AstroPhotoError, public_fields: frozenset[str] = frozenset(), operation: str = "") -> ToolResult:
    request_id = get_current_request_id()
    error = tool_error(exc, public_fields, operation)
    try:
        await run_blocking_work(
            lambda: get_module_logger(__name__).warning("mcp.tool_failed", source="mcp", request_id=request_id, error=exc),
            worker_event_source="mcp",
        )
    except Exception as log_error:
        write_fallback_message(f"stage=mcp_tool_log request_id={request_id} exception={type(log_error).__name__}")
    return ToolResult(is_error=True, structured_content={"error": error, "request_id": request_id})


class PublicTools(Middleware):
    async def on_call_tool(
        self, context: MiddlewareContext[CallToolRequestParams], call_next: CallNext[CallToolRequestParams, ToolResult]
    ) -> ToolResult:
        with bind_log_context(request_id=str(uuid4())):
            if context.message.name not in ENTRIES:
                return await failure(AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL))
            ctx = context.fastmcp_context
            # Modern HTTP is sessionless. Its request ID changes on every call.
            scope = None
            if ctx and (request := ctx.request_context) and request.protocol_version not in MODERN_PROTOCOL_VERSIONS:
                scope = ctx.session_id
            token = session_scope.set(scope)
            try:
                return await call_next(context)
            finally:
                session_scope.reset(token)


class Entry(Tool):
    invoke: Callable[[dict[str, object]], str | dict[str, object] | ImageReply] = Field(exclude=True)
    parameter_fields: Callable[[str], frozenset[str]] = Field(exclude=True)

    async def run(self, arguments: dict[str, object]) -> ToolResult:
        try:
            result = await run_blocking_work(lambda: self.invoke(arguments), worker_event_source="mcp")
            if isinstance(result, str):
                return ToolResult(content=result)
            if isinstance(result, ImageReply) and isinstance(result.metadata, dict):
                image = ImageContent(type="image", mime_type="image/png", data=b64encode(result.png).decode("ascii"))
                return ToolResult(content=[image], structured_content=result.metadata)
            return ToolResult(structured_content=result)
        except AstroPhotoError as exc:
            name = arguments.get("name") if self.name == PublicTool.CALL else None
            fields = self.parameter_fields(name) if isinstance(name, str) else frozenset()
            if exc.code == ApplicationErrorCode.INVALID_REQUEST:
                fields = fields.union(self.parameters["properties"])
            return await failure(exc, fields, name if isinstance(name, str) else "")
        except Exception:
            return await failure(AstroPhotoError(ApplicationErrorCode.INTERNAL_ERROR))


def register_entrypoints(server: FastMCP, catalog: Catalog, guide: str) -> None:
    server.add_middleware(PublicTools())

    def usage(args: dict[str, object]) -> str:
        validate(Empty, args)
        categories = ", ".join(item["name"] for item in catalog.available())
        return guide + "\n\n" + ("Available categories: " + categories if categories else "No business operations are available.")

    def categories(args: dict[str, object]) -> dict[str, object]:
        validate(Empty, args)
        return {"categories": catalog.available()}

    def describe(args: dict[str, object]) -> dict[str, object]:
        request = validate(CategoryRequest, args)
        return catalog.describe(request.category, request.names, include_output=request.include_output)

    def call(args: dict[str, object]) -> dict[str, object] | ImageReply:
        data = validate(Call, args)
        return catalog.call(data.name, data.arguments)

    for name, description, model, action in (
        (PublicTool.GUIDE, "Read the guide and current categories.", Empty, usage),
        (PublicTool.CATEGORIES, "List available operation categories.", Empty, categories),
        (
            PublicTool.DESCRIBE,
            "List operation summaries or pass unique names for input schemas. include_output requires names.",
            CategoryRequest,
            describe,
        ),
        (PublicTool.CALL, "Call an available operation with its arguments.", Call, call),
    ):
        server.add_tool(
            Entry(
                name=name,
                description=description,
                parameters=model.model_json_schema(),
                annotations=ToolAnnotations(read_only_hint=name != PublicTool.CALL, open_world_hint=False),
                invoke=action,
                parameter_fields=catalog.parameter_fields,
            )
        )
