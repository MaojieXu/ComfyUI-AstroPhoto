"""Local structlog bindings. No root handlers or process-wide structlog configuration."""

import logging
from threading import RLock
from typing import Never
from uuid import UUID

from structlog import DropEvent
from structlog.stdlib import BoundLogger, filter_by_level

from ..config import AppSettings
from .processors import render_event
from .session import SessionLog

_logger = logging.getLogger("astrophoto.session")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_lock = RLock()


def _active() -> SessionLog | None:
    return next((handler for handler in reversed(_logger.handlers) if isinstance(handler, SessionLog)), None)


def _dispatch(logger: logging.Logger, method: str, fields: dict[str, object]) -> Never:
    session = _active()
    if session is not None:
        level = "ERROR" if method == "exception" else method.upper()
        line = render_event(level, fields, session.runtime_id)
        if line is not None:
            # Keep the selected destination even if it was detached during rendering.
            record = logger.makeRecord(
                logger.name, logging.getLevelNamesMapping()[level], "", 0, line, (), None, extra={"astrophoto_session": session}
            )
            session.handle(record)
    # This terminal processor already delivered the event. Do not dispatch it again.
    raise DropEvent


def get_logger(name: str) -> BoundLogger:
    """Return a module logger that follows the currently configured session."""
    return BoundLogger(_logger, [filter_by_level, _dispatch], {"module": name})


def configure_logging(settings: AppSettings, runtime_id: str) -> SessionLog:
    """Attach exactly one handler to the private application logger."""
    directory = settings.data_home / "logs"
    runtime_id = str(UUID(runtime_id))
    with _lock:
        previous = _active()
        if previous and previous.runtime_id == runtime_id and previous.path.parent == directory:
            return previous
        session = SessionLog(directory, runtime_id, settings=settings.logging, owner=_logger)
        if previous and previous.available and not session.available:
            session.close()
            raise OSError("Cannot replace the active session log")
        _logger.addHandler(session)
        if previous:
            previous.close()
        session.prune_history()
        return session
