"""Compute catalog ownership and calibration effects before any write."""

import hashlib
import json
from dataclasses import dataclass

from sqlalchemy import select

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import CalibrationBinding, CalibrationMaster, SubframeCollection
from ...database.models import StorageIdentity
from . import queries, selections
from .rules import OPTICAL_FIELDS, binding_issue, data, revision


@dataclass
class Edit:
    """A transaction-local edit, with the exact edges covered by confirmation."""

    patch: dict
    ownership: dict
    removed: list
    added: list
    impact: dict


def _invalid(field, reason="required"):
    raise StorageError("INVALID_REQUEST", details={"field": field, "reason": reason},
                       diagnostic=FailureEvidence("update_catalog_resource", "state_conflict"))


def _ownership(session, target, patch, purpose):
    result = {}
    train_changed = patch.get("equipment_train_id", target.equipment_train_id) != target.equipment_train_id
    if train_changed or {"filter_id", "filter_state"}.intersection(patch):
        values = {key: patch.get(key, getattr(target, key)) for key in OPTICAL_FIELDS}
        if train_changed:
            values.update(filter_id=patch.get("filter_id"), filter_state=patch.get("filter_state", "unknown"))
        result.update(queries.optical(session, values))
        if not train_changed:
            result.pop("equipment_snapshot")
    if not hasattr(target, "camera_id"):
        return result
    train = result.get("equipment_snapshot", target.equipment_snapshot)
    if train_changed or ("camera_id" in patch and patch["camera_id"] != target.camera_id):
        if train:
            camera_id, snapshot = queries.inherited_camera_binding(session, train)
            if "camera_id" in patch and patch["camera_id"] != camera_id:
                _invalid("camera_id", "invalid_ownership")
        else:
            camera_id, snapshot = queries.camera_binding(session, patch.get("camera_id", target.camera_id))
        result.update(camera_id=camera_id, camera_snapshot=snapshot)
    if purpose is not None and (train_changed or {"camera_id", "master_type", "frame_type"}.intersection(patch)):
        if purpose == "unknown":
            _invalid("frame_type" if isinstance(target, SubframeCollection) else "master_type")
        if purpose in {"light", "flat"} and not train:
            _invalid("equipment_train_id")
        if not result.get("camera_snapshot", target.camera_snapshot):
            _invalid("camera_id")
    return result


def prepare(session, kind, key, request):
    """Resolve selectors and compare the final state with both sides of existing links."""
    row, image, master = queries.edit_records(session, kind, key)
    target = master or row
    if "revision" in request:
        revision(target, request["revision"], "update_catalog_resource")
    patch = selections.resolve(session, request)
    patch.pop("confirmation_token", None)
    grouped = kind == "subframe_collection"
    purpose = None
    if grouped:
        purpose = patch.get("frame_type", row.frame_type)
    elif image is not None and queries.image_result_type(session, key) == "master_frame":
        purpose = patch.get("master_type", master.type if master else "light")
        if purpose is None:
            _invalid("master_type")
    elif "master_type" in patch:
        _invalid("master_type", "invalid_ownership")
    ownership = _ownership(session, target, patch, purpose)
    final = {**data(target), **patch, **ownership}
    selected = patch.get("master_ids", [])
    if "master_names" in patch:
        if "master_ids" in patch:
            _invalid("master_names", "duplicate_selector")
        selected = [queries.master_by_name(session, name).id for name in patch["master_names"]]
    if selected:
        queries.comparisons(session, {"fields": final, "master_ids": selected})
    chosen = [queries.require(session, CalibrationMaster, ident) for ident in selected]
    links = (select(CalibrationBinding, SubframeCollection, CalibrationMaster)
             .join(SubframeCollection, SubframeCollection.id == CalibrationBinding.collection_id)
             .join(CalibrationMaster, CalibrationMaster.id == CalibrationBinding.master_id)
             .where((CalibrationBinding.collection_id if grouped else CalibrationBinding.master_id) == key)
             .order_by(CalibrationBinding.collection_id, CalibrationBinding.master_id))
    keep, detach, removed, edges = [], [], [], []
    for link, group, old in session.execute(links):
        issue = None
        if grouped and (purpose != row.frame_type or "equipment_train_id" in ownership or "camera_id" in ownership):
            issue = binding_issue(final, old.type, old.equipment_snapshot, old.camera_snapshot)
        elif master and purpose != master.type:
            issue = "purpose_changed"
        elif master and ownership:
            issue = binding_issue(data(group), purpose, final["equipment_snapshot"], final["camera_snapshot"])
        if any(new.type == old.type and new.id != old.id for new in chosen):
            issue = "replaced"
        edges.append((group.id, group.revision, old.id, old.revision, link.created_at_utc))
        item = {"collection": group.name, "name": old.name}
        if issue:
            removed.append((link, group))
            detach.append({**item, "reason": issue})
        else:
            keep.append(item)
    added = queries.unbound_ids(session, key, selected)
    state = [session.get(StorageIdentity, 1).instance_id, key, target.revision, patch, ownership, edges,
             [(new.id, new.revision) for new in chosen]]
    token = hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    attach = [{"collection": row.name, "name": new.name} for new in chosen if new.id in added]
    return Edit(patch, ownership, removed, added, {"id": key, "name": target.name, "keep": keep, "detach": detach,
                                                  "attach": attach, "confirmation_token": token})
