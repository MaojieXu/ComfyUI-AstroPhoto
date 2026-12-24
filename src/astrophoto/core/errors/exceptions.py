"""Application failures shared by business services and protocol adapters."""

from collections.abc import Mapping
from dataclasses import dataclass

from .catalog import ApplicationErrorCode


@dataclass(frozen=True, slots=True)
class OperationFailureEvidence:
    """Facts observed at the failure site. Adapters must filter fields before export."""

    stage: str
    reason_code: str
    observed: Mapping[str, object] | None = None


class AstroPhotoError(Exception):
    """Keep details and diagnostics out of the default exception text."""

    def __init__(
        self,
        code: ApplicationErrorCode,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: OperationFailureEvidence | None = None,
    ) -> None:
        """Separate the public error code from details and diagnostic evidence.

        Args:
            code: Stable application error code exposed to protocol adapters.
            details: Optional structured detail mapping exposed only after adapter filtering.
            diagnostic: Optional internal failure evidence used for logs and approved public labels.
        """
        if not isinstance(code, ApplicationErrorCode):
            raise TypeError("code must be an ErrorCode")
        super().__init__(code.value)
        self.code = code
        self.details = details
        self.diagnostic = diagnostic


class StartupConfigurationError(AstroPhotoError):
    """Application startup configuration is invalid."""

    def __init__(
        self,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: OperationFailureEvidence | None = None,
    ) -> None:
        """Classify a configuration failure with optional diagnostic context."""
        super().__init__(ApplicationErrorCode.CONFIGURATION_ERROR, details=details, diagnostic=diagnostic)


class WriteUnconfirmedError(AstroPhotoError):
    """Check the operation outcome before considering another write."""

    def __init__(
        self,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: OperationFailureEvidence | None = None,
    ) -> None:
        """Represent a write whose commit outcome still needs confirmation."""
        super().__init__(ApplicationErrorCode.WRITE_UNCONFIRMED, details=details, diagnostic=diagnostic)
