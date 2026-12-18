"""The four public protocol tools and their sanitized error boundary."""

import re
from collections.abc import Callable
from uuid import uuid4

from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware
from fastmcp.tools import Tool, ToolResult
from pydantic import Field

from ..core.concurrency import run_blocking
from ..core.error_catalog import ErrorCode
from ..core.error_details import PUBLIC_TOKEN, public_reference
from ..core.errors import AstroPhotoError
from ..core.logging import fallback, get_logger
from ..schemas.common import Empty, InputModel
from .discovery import ENTRIES, Catalog, PublicTool, validate


class CategoryRequest(InputModel):
    category: str = Field(pattern=r"\S")


class Call(InputModel):
    name: str = Field(pattern=r"\S")
    arguments: dict[str, object] = Field(default_factory=dict)


async def failure(exc: AstroPhotoError) -> ToolResult:
    request_id = str(uuid4())
    code = exc.code.value
    error: dict[str, object] = {"code": code, "message": code}
    if exc.code == ErrorCode.WRITE_UNCONFIRMED and exc.details:
        if reference := public_reference(exc.details):
            error["details"] = reference
    elif exc.code == ErrorCode.INVALID_REQUEST and exc.details:
        details = {}
        for key in ("field", "validation_type"):
            value = exc.details.get(key)
            if isinstance(value, str) and PUBLIC_TOKEN.fullmatch(value):
                details[key] = value
        if details:
            error["details"] = details
    if exc.diagnostic:
        for key, value in (("stage", exc.diagnostic.stage), ("reason_code", exc.diagnostic.reason_code)):
            if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", value):
                error[key] = value
    try:
        await run_blocking(
            lambda: get_logger(__name__).warning("mcp.tool_failed", source="mcp", request_id=request_id, error=exc), source="mcp"
        )
    except Exception as log_error:
        fallback(f"stage=mcp_tool_log request_id={request_id} exception={type(log_error).__name__}")
    return ToolResult(is_error=True, structured_content={"error": error, "request_id": request_id})


class PublicTools(Middleware):
    async def on_call_tool(self, context, call_next) -> ToolResult:
        if context.message.name not in ENTRIES:
            return await failure(AstroPhotoError(ErrorCode.UNKNOWN_TOOL))
        return await call_next(context)


class Entry(Tool):
    invoke: Callable[[dict[str, object]], str | dict[str, object]] = Field(exclude=True)

    async def run(self, arguments: dict[str, object]) -> ToolResult:
        try:
            result = await run_blocking(lambda: self.invoke(arguments), source="mcp")
            if isinstance(result, str):
                return ToolResult(content=result)
            return ToolResult(structured_content=result)
        except AstroPhotoError as exc:
            return await failure(exc)
        except Exception:
            return await failure(AstroPhotoError(ErrorCode.INTERNAL_ERROR))


def register_entrypoints(server: FastMCP, catalog: Catalog, guide: str) -> None:
    server.add_middleware(PublicTools())

    def usage(args):
        validate(Empty, args)
        categories = ", ".join(item["name"] for item in catalog.available())
        return guide + "\n\n" + ("Available categories: " + categories if categories else "No business operations are available.")

    def categories(args):
        validate(Empty, args)
        return {"categories": catalog.available()}

    def describe(args):
        return catalog.describe(validate(CategoryRequest, args).category)

    def call(args):
        data = validate(Call, args)
        return catalog.call(data.name, data.arguments)

    for name, description, model, action in (
        (PublicTool.GUIDE, "Read the guide and current categories.", Empty, usage),
        (PublicTool.CATEGORIES, "List available operation categories.", Empty, categories),
        (PublicTool.DESCRIBE, "Inspect a category and its operation schemas.", CategoryRequest, describe),
        (PublicTool.CALL, "Call an available operation with its arguments.", Call, call),
    ):
        server.add_tool(
            Entry(
                name=name,
                description=description,
                parameters=model.model_json_schema(),
                annotations={"readOnlyHint": name != PublicTool.CALL, "openWorldHint": False},
                invoke=action,
            )
        )
