"""Receipt and import-status contracts of the public library API."""

from typing import Annotated, Literal

from pydantic import Field, MISSING, StrictInt, model_validator

from ..contracts import CanonicalID, HTTPModel, Nonempty

Count = Annotated[StrictInt, Field(ge=0)]
Phase = Literal["queued", "preparing", "importing", "publishing", "completed", "failed", "cancelled"]
ImportState = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]
ImportAsset = Literal["subframe_collection", "video", "image_result", "master_frame"]


class ErrorCode(HTTPModel):
    code: Nonempty
    stage: Nonempty | MISSING = MISSING
    reason_code: Nonempty | MISSING = MISSING


class ImportErrorEntry(ErrorCode):
    entry: Annotated[StrictInt, Field(ge=1)]


class ImportReceipt(HTTPModel):
    total: Count | MISSING = MISSING
    processed: Count | MISSING = MISSING
    copied: Count | MISSING = MISSING
    skipped: Count | MISSING = MISSING
    failed: Count | MISSING = MISSING
    errors: Annotated[list[ImportErrorEntry], Field(max_length=100)] | MISSING = MISSING
    binding_error: ErrorCode | None = None
    project_reference: CanonicalID | MISSING = MISSING
    project_error: ErrorCode | MISSING = MISSING
    catalog_id: CanonicalID | MISSING = MISSING
    catalog_name: Nonempty | MISSING = MISSING
    asset_type: ImportAsset | MISSING = MISSING

    @model_validator(mode="after")
    def validate_entry_and_asset_references(self):
        if self.errors is not MISSING:
            entries = {error.entry for error in self.errors}
            if len(entries) != len(self.errors) or (self.total is not MISSING and any(i > self.total for i in entries)):
                raise ValueError("invalid import error entries")
        fields = {"catalog_id", "catalog_name", "asset_type"}
        present = fields & self.model_fields_set
        if present and present != fields:
            raise ValueError("incomplete imported asset reference")
        return self


class ImportStatus(HTTPModel):
    compacted: bool = False
    operation_id: CanonicalID
    phase: Phase
    status: ImportState
    receipt: ImportReceipt
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def completed_receipts_report_all_entries(self):
        receipt = self.receipt
        if self.phase != "completed":
            return self
        fields = {"total", "processed", "copied", "skipped", "failed"}
        if (not fields <= receipt.model_fields_set or receipt.processed != receipt.total
                or receipt.copied + receipt.skipped + receipt.failed != receipt.processed):
            raise ValueError("inconsistent completed import receipt")
        # Compaction keeps only the counts, so a retained summary must not claim per-entry details.
        if self.compacted:
            if receipt.model_fields_set - fields:
                raise ValueError("unexpected details in compacted import receipt")
        elif receipt.errors is MISSING or len(receipt.errors) != min(receipt.failed, 100):
            raise ValueError("inconsistent completed import receipt")
        return self

