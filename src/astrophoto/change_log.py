"""Stage business change events and publish them after the database commits."""

from collections.abc import Mapping

from .system import runlog
from .system.log_events import BUSINESS_LOG_FIELDS, EQUIPMENT_LOG_FIELDS, safe_equipment_value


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


def stage_equipment(session, entity_type: str, action: str, *, before: Mapping[str, object] | None = None,
                    after: Mapping[str, object] | None = None) -> None:
    """Capture persisted equipment values while the transaction still owns the rows."""
    entity = after if after is not None else before
    fields = EQUIPMENT_LOG_FIELDS[entity_type]
    if before is not None and after is not None:
        fields = {key for key in fields if before[key] != after[key]}
    redacted = set()
    attrs = {"action": action, "entity_type": entity_type, "entity_id": entity["id"]}
    if entity_type == "device":
        attrs["equipment_type"] = entity["equipment_type"]
    elif entity_type == "preset":
        attrs["camera_id"] = entity["camera_id"]
    for label, state in (("before", before), ("after", after)):
        if state is None:
            continue
        values = {}
        for key in sorted(fields):
            value = state[key]
            if safe_equipment_value(key, value):
                values[key] = list(value) if isinstance(value, list) else value
            else:
                redacted.add(key)
        attrs[label] = values
    if redacted:
        attrs["redacted_fields"] = sorted(redacted)
    if action == "update" and not fields:
        attrs["action"] = "unchanged"
    session.info.setdefault("equipment_changes", []).append(attrs)


def publish(session) -> None:
    """Write the events staged by the committed transaction, equipment first."""
    for attrs in session.info.pop("equipment_changes", ()):
        runlog.record("equipment.change", "finished", outcome="succeeded",
                      stage="commit_equipment_change", source="host.storage", attrs=attrs)
    for event, stage_name, facts in session.info.pop("asset_events", ()):
        runlog.record(event, "finished", stage=stage_name, source="host.storage", **facts)
