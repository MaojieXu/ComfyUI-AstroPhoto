"""Local structlog bindings. No root handlers or process-wide structlog configuration."""

import logging
from threading import RLock
from typing import Never
from uuid import UUID

from structlog import DropEvent
from structlog.stdlib import BoundLogger, filter_by_level

from ..config import RuntimeAppSettings
from .processors import render_log_event
from .session import RuntimeLogHandler

_runtime_session_logger = logging.getLogger("astrophoto.session")
_runtime_session_logger.setLevel(logging.INFO)
_runtime_session_logger.propagate = False
_logger_setup_lock = RLock()


def _get_attached_log_handler() -> RuntimeLogHandler | None:
    """Return the most recently attached runtime session handler, if any."""
    return next(
        (
            registered_log_handler
            for registered_log_handler in reversed(_runtime_session_logger.handlers)
            if isinstance(registered_log_handler, RuntimeLogHandler)
        ),
        None,
    )


def _dispatch_log_event(runtime_session_logger: logging.Logger, log_method_name: str, log_event_fields: dict[str, object]) -> Never:
    """Route one event to the active runtime handler and stop further structlog processing.

    Args:
        runtime_session_logger: Private logger used to construct the session record.
        log_method_name: Structlog method name converted into a logging level name.
        log_event_fields: Event name, source and diagnostic fields to render and filter.
    """
    active_log_handler = _get_attached_log_handler()
    if active_log_handler is not None:
        log_level_name = "ERROR" if log_method_name == "exception" else log_method_name.upper()
        encoded_log_bytes = render_log_event(log_level_name, log_event_fields, active_log_handler.application_runtime_id)
        if encoded_log_bytes is not None:
            # Keep the selected destination even if it was detached during rendering.
            runtime_log_record = runtime_session_logger.makeRecord(
                runtime_session_logger.name,
                logging.getLevelNamesMapping()[log_level_name],
                "",
                0,
                encoded_log_bytes,
                (),
                None,
                extra={"astrophoto_session": active_log_handler},
            )
            active_log_handler.handle(runtime_log_record)
    # Stop propagation even when no handler was attached or rendering failed.
    raise DropEvent


def get_module_logger(source_module_name: str) -> BoundLogger:
    """Return a module logger that follows the currently configured session."""
    return BoundLogger(_runtime_session_logger, [filter_by_level, _dispatch_log_event], {"module": source_module_name})


def configure_runtime_logging(runtime_app_settings: RuntimeAppSettings, application_runtime_id: str) -> RuntimeLogHandler:
    """Attach exactly one handler to the private application logger.

    Args:
        runtime_app_settings: Runtime settings providing the library root and logging policy.
        application_runtime_id: Runtime identifier parsed once into the UUID used by the session handler.
    """
    runtime_log_dir = runtime_app_settings.library_root_path / "logs"
    application_runtime_uuid = UUID(application_runtime_id)
    with _logger_setup_lock:
        previous_log_handler = _get_attached_log_handler()
        if (
            previous_log_handler
            and previous_log_handler.application_runtime_id == str(application_runtime_uuid)
            and previous_log_handler.session_log_path.parent == runtime_log_dir
        ):
            return previous_log_handler
        replacement_log_handler = RuntimeLogHandler(
            runtime_log_dir,
            application_runtime_uuid,
            session_log_settings=runtime_app_settings.runtime_system_settings.runtime_logging_settings,
            parent_session_logger=_runtime_session_logger,
        )
        if previous_log_handler and previous_log_handler.is_session_available and not replacement_log_handler.is_session_available:
            replacement_log_handler.close()
            raise OSError("Cannot replace the active session log")
        _runtime_session_logger.addHandler(replacement_log_handler)
        if previous_log_handler:
            previous_log_handler.close()
        replacement_log_handler.prune_log_history()
        return replacement_log_handler
