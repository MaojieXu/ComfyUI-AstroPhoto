"""Prepare import metadata and freeze equipment snapshots for the operation."""

from ...core.errors import FailureEvidence, StorageError
from ...database.equipment_models import OpticalTrain
from .queries import camera_binding, check_name, comparisons, inherited_camera_binding, master_by_name, master_identities, optical
from .rules import CAPTURE_PROPERTY_NAMES, MASTER_TYPES
from .selections import resolve


def require_classified_capture(attributes, plan):
    """Prevent raw groups and master frames from entering the library without ownership."""
    if plan is None and (attributes.get("role") == "master_frame"
                         or attributes.get("role") == "raw" and attributes.get("file_kind") != "video"):
        raise StorageError("INVALID_REQUEST", details={"field": "catalog", "reason": "required"},
                           diagnostic=FailureEvidence("validate_import_ownership", "validate_input"))


def prepare(session, body, *, candidate_query=False):
    """Resolve a validated import request against the current source and equipment records."""
    body = resolve(session, body)
    kind = body["kind"]
    master_type = body.get("master_type")
    if kind == "image_result" and master_type in MASTER_TYPES:
        kind = "calibration_master"
    ordinary_master = kind == "image_result" and body.get("asset_type") == "master_frame"
    fields = {"name": body["name"], "notes": body.get("notes")}
    if kind == "calibration_master":
        fields["type"] = master_type
    if kind in {"subframe_collection", "calibration_master", "image_result"}:
        fields.update({key: body.get(key) for key in CAPTURE_PROPERTY_NAMES})
        if "binning" not in body:
            fields["binning"] = "1"
        fields["binning_confirmed"] = "binning" in body
    fields.update(optical(session, body))
    purpose = body.get("frame_type") if kind == "subframe_collection" else master_type
    if kind in {"subframe_collection", "calibration_master"} or ordinary_master:
        camera_id, camera_snapshot = (
            camera_binding(session, body["camera_id"]) if "camera_id" in body
            else inherited_camera_binding(session, fields["equipment_snapshot"])
            if fields["equipment_snapshot"] is not None
            else (None, None)
        )
        if fields["equipment_snapshot"] is not None and "camera_id" in body:
            if camera_id != fields["equipment_snapshot"].get("camera_id"):
                raise StorageError("INVALID_LIBRARY_REFERENCE")
        fields.update(camera_id=camera_id, camera_snapshot=camera_snapshot)
        if not candidate_query:
            field = None
            if purpose not in MASTER_TYPES | {"light"}:
                field = "frame_type" if kind == "subframe_collection" else "master_type"
            elif purpose in {"light", "flat"} and not fields["equipment_train_id"]:
                field = "equipment_train_id"
            elif camera_id is None:
                field = "camera_id"
            if field:
                raise StorageError("INVALID_REQUEST", details={"field": field, "reason": "required"},
                                   diagnostic=FailureEvidence("validate_import_ownership", "validate_input"))
    masters = []
    if kind == "subframe_collection":
        fields["frame_type"] = body.get("frame_type", "unknown")
        fields["calibration_state"] = body.get("calibration_state", "unknown")
        masters = body.get("master_ids", [])
        if "master_names" in body:
            masters = [master_by_name(session, name).id for name in body["master_names"]]
    plan = {"kind": kind, "fields": fields, "master_ids": masters,
            "confirmed_capture_fields": [key for key in CAPTURE_PROPERTY_NAMES if key in body]}
    if masters:
        plan["master_identities"] = master_identities(session, masters)
    if master_type is not None:
        plan["master_type"] = master_type
    plan["asset_type"] = (body.get("asset_type", "image_result")
                          if kind == "image_result" else "master_frame" if kind == "calibration_master" else kind)
    return plan


def check_frozen_train(session, fields):
    """Prevent an unused group changing its optics before its first publication."""
    frozen = fields.get("equipment_snapshot")
    if frozen:
        current = session.get(OpticalTrain, fields["equipment_train_id"])
        if not current or current.deleted_at_utc or frozen.get("camera_id") and not current.camera_id:
            raise StorageError("INVALID_LIBRARY_REFERENCE", diagnostic=FailureEvidence("publish_import_ownership", "lookup_missing"))
        if any(frozen.get(key) != getattr(current, key) for key in ("camera_id", "primary_optics_id", "accessory_id")):
            raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence("publish_import_file", "revision_mismatch"))


def preflight(runtime, body, existing_id=None):
    with runtime.db.session(transaction="read") as session:
        plan = prepare(session, body)
        check_name(session, plan["fields"]["name"], existing_id)
        plan["comparison"] = comparisons(session, plan)
    return plan
