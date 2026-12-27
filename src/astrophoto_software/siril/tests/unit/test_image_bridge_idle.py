"""Verify idle worker cleanup without starting Siril."""

from unittest.mock import Mock

from astrophoto_software.siril.adapter import image_bridge


def test_idle_worker_timer_ignores_stale_callbacks_and_closes_current_session(monkeypatch):
    scheduled_idle_timers = []

    def create_idle_timer(idle_timeout_seconds, idle_close_callback):
        """Capture a timer without starting a background thread.

        Args:
            idle_timeout_seconds: Time the worker may remain idle.
            idle_close_callback: Cleanup callback for this idle generation.
        """
        idle_timer_stub = Mock()
        idle_timer_stub.idle_close_callback = idle_close_callback
        scheduled_idle_timers.append(idle_timer_stub)
        return idle_timer_stub

    monkeypatch.setattr(image_bridge.threading, "Timer", create_idle_timer)
    image_exchange_adapter = image_bridge.SirilImageExchangeAdapter()
    image_exchange_adapter.siril_pipe_session = Mock()
    active_siril_session = image_exchange_adapter.siril_pipe_session
    image_exchange_adapter._schedule_idle_worker_close()
    image_exchange_adapter._schedule_idle_worker_close()
    scheduled_idle_timers[0].idle_close_callback()
    active_siril_session.close_pipe_resources.assert_not_called()
    scheduled_idle_timers[1].idle_close_callback()
    active_siril_session.close_pipe_resources.assert_called_once()
    assert image_exchange_adapter.siril_pipe_session is None
