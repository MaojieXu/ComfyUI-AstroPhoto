"""Record committed asset and project changes using safe business fields."""

from ..system import runlog
from ..system.log_events import BUSINESS_LOG_FIELDS, safe_equipment_value


def stage(session, event, stage_name, *, before=None, after=None, **attrs):
    """Capture business facts for emission after commit."""
    before_fields = before or {}
    after_fields = after or {}
    fields = BUSINESS_LOG_FIELDS.intersection(before_fields.keys() | after_fields.keys())
    fields = {key for key in fields if before_fields.get(key) != after_fields.get(key)}
    redacted = sorted(key for key in fields if not all(
        safe_equipment_value(key, state.get(key)) or key == "binning_confirmed" and type(state.get(key)) is bool
        for state in (before_fields, after_fields)))
    public_fields = sorted(fields.difference(redacted))
    if before is not None:
        attrs["before"] = {key: before_fields.get(key) for key in public_fields}
    if after is not None:
        attrs["after"] = {key: after_fields.get(key) for key in public_fields}
    if redacted:
        attrs["redacted_fields"] = redacted
    if attrs.get("action") == "update" and not fields:
        attrs["action"] = "unchanged"
    queue(session, event, stage_name, attrs=attrs, outcome="succeeded")


def queue(session, event, stage_name, **facts):
    """Queue an event that describes the facts committed by this transaction."""
    session.info.setdefault("asset_events", []).append((event, stage_name, facts))


def publish(session):
    """Write staged events after a successful database commit."""
    for event, stage_name, facts in session.info.pop("asset_events", ()):
        runlog.record(event, "finished", stage=stage_name, source="host.storage", **facts)
