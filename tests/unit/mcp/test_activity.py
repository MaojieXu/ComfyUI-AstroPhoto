"""Activity notification timing and failure isolation for MCP."""

import asyncio

from tests.support.mcp import build_activity_context, complete_activity_request

from astrophoto.mcp.activity import ClientActivityRegistry


def test_activity_notify_failure_keeps_debounce_timer_usable(monkeypatch, capsys):
    from astrophoto.mcp import activity as activity_middleware_module

    monkeypatch.setattr(activity_middleware_module, "ACTIVITY_DEBOUNCE_SECONDS", 0.02)
    client_activity_tracker = ClientActivityRegistry()
    notification_attempt_records = []

    def raise_activity_notification_error():
        """Record the notification attempt and raise an error containing private text."""
        notification_attempt_records.append("failed")
        raise RuntimeError("private-value")

    client_activity_tracker.activity_notify_callback = raise_activity_notification_error

    async def verify_activity_notification_recovery():
        """Check fallback logging and timer reuse after a notify exception."""

        await client_activity_tracker.on_call_tool(build_activity_context(), complete_activity_request)
        await asyncio.sleep(0.05)
        assert notification_attempt_records == ["failed"]
        client_activity_tracker.activity_notify_callback = lambda: notification_attempt_records.append("recovered")
        await client_activity_tracker.on_call_tool(build_activity_context(), complete_activity_request)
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

        await asyncio.gather(*(client_activity_tracker.on_call_tool(build_activity_context(), complete_activity_request) for _ in range(3)))
        assert notification_attempt_records == []
        await asyncio.sleep(0.08)
        assert notification_attempt_records == ["notified"]

    asyncio.run(verify_activity_debounce())


def test_activity_close_cancels_pending_notification(monkeypatch):
    from astrophoto.mcp import activity as activity_middleware_module

    monkeypatch.setattr(activity_middleware_module, "ACTIVITY_DEBOUNCE_SECONDS", 0)
    client_activity_tracker = ClientActivityRegistry()
    notification_attempt_records = []
    client_activity_tracker.activity_notify_callback = lambda: notification_attempt_records.append("notified")

    async def verify_activity_close():
        """Check closing prevents a pending activity notification."""

        await client_activity_tracker.on_call_tool(build_activity_context(), complete_activity_request)
        client_activity_tracker.close_activity_tracker()
        timer_queue_processed_event = asyncio.Event()
        asyncio.get_running_loop().call_later(0, timer_queue_processed_event.set)
        await asyncio.wait_for(timer_queue_processed_event.wait(), 1)
        assert notification_attempt_records == []

    asyncio.run(verify_activity_close())
