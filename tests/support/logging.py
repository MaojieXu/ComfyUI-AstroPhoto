"""Read runtime session logs without exposing storage helpers on production handlers."""

from astrophoto.core.logging import RuntimeLogHandler


def read_session_snapshot(runtime_log_handler: RuntimeLogHandler) -> tuple[str, bytes]:
    """Read the active session log filename and bytes under the handler lock.

    Args:
        runtime_log_handler: Runtime log handler owning the active session log.

    Returns:
        The session log filename and complete encoded session bytes.

    Raises:
        OSError: The runtime log handler has no available session log.
    """
    with runtime_log_handler.lock:
        if not runtime_log_handler.is_session_available:
            raise OSError("Session log unavailable")
        return runtime_log_handler.session_log_path.name, runtime_log_handler.session_log_path.read_bytes()
