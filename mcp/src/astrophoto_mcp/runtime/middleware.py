"""Bind each business tool call to the intended AstroPhoto instance."""

import asyncio
import logging

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware

from ..clients.errors import ImportTaskError
from .target import active_target

logger = logging.getLogger(__name__)


class TargetMiddleware(Middleware):
    def __init__(self, target):
        self.target = target

    async def resolve_binding(self, name, args):
        if name == "library_import_status":
            task = args.get("task")
            if not isinstance(task, str):
                raise ToolError("INVALID_TASK: provide the import task number")
            origins = await asyncio.to_thread(self.target.tasks.query, task)
            if not origins:
                raise ToolError("TASK_ORIGIN_UNKNOWN: import task has no saved origin")
            if len(origins) != 1:
                raise ToolError("TASK_ORIGIN_AMBIGUOUS: use the explicitly configured original host")
            url, identity = origins[0]
            if not await self.target.probe(url) or self.target.identities.get(url) != identity:
                candidates = await self.target.discover(required_identity=identity)
                matches = [candidate for candidate in candidates if self.target.identities[candidate] == identity]
                if len(matches) != 1:
                    raise ToolError("TASK_ORIGIN_UNAVAILABLE: the original AstroPhoto instance is unavailable")
                url = matches[0]
        else:
            url = await self.target.choose()
            identity = self.target.identities[url]
        return url, identity

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        if name in {"connection_status", "connection_select"}:
            async with self.target.lock:
                return await call_next(context)
        if name in {"version", "list_tool_categories", "list_category_tools", "call_tool"}:
            return await call_next(context)
        async with self.target.lock:
            url, identity = await self.resolve_binding(name, context.message.arguments or {})
        token = active_target.set((url, identity))
        try:
            result = await call_next(context)
            data = getattr(result, "structured_content", None)
            if name in {"library_import", "library_add_subframes"} and isinstance(data, dict):
                if isinstance(data.get("task"), str):
                    try:
                        await asyncio.to_thread(self.target.tasks.query, data["task"], (url, identity))
                    except ToolError as origin_error:
                        raise ToolError(f"TASK_ORIGIN_STORAGE_ERROR: import accepted task={data['task']}; "
                                        "query the original host before retrying") from origin_error
                    except Exception as origin_error:
                        logger.exception("Unexpected failure recording import task origin")
                        raise ToolError(f"INTERNAL_ERROR: import accepted task={data['task']}; "
                                        "query the original host before retrying") from origin_error
            return result
        except ImportTaskError as exc:
            if name not in {"library_import", "library_add_subframes"}:
                raise
            try:
                await asyncio.to_thread(self.target.tasks.query, exc.task, (url, identity))
            except ToolError as origin_error:
                raise ToolError(f"{exc} TASK_ORIGIN_STORAGE_ERROR: task origin could not be saved; "
                                "query the original host explicitly") from origin_error
            except Exception as origin_error:
                logger.exception("Unexpected failure recording unscheduled import task origin")
                raise ToolError(f"{exc} INTERNAL_ERROR: task origin could not be saved; "
                                "query the original host explicitly") from origin_error
            raise
        finally:
            active_target.reset(token)
