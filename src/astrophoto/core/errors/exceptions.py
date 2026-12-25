"""Application failures shared by business services and protocol adapters."""

from collections.abc import Mapping
from dataclasses import dataclass

from .catalog import ApplicationErrorCode


@dataclass(frozen=True, slots=True)
class OperationFailureEvidence:
    """Facts observed at the failure site. Adapters must filter fields before export."""

    failure_observation_stage: str
    failure_reason_code: str
    observed_failure_facts: Mapping[str, object] | None = None


class AstroPhotoError(Exception):
    """Keep details and diagnostics out of the default exception text."""

    def __init__(
        self,
        application_error_code: ApplicationErrorCode,
        *,
        public_error_details: Mapping[str, object] | None = None,
        failure_diagnostic_evidence: OperationFailureEvidence | None = None,
    ) -> None:
        """Separate the public error code from details and diagnostic evidence.

        Args:
            application_error_code: Stable application error code exposed to protocol adapters.
            public_error_details: Optional structured detail mapping exposed only after adapter filtering.
            failure_diagnostic_evidence: Optional internal failure evidence used for logs and approved public labels.
        """
        if not isinstance(application_error_code, ApplicationErrorCode):
            raise TypeError("application_error_code must be an ApplicationErrorCode")
        super().__init__(application_error_code.value)
        self.application_error_code = application_error_code
        self.public_error_details = public_error_details
        self.failure_diagnostic_evidence = failure_diagnostic_evidence


class StartupConfigurationError(AstroPhotoError):
    """Application startup configuration is invalid."""

    def __init__(
        self,
        *,
        public_error_details: Mapping[str, object] | None = None,
        failure_diagnostic_evidence: OperationFailureEvidence | None = None,
    ) -> None:
        """Classify a configuration failure with optional diagnostic context."""
        super().__init__(
            ApplicationErrorCode.CONFIGURATION_ERROR,
            public_error_details=public_error_details,
            failure_diagnostic_evidence=failure_diagnostic_evidence,
        )


class WriteUnconfirmedError(AstroPhotoError):
    """Check the operation outcome before considering another write."""

    def __init__(
        self,
        *,
        public_error_details: Mapping[str, object] | None = None,
        failure_diagnostic_evidence: OperationFailureEvidence | None = None,
    ) -> None:
        """Represent a write whose commit outcome still needs confirmation."""
        super().__init__(
            ApplicationErrorCode.WRITE_UNCONFIRMED,
            public_error_details=public_error_details,
            failure_diagnostic_evidence=failure_diagnostic_evidence,
        )
