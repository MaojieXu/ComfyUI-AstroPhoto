"""Activity notification timing and failure isolation for MCP."""

import asyncio
from types import SimpleNamespace

from astrophoto.mcp.activity import ClientActivityRegistry


def build_client_context(
    client_display_name="Example",
    client_version_text="1",
    *,
    transport_session_identifier="not-public",
):
    """Build the minimal middleware context consumed by activity tracking."""
    return SimpleNamespace(
        fastmcp_context=SimpleNamespace(
            request_context=SimpleNamespace(
                session=SimpleNamespace(
                    client_params=SimpleNamespace(client_info=SimpleNamespace(name=client_display_name, version=client_version_text))
                    if client_display_name is not None
                    else None
                )
            ),
            session_id=transport_session_identifier,
        )
    )


def test_activity_notify_failure_keeps_debounce_timer_usable(monkeypatch, capsys):
    from astrophoto.mcp import activity as activity_middleware_module

    monkeypatch.setattr(activity_middleware_module, "ACTIVITY_DEBOUNCE_SECONDS", 0.02)
    client_activity_tracker = ClientActivityRegistry()
    notification_attempt_records = []

    def notify_activity_failure():
        """Raise a private notification failure for the fallback boundary."""
        notification_attempt_records.append("failed")
        raise RuntimeError("private-value")

    client_activity_tracker.activity_notify_callback = notify_activity_failure

    async def verify_activity_notification_recovery():
        """Check fallback logging and timer reuse after a notify exception."""

        async def complete_tool_request(_):
            """Complete one synthetic tool call."""
            return None

        await client_activity_tracker.on_call_tool(build_client_context(), complete_tool_request)
        await asyncio.sleep(0.05)
        assert notification_attempt_records == ["failed"]
        client_activity_tracker.activity_notify_callback = lambda: notification_attempt_records.append("recovered")
        await client_activity_tracker.on_call_tool(build_client_context(), complete_tool_request)
        await asyncio.sleep(0.05)
        assert notification_attempt_records == ["failed", "recovered"]

    asyncio.run(verify_activity_notification_recovery())
    fallback_diagnostic_output = capsys.readouterr().err
    assert "stage=mcp_activity_notify" in fallback_diagnostic_output
    assert "private-value" not in fallback_diagnostic_output


def test_activity_notify_coalesces_calls_within_debounce_interval(monkeypatch):
    from astrophoto.mcp import activity as activity_middleware_module

    monkeypatch.setattr(activity_middleware_module, "ACTIVITY_DEBOUNCE_SECONDS", 0.04)
    client_activity_tracker = ClientActivityRegistry()
    notification_attempt_records = []
    client_activity_tracker.activity_notify_callback = lambda: notification_attempt_records.append("notified")

    async def verify_activity_debounce():
        """Check rapid completed calls produce one debounced notification."""

        async def complete_tool_request(_):
            """Complete one synthetic tool call."""
            return None

        await asyncio.gather(*(client_activity_tracker.on_call_tool(build_client_context(), complete_tool_request) for _ in range(3)))
        assert notification_attempt_records == []
        await asyncio.sleep(0.08)
        assert notification_attempt_records == ["notified"]

    asyncio.run(verify_activity_debounce())


def test_activity_close_cancels_pending_notification(monkeypatch):
    from astrophoto.mcp import activity as activity_middleware_module

    monkeypatch.setattr(activity_middleware_module, "ACTIVITY_DEBOUNCE_SECONDS", 0.04)
    client_activity_tracker = ClientActivityRegistry()
    notification_attempt_records = []
    client_activity_tracker.activity_notify_callback = lambda: notification_attempt_records.append("notified")

    async def verify_activity_close():
        """Check closing prevents a pending activity notification."""

        async def complete_tool_request(_):
            """Complete one synthetic tool call."""
            return None

        await client_activity_tracker.on_call_tool(build_client_context(), complete_tool_request)
        client_activity_tracker.close_activity_tracker()
        await asyncio.sleep(0.08)
        assert notification_attempt_records == []

    asyncio.run(verify_activity_close())
