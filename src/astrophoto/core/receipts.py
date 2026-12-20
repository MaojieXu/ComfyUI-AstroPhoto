"""Confirmed writes carry a lookup reference through response projection."""

from collections.abc import Mapping
from dataclasses import dataclass

from .errors import FailureEvidence, WriteUnconfirmedError


@dataclass(frozen=True, slots=True)
class Committed:
    """Explicit service confirmation for writes whose response can require reconciliation."""

    result: object
    reference: Mapping[str, str | int]

    def invalid_receipt(self) -> WriteUnconfirmedError:
        return WriteUnconfirmedError(details=self.reference, diagnostic=FailureEvidence("serialize_response", "receipt_invalid"))
