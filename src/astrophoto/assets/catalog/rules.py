"""Catalog identity, version, and calibration comparison rules."""

from datetime import UTC, datetime
from unicodedata import normalize

from ...core.errors import FailureEvidence, StorageError

CAPTURE_PROPERTY_NAMES = ("exposure_seconds", "iso", "gain", "offset", "binning", "readout_mode", "temperature_c")
MASTER_TYPES = {"dark", "bias", "dark_flat", "flat"}
OPTICAL_FIELDS = ("equipment_train_id", "filter_state", "filter_id")



def date_fields(record):
    if record is None:
        raise StorageError("RECOVERY_REQUIRED", "Catalog timestamp record is missing")
    value = record.data
    if (record.kind != "catalog_dates" or not isinstance(value, dict)
            or value.keys() - {"created_at_utc", "updated_at_utc"}
            or not isinstance(value.get("updated_at_utc"), str) or not value["updated_at_utc"]
            or not isinstance(value.get("created_at_utc"), str) or not value["created_at_utc"]):
        raise StorageError("RECOVERY_REQUIRED", "Invalid catalog timestamp record")
    try:
        for field in ("created_at_utc", "updated_at_utc"):
            stamp = datetime.fromisoformat(value[field])
            if stamp.tzinfo != UTC or stamp.isoformat() != value[field]:
                raise ValueError("Timestamp is not canonical UTC")
    except ValueError as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid catalog timestamp record") from exc
    return value


def data(row, excluded=()):
    return {column.name: getattr(row, column.name) for column in row.__table__.columns
            if column.name not in excluded}


def choice(value, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise StorageError("INVALID_REQUEST")
    return value


def revision(row, expected, stage):
    if type(expected) is not int or expected != row.revision:
        raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence(stage, "revision_mismatch"))


def name_key(name):
    return normalize("NFC", name.strip().casefold())


def capture_filter(state, filter_id, snapshot):
    if state == "none":
        return state
    if snapshot is None:
        if state == "selected":
            raise StorageError("RECOVERY_REQUIRED", "Historical filter snapshot is missing")
        return state
    if (not isinstance(snapshot, dict) or not isinstance(snapshot.get("id"), str) or not snapshot["id"]
            or state == "selected" and snapshot["id"] != filter_id):
        raise StorageError("RECOVERY_REQUIRED", "Historical filter snapshot is invalid")
    return snapshot["id"]


def binding_types(frame_type):
    return {"light": {"dark", "bias", "flat"}, "flat": {"bias", "dark_flat"},
            "dark": {"bias"}, "dark_flat": {"bias"}}.get(frame_type, set())


def calibration_candidate(fields, master):
    """Use the same eligibility rule for discovery and writes."""
    return binding_issue(fields, master.type, master.equipment_snapshot, master.camera_snapshot) is None


def binding_issue(fields, purpose, train, camera):
    """Only purpose and recorded identity constrain a new binding."""
    if purpose not in binding_types(fields["frame_type"]):
        return "purpose_changed"
    source = fields.get("equipment_snapshot") or {}
    for recorded in (source, fields.get("camera_snapshot"), train, camera):
        if recorded is not None and not isinstance(recorded, dict):
            raise StorageError("RECOVERY_REQUIRED", "Invalid calibration identity snapshot",
                               diagnostic=FailureEvidence("compare_calibration_masters", "read_failed"))
    if purpose == "flat":
        if not source.get("id") or source["id"] != (train or {}).get("id"):
            return "equipment_group_changed"
    else:
        identity = (fields.get("camera_snapshot") or {}).get("id") or source.get("camera_id")
        if not identity or identity != (camera or {}).get("id"):
            return "camera_changed"
    return None


def snapshot_members(snapshot):
    if snapshot is None:
        return None
    components = snapshot.get("components")
    if not isinstance(components, list) or any(not isinstance(item, dict) or not isinstance(item.get("id"), str) for item in components):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot components")
    return ",".join(sorted(item["id"] for item in components))


