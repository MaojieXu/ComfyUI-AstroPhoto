"""Correlate requests without logging user URLs, bodies or arbitrary headers."""

import asyncio
import re
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4

from ...core.config import RuntimeLoggingSettings
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import bind_log_context, get_module_logger, write_fallback_message

_http_request_logger = get_module_logger(__name__)
TRACE_PARENT_HEADER_PATTERN = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")


@dataclass(slots=True)
class HttpRequestLog:
    """Collect safe correlation, status, and timing data for one HTTP request."""

    request_method_name: str
    route_action_name: str
    is_background_poll_request: bool
    logging_policy_settings: RuntimeLoggingSettings
    request_correlation_id: str = field(default_factory=lambda: str(uuid4()))
    request_start_monotonic_seconds: float = field(default_factory=monotonic)
    response_http_status: int | None = None
    request_failure_error: AstroPhotoError | None = None
    is_request_cancelled: bool = False

    def bind_trace_log_context(self, traceparent_header_value: str) -> AbstractContextManager[None]:
        """Bind request and trace identifiers for structured child logs.

        Args:
            traceparent_header_value: Incoming W3C traceparent header text.

        Returns:
            Context manager binding safe correlation identifiers.
        """
        traceparent_header_match = TRACE_PARENT_HEADER_PATTERN.fullmatch(traceparent_header_value)
        trace_correlation_id = (
            traceparent_header_match[1]
            if traceparent_header_match and int(traceparent_header_match[1], 16) and int(traceparent_header_match[2], 16)
            else uuid4().hex
        )
        return bind_log_context(
            request_id=self.request_correlation_id,
            trace_id=trace_correlation_id,
        )

    async def finish_request_log(self) -> None:
        """Write or suppress the final structured request log record."""
        request_duration_ms = (monotonic() - self.request_start_monotonic_seconds) * 1000
        if self.is_request_cancelled:
            request_log_outcome = "cancelled"
        elif self.response_http_status in (401, 403):
            request_log_outcome = "denied"
        elif self.response_http_status is None or self.response_http_status >= 400 or self.request_failure_error is not None:
            request_log_outcome = "failed"
        elif self.response_http_status == 101 or (
            self.is_background_poll_request and request_duration_ms < self.logging_policy_settings.slow_background_request_ms
        ):
            return
        else:
            request_log_outcome = "accepted" if self.response_http_status == 202 else "succeeded"
        try:
            structured_log_writer = _http_request_logger.info
            if request_log_outcome == "failed":
                structured_log_writer = _http_request_logger.error
            elif request_log_outcome == "denied":
                structured_log_writer = _http_request_logger.warning
            await asyncio.to_thread(
                structured_log_writer,
                "http.request",
                method=self.request_method_name,
                action=self.route_action_name,
                http_status=self.response_http_status,
                duration_ms=request_duration_ms,
                outcome=request_log_outcome,
                error=self.request_failure_error,
            )
        except Exception as logging_failure_error:
            write_fallback_message(
                f"stage=http_log request_id={self.request_correlation_id} exception={type(logging_failure_error).__name__}"
            )
