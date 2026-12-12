"""Stage safe equipment change records for emission after the database commits."""

from collections.abc import Mapping

from ..system import runlog
from ..system.log_events import EQUIPMENT_LOG_FIELDS, safe_equipment_value


def stage(session, entity_type: str, action: str, *, before: Mapping[str, object] | None = None,
          after: Mapping[str, object] | None = None) -> None:
    """Capture persisted business values while the transaction still owns the rows."""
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
    """Write the committed changes to the current host session."""
    for attrs in session.info.pop("equipment_changes", ()):
        runlog.record("equipment.change", "finished", outcome="succeeded",
                      stage="commit_equipment_change", source="host.storage", attrs=attrs)
