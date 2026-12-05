"""Prepare import metadata and freeze equipment snapshots for the operation."""

from ...core.errors import StorageError
from ...database.catalog_models import SubframeCollection
from .queries import camera_binding, check_name, comparisons, inherited_camera_binding, optical, require
from .rules import CAPTURE_PROPERTY_NAMES, MASTER_TYPES, OPTICAL_FIELDS
from .selections import resolve


def prepare(session, body):
    """Resolve a validated import request against the current source and equipment records."""
    body = resolve(session, body)
    kind = body["kind"]
    master_type = body.get("master_type")
    if kind == "image_result" and master_type in MASTER_TYPES:
        kind = "calibration_master"
    ordinary_master = kind == "image_result" and body.get("asset_type") == "master_frame"
    fields = {"name": body["name"], "notes": body.get("notes")}
    source = None
    if kind == "calibration_master":
        fields["type"] = master_type
        fields["bias_calibration_state"] = body.get("bias_calibration_state", "unknown")
    if kind == "calibration_master" or ordinary_master:
        source = (require(session, SubframeCollection, body["source_collection_id"])
                  if body.get("source_collection_id") is not None else None)
        if source and master_type not in (None, "unknown", source.frame_type):
            raise StorageError("INVALID_CALIBRATION_MASTER")
        fields["source_collection_id"] = source.id if source else None
    if kind in {"subframe_collection", "calibration_master", "image_result"}:
        fields.update({key: body.get(key, getattr(source, key, None)) for key in CAPTURE_PROPERTY_NAMES})
        if source is None and "binning" not in body:
            fields["binning"] = "1"
        fields["binning_confirmed"] = "binning" in body or bool(source and source.binning_confirmed)
    if source and not any(key in body for key in OPTICAL_FIELDS):
        fields.update({key: getattr(source, key) for key in (*OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot")})
    else:
        fields.update(optical(session, body))
    if kind in {"calibration_master", "image_result"}:
        camera_id, camera_snapshot = (
            camera_binding(session, body["camera_id"]) if "camera_id" in body
            else inherited_camera_binding(session, fields["equipment_snapshot"])
        )
        if fields["equipment_snapshot"] is not None and "camera_id" in body:
            if camera_id != fields["equipment_snapshot"].get("camera_id"):
                raise StorageError("INVALID_LIBRARY_REFERENCE")
        fields.update(camera_id=camera_id, camera_snapshot=camera_snapshot)
    masters = []
    if kind == "subframe_collection":
        fields["frame_type"] = body.get("frame_type", "unknown")
        fields["calibration_state"] = body.get("calibration_state", "unknown")
        masters = body.get("master_ids", [])
    plan = {"kind": kind, "fields": fields, "master_ids": masters,
            "confirmed_capture_fields": [key for key in CAPTURE_PROPERTY_NAMES if key in body]}
    if master_type is not None:
        plan["master_type"] = master_type
    plan["asset_type"] = (body.get("asset_type", "image_result")
                          if kind == "image_result" else "master_frame" if kind == "calibration_master" else kind)
    return plan


def preflight(runtime, body, existing_id=None):
    with runtime.db.session(transaction="read") as session:
        plan = prepare(session, body)
        check_name(session, plan["fields"]["name"], existing_id)
        plan["comparison"] = comparisons(session, plan)
    return plan
