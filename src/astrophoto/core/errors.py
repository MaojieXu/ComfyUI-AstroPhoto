"""Errors owned by the Extension, independent of transport and ComfyUI."""

from dataclasses import dataclass, field


class ConfigurationError(ValueError):
    """Invalid application configuration."""


@dataclass(frozen=True, slots=True)
class FailureEvidence:
    """The failure stage and confirmed reason a responsible layer observed.

    ``observed`` carries only allow-listed, non-identifying facts for the
    diagnostic event; business parameters stay in ``StorageError.details``.
    """

    stage: str
    reason_code: str
    observed: dict = field(default_factory=dict)


class StorageError(Exception):
    def __init__(self, code: str, message: str | None = None, *, details: dict | None = None,
                 diagnostic: FailureEvidence | None = None):
        self.code = code
        self.details = details
        self.diagnostic = diagnostic
        super().__init__(message or code)
