"""Classify ordinary import receipts for every public consumer."""

from typing import Literal

ImportStatusValue = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]


def classify_status(result):
    phase = result["phase"]
    receipt = result["receipt"]
    if phase == "completed" and any(receipt.get(key) for key in ("failed", "skipped", "binding_error", "project_error")):
        status = "partial"
    else:
        status = "running" if phase in {"preparing", "importing", "publishing"} else phase
    return {**result, "status": status}