def comparison(fields, master):
    """Use type-specific conditions and acknowledge properties we cannot observe."""
    if master.type not in binding_types(fields["frame_type"]):
        raise StorageError("INVALID_CALIBRATION_MASTER")
    snapshot = fields["equipment_snapshot"]
    if snapshot is not None and (not isinstance(snapshot, dict) or "camera_id" not in snapshot):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot")
    camera_snapshot = master.camera_snapshot
    if camera_snapshot is None:
        if master.camera_id is not None:
            raise StorageError("RECOVERY_REQUIRED", "Historical camera snapshot is missing")
        master_camera = None
    elif (not isinstance(camera_snapshot, dict) or not isinstance(camera_snapshot.get("id"), str)
          or not camera_snapshot["id"] or master.camera_id is not None and camera_snapshot["id"] != master.camera_id):
        raise StorageError("RECOVERY_REQUIRED", "Historical camera snapshot is invalid")
    else:
        master_camera = camera_snapshot["id"]
    camera = (fields.get("camera_snapshot") or {}).get("id") or (snapshot or {}).get("camera_id")
    values = {"camera_id": (camera, master_camera)}
    for key in ("iso", "gain", "offset", "binning", "readout_mode"):
        values[key] = (fields[key], getattr(master, key))
    # ISO and gain describe different capture modes. Skip the unused parameter
    # when both sides supplied the other one.
    for key, other in (("iso", "gain"), ("gain", "iso")):
        if values[key] == (None, None) and None not in values[other]:
            del values[key]
    values["temperature_c"] = (fields["temperature_c"], master.temperature_c)
    values["dimensions"] = (None, None)
    values["channels"] = (None, None)
    if master.type in {"dark", "dark_flat"}:
        values["exposure_seconds"] = (fields["exposure_seconds"], master.exposure_seconds)
    if master.type == "flat":
        values.update(optical_members=(snapshot_members(snapshot), snapshot_members(master.equipment_snapshot)),
                      filter=(capture_filter(fields["filter_state"], fields["filter_id"], fields.get("filter_snapshot")),
                              capture_filter(master.filter_state, master.filter_id, master.filter_snapshot)),
                      )
    result = {}
    for key, (actual, expected) in values.items():
        if actual in (None, "unknown") or expected in (None, "unknown"):
            status = "unknown"
        else:
            status = "match" if (abs(actual - expected) <= 1 if key == "temperature_c" else actual == expected) else "difference"
        result[key] = {"status": status, "actual": actual, "expected": expected}
    return result


def subframe_usage(frame_type, calibration_state):
    return {"usage": frame_type, "calibration_state": calibration_state}


def import_attributes(plan):
    # Prepare file metadata used for placement and asset details.
    fields = plan["fields"]
    kind = plan["kind"]
    if kind == "video":
        return {"file_kind": "video"}
    if kind == "subframe_collection":
        return {"role": "raw", **subframe_usage(fields["frame_type"], fields["calibration_state"])}
    if kind == "calibration_master":
        return {"role": "master_frame", "usage": fields["type"], "master_type": fields["type"]}
    result = {"role": "processed" if plan["asset_type"] == "image_result" else "master_frame"}
    if plan.get("master_type") is not None:
        result["master_type"] = plan["master_type"]
    return result


def result_type_from_attributes(attributes):
    role = attributes.get("role") if isinstance(attributes, dict) else None
    if not isinstance(role, str) or role not in {"processed", "master_frame"}:
        raise StorageError("RECOVERY_REQUIRED", "Image result role is missing or invalid")
    if role == "master_frame" and (not isinstance(attributes.get("master_type"), str)
                                    or attributes["master_type"] not in MASTER_TYPES | {"light", "unknown"}):
        raise StorageError("RECOVERY_REQUIRED", "Master frame purpose is missing or invalid")
    return "image_result" if role == "processed" else "master_frame"
