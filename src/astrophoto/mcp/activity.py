"""Short-lived display history for MCP tool calls, scoped to one listener."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock

from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from mcp_types import CallToolRequestParams

from ..core.logging import write_fallback_message
from ..schemas.status import McpClientActivityRecord

MCP_ACTIVITY_RETENTION = timedelta(minutes=30)
MAX_DISPLAY_CLIENTS = 10
ACTIVITY_DEBOUNCE_SECONDS = 0.25


@dataclass
class _TrackedActivityRecord:
    """Track concurrent calls and the last observation of one display name."""

    last_seen_at_utc: datetime
    active_call_count: int = 0


class ClientActivityRegistry(Middleware):
    """Track recent MCP client activity on the host event loop."""

    def __init__(self) -> None:
        """Initialize empty activity state for one listener."""
        self._activity_state_lock = Lock()
        self._recent_activity_by_client: dict[str | None, _TrackedActivityRecord] = {}
        self._is_tracker_closed = False
        self.activity_notify_callback: Callable[[], None] | None = None
        self._pending_notification_timer: asyncio.TimerHandle | None = None

    def _prune_expired_activities(self, current_timestamp_utc: datetime) -> None:
        """Expire idle display groups without losing live calls.

        Args:
            current_timestamp_utc: Current UTC timestamp used for retention checks.
        """
        for client_display_name, recent_activity_record in list(self._recent_activity_by_client.items()):
            if (
                not recent_activity_record.active_call_count
                and current_timestamp_utc - recent_activity_record.last_seen_at_utc >= MCP_ACTIVITY_RETENTION
            ):
                del self._recent_activity_by_client[client_display_name]

    def read_activity_snapshot(self) -> list[McpClientActivityRecord]:
        """Return recent client display groups in reverse observation order."""
        with self._activity_state_lock:
            self._prune_expired_activities(datetime.now(UTC))
            return [
                McpClientActivityRecord(
                    client_display_name=client_display_name,
                    recent_activity_timestamp=recent_activity_record.last_seen_at_utc,
                    is_client_active=recent_activity_record.active_call_count > 0,
                )
                for client_display_name, recent_activity_record in reversed(self._recent_activity_by_client.items())
            ]

    def close_activity_tracker(self) -> None:
        """Clear recent activity and cancel any pending notification."""
        with self._activity_state_lock:
            self._is_tracker_closed = True
            self._recent_activity_by_client.clear()
        if self._pending_notification_timer:
            self._pending_notification_timer.cancel()
            self._pending_notification_timer = None

    def emit_activity_notification(self) -> None:
        """Emit one debounced activity notification through the sanitized boundary."""
        self._pending_notification_timer = None
        if self.activity_notify_callback and not self._is_tracker_closed:
            try:
                self.activity_notify_callback()
            except Exception:
                write_fallback_message("stage=mcp_activity_notify reason=callback_failed")

    def _ensure_client_display_slot_available(self) -> bool:
        """Evict the oldest idle group when the locked display list is full."""
        if len(self._recent_activity_by_client) < MAX_DISPLAY_CLIENTS:
            return True
        for client_display_name, recent_activity_record in self._recent_activity_by_client.items():
            if not recent_activity_record.active_call_count:
                del self._recent_activity_by_client[client_display_name]
                return True
        return False

    def _update_activity_count(self, client_display_name: str | None, call_count_delta: int) -> bool:
        """Count one transition and coalesce notifications on the host loop.

        Args:
            client_display_name: Optional client display group name.
            call_count_delta: Positive on entry and negative on completion.

        Returns:
            Whether the activity transition was recorded.
        """
        with self._activity_state_lock:
            if self._is_tracker_closed:
                return False
            current_timestamp_utc = datetime.now(UTC)
            self._prune_expired_activities(current_timestamp_utc)
            recent_activity_record = self._recent_activity_by_client.pop(client_display_name, None)
            if recent_activity_record is None:
                if call_count_delta < 0 or not self._ensure_client_display_slot_available():
                    return False
                recent_activity_record = _TrackedActivityRecord(current_timestamp_utc)
            recent_activity_record.active_call_count += call_count_delta
            recent_activity_record.last_seen_at_utc = current_timestamp_utc
            self._recent_activity_by_client[client_display_name] = recent_activity_record
        if self.activity_notify_callback and self._pending_notification_timer is None:
            self._pending_notification_timer = asyncio.get_running_loop().call_later(
                ACTIVITY_DEBOUNCE_SECONDS,
                self.emit_activity_notification,
            )
        return True

    async def on_call_tool(
        self, context: MiddlewareContext[CallToolRequestParams], call_next: CallNext[CallToolRequestParams, ToolResult]
    ) -> ToolResult:
        """Record one middleware-managed tool call while preserving its result.

        Args:
            context: Middleware context carrying FastMCP request metadata.
            call_next: Continuation that executes the wrapped tool handler.
        """
        fastmcp_request_context = context.fastmcp_context
        request_context_record = fastmcp_request_context.request_context if fastmcp_request_context is not None else None
        client_parameters_record = request_context_record.session.client_params if request_context_record is not None else None
        # Names are display groups only, never identities for authorization.
        client_display_name = (client_parameters_record.client_info.name.strip() or None) if client_parameters_record else None
        was_activity_recorded = self._update_activity_count(client_display_name, 1)
        try:
            return await call_next(context)
        finally:
            if was_activity_recorded:
                self._update_activity_count(client_display_name, -1)
