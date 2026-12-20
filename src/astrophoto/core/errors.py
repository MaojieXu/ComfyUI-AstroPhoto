"""Application failures shared by business services and protocol adapters."""

from collections.abc import Mapping
from dataclasses import dataclass

from .error_catalog import ErrorCode


@dataclass(frozen=True, slots=True)
class FailureEvidence:
    """Facts observed at the failure site. Adapters must filter fields before export."""

    stage: str
    reason_code: str
    observed: Mapping[str, object] | None = None


class AstroPhotoError(Exception):
    """Keep details and diagnostics out of the default exception text."""

    def __init__(
        self,
        code: ErrorCode,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: FailureEvidence | None = None,
    ) -> None:
        if not isinstance(code, ErrorCode):
            raise TypeError("code must be an ErrorCode")
        super().__init__(code.value)
        self.code = code
        self.details = details
        self.diagnostic = diagnostic


class ConfigurationError(AstroPhotoError):
    """Application startup configuration is invalid."""

    def __init__(
        self,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: FailureEvidence | None = None,
    ) -> None:
        super().__init__(ErrorCode.CONFIGURATION_ERROR, details=details, diagnostic=diagnostic)


class WriteUnconfirmedError(AstroPhotoError):
    """Check the operation outcome before considering another write."""

    def __init__(
        self,
        *,
        details: Mapping[str, object] | None = None,
        diagnostic: FailureEvidence | None = None,
    ) -> None:
        super().__init__(ErrorCode.WRITE_UNCONFIRMED, details=details, diagnostic=diagnostic)
