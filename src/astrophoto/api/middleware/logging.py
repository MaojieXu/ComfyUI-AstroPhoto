"""Correlate requests without logging user URLs, bodies or arbitrary headers."""

import asyncio
import re
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4

from ...core.config import RuntimeLoggingSettings
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import bind_log_context, get_module_logger, write_fallback_message

_logger = get_module_logger(__name__)
_TRACE_PARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")


@dataclass(slots=True)
class RequestLog:
    method: str
    action: str
    background: bool
    settings: RuntimeLoggingSettings
    request_id: str = field(default_factory=lambda: str(uuid4()))
    started: float = field(default_factory=monotonic)
    status: int | None = None
    error: AstroPhotoError | None = None
    cancelled: bool = False

    def context(self, traceparent: str):
        match = _TRACE_PARENT.fullmatch(traceparent)
        trace_id = match[1] if match and int(match[1], 16) and int(match[2], 16) else uuid4().hex
        return bind_log_context(request_id=self.request_id, trace_id=trace_id)

    async def finish(self) -> None:
        duration = (monotonic() - self.started) * 1000
        if self.cancelled:
            outcome = "cancelled"
        elif self.status in (401, 403):
            outcome = "denied"
        elif self.status is None or self.status >= 400 or self.error is not None:
            outcome = "failed"
        elif self.status == 101 or (self.background and duration < self.settings.slow_background_request_ms):
            return
        else:
            outcome = "accepted" if self.status == 202 else "succeeded"
        try:
            record = _logger.info
            if outcome == "failed":
                record = _logger.error
            elif outcome == "denied":
                record = _logger.warning
            await asyncio.to_thread(
                record,
                "http.request",
                method=self.method,
                action=self.action,
                http_status=self.status,
                duration_ms=duration,
                outcome=outcome,
                error=self.error,
            )
        except Exception as exc:
            write_fallback_message(f"stage=http_log request_id={self.request_id} exception={type(exc).__name__}")
