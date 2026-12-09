"""Diagnostic search and detail tools for the built-in host binding."""

from fastmcp import FastMCP

from ..api.diagnostics import DiagnosticsAPI, GetInput, SearchInput
from ..protocol.annotations import READ


def register_diagnostics(server: FastMCP, api: DiagnosticsAPI) -> None:
    @server.tool(name="diagnostics_search", annotations=READ)
    async def diagnostics_search(since: str | None = None, until: str | None = None,
                                 scope: str = "failures",
                                 source: str | None = None, error_code: str | None = None,
                                 limit: int = 20, cursor: str | None = None) -> dict:
        """List recent diagnostic failures or presented business notifications.

        Omit `since` to search the last 30 minutes; the window may not exceed 14 days.
        Use this when you have no id yet, then call `diagnostics_get` with an `event_id`.

        Args:
            since: Window start as RFC 3339 with a timezone offset.
            until: Window end as RFC 3339 with a timezone offset; defaults to now.
            scope: `failures` for primary failures, `notifications` for notifications
                the frontend actually presented; notifications link to their run ids.
            source: Emitting boundary, for example `host.node` or `mcp.tool`.
            error_code: Stable error code such as `FILE_COPY_FAILED`.
            limit: Page size, 1 to 50.
            cursor: `next_cursor` from the previous page.
        """
        request = SearchInput(since=since, until=until, scope=scope, source=source,
                              error_code=error_code, limit=limit, cursor=cursor)
        result = await api.search(request)
        return _with_hint(result)

    @server.tool(name="diagnostics_get", annotations=READ)
    async def diagnostics_get(kind: str, id: str, node_id: str | None = None,
                              occurred_at: str | None = None, cursor: str | None = None) -> dict:
        """Read one diagnostic chain by an exact id.

        Use `kind="prompt_id"` with the workflow run id, or `kind="operation_id"`
        with a task id. Evidence notes explain any missing receipt or link.

        Args:
            kind: One of `event_id`, `trace_id`, `prompt_id`, `operation_id`, `request_id`,
                `mcp_call_id`, `preview_id`, `siril_run_id`, `siril_result_id`.
            id: The exact identifier to look up.
            node_id: Execution node id, to narrow a `prompt_id` lookup to one node.
            occurred_at: Optional client time hint (RFC 3339) for the original failure.
            cursor: `next_cursor` from the previous page.
        """
        request = GetInput(kind=kind, id=id, node_id=node_id, occurred_at=occurred_at, cursor=cursor)
        return _with_hint(await api.get(request))


def _with_hint(result: dict) -> dict:
    """Add one short next step without changing the host projection."""
    if result.get("next_cursor"):
        hint = "More evidence follows; call again with next_cursor."
    elif result.get("items"):
        hint = "Use diagnostics_get with the event_id of the relevant item."
    elif result.get("status") == "found":
        hint = "Open the referenced task or node detail in the UI for the same events."
    elif result.get("status") in {"no_match", "unverifiable"}:
        hint = "Read evidence_notes before concluding the failure is absent."
    else:
        hint = None
    return {**result, "next_step": hint} if hint else result
