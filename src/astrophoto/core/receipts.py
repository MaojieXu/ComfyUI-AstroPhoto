"""Confirmed writes carry a lookup reference through response projection."""

from collections.abc import Mapping
from dataclasses import dataclass

from .errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError


@dataclass(frozen=True, slots=True)
class CommittedWriteReceipt:
    """Explicit service confirmation for writes whose response can require reconciliation."""

    confirmed_write_result: object
    write_lookup_reference: Mapping[str, str | int]

    def build_receipt_error(self) -> WriteUnconfirmedError:
        """Preserve the lookup reference when serialization fails after commit."""
        return WriteUnconfirmedError(
            public_error_details=self.write_lookup_reference,
            failure_diagnostic_evidence=OperationFailureEvidence("serialize_response", "receipt_invalid"),
        )
