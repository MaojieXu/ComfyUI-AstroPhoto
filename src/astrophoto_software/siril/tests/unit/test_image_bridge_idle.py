"""Verify idle CLI cleanup without starting Siril."""

from unittest.mock import Mock

from astrophoto_software.siril.adapter import session


def test_idle_session_timer_ignores_stale_callbacks_and_closes_current_session(monkeypatch):
    scheduled_idle_timers = []

    def create_idle_timer(idle_timeout_seconds, idle_close_callback):
        """Capture a timer without starting a background thread.

        Args:
            idle_timeout_seconds: Time the CLI may remain idle.
            idle_close_callback: Cleanup callback for this idle generation.
        """
        assert idle_timeout_seconds == 60
        idle_timer_stub = Mock()
        idle_timer_stub.idle_close_callback = idle_close_callback
        scheduled_idle_timers.append(idle_timer_stub)
        return idle_timer_stub

    monkeypatch.setattr(session.threading, "Timer", create_idle_timer)
    active_siril_session = session._SirilCommandPipeSession(None, (0, 0, 0, 0), None)
    monkeypatch.setattr(active_siril_session, "close_pipe_resources", Mock())
    monkeypatch.setattr(session, "_SHARED_PIPE_SESSION_SLOTS", [active_siril_session])
    active_siril_session.schedule_idle_shutdown()
    active_siril_session.schedule_idle_shutdown()
    scheduled_idle_timers[0].idle_close_callback()
    active_siril_session.close_pipe_resources.assert_not_called()
    scheduled_idle_timers[1].idle_close_callback()
    active_siril_session.close_pipe_resources.assert_called_once()
    assert session._SHARED_PIPE_SESSION_SLOTS[0] is None
