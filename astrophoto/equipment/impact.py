"""Stable deletion impact receipts; computed and rechecked in the owning transaction."""

import hashlib
import json

from sqlalchemy import select

from ..core.errors import FailureEvidence, StorageError
from ..database.catalog_models import CalibrationMaster, ImageResult, SubframeCollection, Video
from ..database.library_models import AssetAttributes
from .queries import columns
from .devices import presets
from .devices.service import detail as device_detail
from .trains import queries as trains


def _empty():
    return {"trains": [], "assets": [], "attributes": [], "presets": []}


def _receipt(target, references):
    content = {"target": target, "references": references}
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {**content, "token": hashlib.sha256(encoded).hexdigest()}


def _assets(session, field, target_id):
    items = []
    for kind, model in (("calibration_master", CalibrationMaster), ("image_result", ImageResult),
                        ("subframe_collection", SubframeCollection), ("video", Video)):
        column = getattr(model, field, None)
        if column is not None:
            for row in session.scalars(select(model).where(column == target_id)):
                items.append({"kind": kind, "id": row.id, "name": row.name, "revision": row.revision})
    return items


def device(session, device):
    refs = _empty()
    refs["trains"] = [{"id": row.id, "name": row.name, "row_version": row.row_version}
                       for row in trains.using_device(session, device.id)]
    refs["assets"] = _assets(session, "camera_id", device.id) + _assets(session, "filter_id", device.id)
    refs["assets"] = sorted({(x["kind"], x["id"]): x for x in refs["assets"]}.values(),
                            key=lambda x: (x["kind"], x["id"]))
    for row in session.scalars(select(AssetAttributes)):
        if row.attributes.get("camera_id") == device.id or device.id in (row.attributes.get("equipment_ids") or []):
            refs["attributes"].append({"asset_id": row.asset_id, "revision": row.revision})
    if device.equipment_type == "camera":
        refs["presets"] = [columns(item) for item in presets.list_presets(session, device.id)]
    refs["trains"].sort(key=lambda x: x["id"])
    refs["attributes"].sort(key=lambda x: x["asset_id"])
    return _receipt(device_detail(session, device), refs)


def train(session, train):
    if train.deleted_at_utc:
        raise StorageError("TRAIN_NOT_FOUND", diagnostic=FailureEvidence("resolve_train", "state_conflict"))
    refs = _empty()
    refs["assets"] = sorted(_assets(session, "equipment_train_id", train.id), key=lambda x: (x["kind"], x["id"]))
    return _receipt(trains.describe(session, train, detail=True), refs)


def preset(session, camera_id, preset_id):
    presets.require_camera(session, camera_id)
    item = next((item for item in presets.list_presets(session, camera_id) if item.id == preset_id), None)
    if item is None:
        from .rules import invalid
        invalid("preset_id", "missing_preset", diagnostic=FailureEvidence("resolve_preset", "lookup_missing"))
    return _receipt(columns(item), _empty())


def verify(receipt, token):
    if receipt["token"] != token:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("recheck_deletion_impact", "revision_mismatch"))
