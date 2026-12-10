"""Catalog use cases and the transactions that bind their database operations."""

import hashlib
import json

from sqlalchemy import select

from ...core.errors import FailureEvidence, StorageError
from ...system.runlog import record_item_failure
from ...database.catalog_models import CATALOG_MODELS, CalibrationBinding, CalibrationMaster, SubframeCollection
from ...database.models import StorageIdentity
from ...equipment.devices import presets
from .. import change_log
from ..library.managed_rename import catalog_edit
from . import planning, queries, selections, writes
from .rules import (
    CAPTURE_PROPERTY_NAMES, MASTER_TYPES, OPTICAL_FIELDS, binding_types, data, result_type_from_attributes, revision,
)


def list_resources(runtime, kind, filters):
    with runtime.db.session(transaction="read") as session:
        return queries.list_resources(session, kind, filters)


def import_calibration_candidates(runtime, request, query):
    with runtime.db.session(transaction="read") as session:
        names = request.pop("selected_master_names", None)
        selected = request.pop("selected_master_ids", [])
        if names is not None:
            selected = [queries.master_by_name(session, name).id for name in names]
        plan = planning.prepare(session, {**request, "kind": "subframe_collection", "name": "candidate"})
        return queries.calibration_candidates(session, plan["fields"], selected, query)


def get_resource(runtime, kind, resource_id, *, detail, bindings):
    with runtime.db.session(transaction="read") as session:
        record = queries.require(session, CATALOG_MODELS[kind], resource_id)
        return queries.view(session, kind, record, detail=detail, bindings=bindings)


def edit_resource(runtime, kind, resource_id, patch):
    with catalog_edit(runtime, "name" in patch) as (session, rename_directories):
        return update_resource(session, kind, resource_id, patch, rename_directories)


def _capture_changes(patch):
    return {key: patch[key] for key in CAPTURE_PROPERTY_NAMES if key in patch}


def update_collection_capture(session, group, patch):
    changes = _capture_changes(patch)
    if "binning" in patch:
        changes["binning_confirmed"] = True
    if "calibration_state" in patch:
        changes["calibration_state"] = patch["calibration_state"]
    if "frame_type" in patch:
        frame_type = patch["frame_type"]
        if frame_type != group.frame_type:
            incompatible = []
            for image, attributes in queries.images_from_collection(session, group.id):
                asset_type = result_type_from_attributes(attributes)
                if ((asset_type == "master_frame" or "master_type" in attributes)
                        and attributes["master_type"] not in ("unknown", frame_type)):
                    incompatible.append(image)
            writes.change_frame_type(session, group, frame_type, binding_types(frame_type), incompatible)
    writes.change_fields(group, changes)
    if "frame_type" in patch or "calibration_state" in patch:
        writes.sync_member_usage(session, group)


def _source_id(session, source_id, purpose):
    if source_id is not None:
        source = queries.require(session, SubframeCollection, source_id)
        if purpose != "unknown" and source.frame_type != purpose:
            raise StorageError("INVALID_CALIBRATION_MASTER",
                               diagnostic=FailureEvidence("validate_calibration_source", "state_conflict"))
    return source_id


def _master_fields(session, image, previous, purpose, patch):
    source_fields = (*CAPTURE_PROPERTY_NAMES, "source_collection_id")
    config = {"kind": "calibration_master", "name": image.name, "notes": image.notes, "master_type": purpose}
    config.update({field: previous[field] if previous else getattr(image, field) for field in source_fields})
    config.update({field: patch[field] for field in (*source_fields, "camera_id", "bias_calibration_state") if field in patch})
    if previous and "bias_calibration_state" not in config:
        config["bias_calibration_state"] = previous["bias_calibration_state"]
    fields = planning.prepare(session, config)["fields"]
    fields["binning_confirmed"] = (True if "binning" in patch else
                                   previous["binning_confirmed"] if previous else image.binning_confirmed)
    if set(patch).intersection(OPTICAL_FIELDS) or not patch.get("source_collection_id"):
        fields.update({key: getattr(image, key) for key in (*OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot")})
        if previous is None and "camera_id" not in patch:
            if image.equipment_snapshot is None:
                fields["camera_id"] = queries.current_camera_id(session, image.camera_id)
                fields["camera_snapshot"] = image.camera_snapshot
            else:
                fields["camera_id"], fields["camera_snapshot"] = queries.inherited_camera_binding(session, image.equipment_snapshot)
    if previous is not None and "camera_id" not in patch:
        fields.update(camera_id=queries.current_camera_id(session, previous["camera_id"]), camera_snapshot=previous["camera_snapshot"])
    return fields


def _change_master_type(session, image, master, purpose, patch):
    if queries.image_result_type(session, image.id) != "master_frame":
        raise StorageError("INVALID_REQUEST")
    _source_id(session, patch.get("source_collection_id", (master or image).source_collection_id), purpose)
    previous = data(master) if master is not None else None
    if master is not None and purpose != master.type:
        writes.remove_master_role(session, image, master)
        master = None
    if purpose in MASTER_TYPES and master is None:
        fields = _master_fields(session, image, previous, purpose, patch)
        master = writes.add_master_role(session, image, fields)
    writes.record_master_type(session, image.id, purpose)
    return master


def _image_capture_changes(session, image, master, patch):
    changes = _capture_changes(patch)
    if master is not None:
        purpose = master.type
        if "camera_id" in patch:
            changes["camera_id"], changes["camera_snapshot"] = queries.camera_binding(session, patch["camera_id"])
    else:
        metadata = queries.image_metadata(session, image.id)
        purpose = metadata.get("master_type", "unknown") if metadata else "unknown"
        if "camera_id" in patch:
            changes["camera_id"], changes["camera_snapshot"] = queries.camera_binding(session, patch["camera_id"])
    if "binning" in patch:
        changes["binning_confirmed"] = True
    if "source_collection_id" in patch:
        changes["source_collection_id"] = _source_id(session, patch["source_collection_id"], purpose)
    return changes


def _optical_changes(session, row, patch, calibration_master):
    values = {field: patch.get(field, getattr(row, field)) for field in OPTICAL_FIELDS}
    train_changed = values["equipment_train_id"] != row.equipment_train_id
    if train_changed:
        values.update(filter_id=patch.get("filter_id"), filter_state=patch.get("filter_state", "unknown"))
    changes = queries.optical(session, values)
    if not train_changed:
        changes.pop("equipment_snapshot")
    elif hasattr(row, "camera_id") and "camera_id" not in patch:
        changes["camera_id"], changes["camera_snapshot"] = queries.inherited_camera_binding(session, changes["equipment_snapshot"])
    return changes


def update_resource(session, kind, resource_id, patch, rename_directories):
    row, image, master = queries.edit_records(session, kind, resource_id)
    if "revision" in patch:
        revision(master or row, patch["revision"], "update_catalog_resource")
    before = data(master or image or row)
    patch = selections.resolve(session, patch)
    writes.touch_dates(session, row.id)
    new_name = patch.get("name")
    if new_name is not None:
        writes.reserve_name(session, new_name, row.id)
    if image is not None and patch.get("master_type") is not None:
        master = _change_master_type(session, image, master, patch["master_type"], patch)
    target = master or image or row
    target_kind = "calibration_master" if master is not None else "image_result" if image is not None else kind
    changes = {}
    capture = {*CAPTURE_PROPERTY_NAMES, "source_collection_id", "camera_id"}
    if image is not None and capture.intersection(patch):
        changes.update(_image_capture_changes(session, image, master, patch))
    if kind == "subframe_collection":
        update_collection_capture(session, target, patch)
    if set(patch).intersection(OPTICAL_FIELDS):
        changes.update(_optical_changes(session, target, patch, master is not None))
    if "bias_calibration_state" in patch:
        if master is None:
            raise StorageError("INVALID_REQUEST")
        changes["bias_calibration_state"] = patch["bias_calibration_state"]
    if "notes" in patch:
        changes["notes"] = patch["notes"]
    if new_name is not None and new_name != target.name:
        rename_directories(session, target_kind, target.id, new_name)
        changes["name"] = new_name
    writes.revise_record(session, target, changes)
    if hasattr(target, "camera_id") and target.equipment_snapshot is not None:
        if target.camera_id != queries.current_camera_id(session, target.equipment_snapshot.get("camera_id")):
            raise StorageError("INVALID_LIBRARY_REFERENCE",
                               diagnostic=FailureEvidence("update_catalog_resource", "state_conflict"))
    collect_capture_preset(session, target)
    if master is not None:
        writes.sync_master_image(image, master)
    change_log.stage(session, "asset.change", "update_catalog_resource", action="update", entity_type=target_kind,
                     entity_id=target.id, before=before, after=data(target))
    if kind == "image_result" or kind == "calibration_master" and "master_type" in patch:
        return queries.view(session, "image_result", image, detail=True)
    return queries.view(session, target_kind, target, detail=True)


def get_member(runtime, group_id, member_id):
    with runtime.db.session(transaction="read") as session:
        return queries.get_member(session, group_id, member_id)


def list_members(runtime, group_id, *, after, limit, asset_view):
    with runtime.db.session(transaction="read") as session:
        result = queries.list_members(session, group_id, limit, after)
        if asset_view and result["items"]:
            ids = [item["id"] for item in result["items"]]
            result["items"] = runtime.library.assets_by_ids(session, ids)
        return result


def list_masters(runtime, group_id):
    with runtime.db.session(transaction="read") as session:
        return queries.linked_masters(session, group_id)


def binding_token(session, collection, master_ids, action):
    """Bind confirmation to the visible target, comparison revisions and all current bindings."""
    selected = [queries.require(session, CalibrationMaster, key) for key in sorted(master_ids)]
    bound = session.execute(select(CalibrationBinding, CalibrationMaster).join(
        CalibrationMaster, CalibrationMaster.id == CalibrationBinding.master_id
    ).where(CalibrationBinding.collection_id == collection.id).order_by(CalibrationMaster.id)).all()
    state = {"instance_id": session.get(StorageIdentity, 1).instance_id,
             "collection_id": collection.id, "revision": collection.revision, "action": action,
             "selected": [(row.id, row.revision, row.type) for row in selected],
             "bound": [(link.master_id, link.created_at_utc, master.revision, master.type)
                       for link, master in bound]}
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_binding_token(expected, supplied):
    if not supplied:
        raise StorageError("INVALID_REQUEST", details={"field": "confirmation_token", "reason": "required"},
                           diagnostic=FailureEvidence("verify_binding_confirmation", "validate_input"))
    if supplied != expected:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("verify_binding_confirmation", "revision_mismatch"))


def assign_masters(session, collection_id, master_ids, *, preview=False, confirmation_token=None):
    if type(preview) is not bool:
        raise StorageError("INVALID_REQUEST")
    collection = queries.require(session, SubframeCollection, collection_id)
    token = binding_token(session, collection, master_ids, "bind")
    if not preview:
        verify_binding_token(token, confirmation_token)
    rows = queries.comparisons(session, {"fields": data(collection), "master_ids": master_ids})
    if not preview:
        writes.add_bindings(session, collection.id, queries.unbound_ids(session, collection.id, master_ids))
    return {"items": rows, "confirmation_token": token}


def assign(runtime, collection_id, master_ids, *, preview, confirmation_token=None):
    with runtime.db.session(transaction="read" if preview else "write") as session:
        return assign_masters(session, collection_id, master_ids, preview=preview, confirmation_token=confirmation_token)


def named_binding(runtime, collection_name, master_names, *, preview, confirmation_token=None):
    with runtime.db.session(transaction="read" if preview else "write") as session:
        collection = queries.collection_by_name(session, collection_name)
        master_ids = [queries.master_by_name(session, name).id for name in master_names]
        result = assign_masters(session, collection.id, master_ids, preview=preview, confirmation_token=confirmation_token)
        return {**result, "collection_id": collection.id}


def batch_bindings(runtime, collection_ids, master_id, action, *, preview, confirmation_tokens=None,
                   collection_names=None, master_name=None):
    items = []
    confirmation_tokens = confirmation_tokens or {}
    by_name = collection_names is not None
    for index, selector in enumerate(collection_names if by_name else collection_ids, 1):
        collection_id = None if by_name else selector
        identity = {"collection_name": selector} if by_name else {}
        try:
            with runtime.db.session(transaction="read" if preview else "write") as session:
                collection = (queries.collection_by_name(session, selector) if by_name
                              else queries.require(session, SubframeCollection, selector))
                collection_id = collection.id
                selected_master_id = queries.master_by_name(session, master_name).id if master_name is not None else master_id
                if action == "bind":
                    value = assign_masters(session, collection.id, [selected_master_id], preview=preview,
                                           confirmation_token=confirmation_tokens.get(selector))
                    result = {"collection_id": collection.id, **identity, "comparison": value["items"][0],
                              "confirmation_token": value["confirmation_token"]}
                else:
                    token = binding_token(session, collection, [selected_master_id], "unbind")
                    bound = session.get(CalibrationBinding, (collection.id, selected_master_id)) is not None
                    if not preview:
                        verify_binding_token(token, confirmation_tokens.get(selector))
                        writes.unlink_master(session, collection.id, selected_master_id)
                    result = {"collection_id": collection.id, **identity, "bound": bound, "confirmation_token": token}
            items.append(result)
        except StorageError as exc:
            evidence = record_item_failure(exc, "update_calibration_binding", "calibration_binding_rejected", index=index)
            items.append({"collection_id": collection_id, **identity, "error": exc.code, **{
                key: value for key, value in evidence.items() if key != "code"}})
    return {"items": items}


def unbind(runtime, collection_id, master_id):
    with runtime.db.session(transaction="write") as session:
        return writes.unlink_master(session, collection_id, master_id)


def collect_capture_preset(session, row):
    if not hasattr(row, "binning_confirmed"):
        return
    camera_id = getattr(row, "camera_id", None)
    if not hasattr(row, "camera_id"):
        snapshot = row.equipment_snapshot
        camera_id = snapshot.get("camera_id") if snapshot else None
    camera_id = queries.current_camera_id(session, camera_id)
    if camera_id is not None:
        presets.collect(session, camera_id, data(row), automatic=True, binning_confirmed=row.binning_confirmed)


def publish(session, asset_id, plan, collection_id=None, index=0):
    """Recheck live equipment at publication and attach the file in the import's transaction."""
    kind = plan["kind"]
    key = collection_id if kind == "subframe_collection" else asset_id
    row = queries.find_resource(session, kind, key)
    if row is None:
        fields = plan["fields"]
        if kind in {"calibration_master", "image_result"}:
            fields = {**fields, "camera_id": queries.current_camera_id(session, fields.get("camera_id"))}
        if (filter_id := fields.get("filter_id")) and not queries.device_exists(session, filter_id):
            fields = {**fields, "filter_id": None, "filter_state": "unknown"}
        row = writes.create_resource(session, kind, key, fields)
        collect_capture_preset(session, row)
    writes.attach_file(session, asset_id, kind, row, index)
    return row


def publish_unclassified_subframe(session, asset_id, group, index):
    row = queries.find_resource(session, "subframe_collection", group.id)
    if row is None:
        base = group.data["name"].strip()[:120].rstrip()
        name, suffix_number = base, 2
        while queries.name_in_use(session, name):
            suffix = f" ({suffix_number})"
            name = base[:120 - len(suffix)].rstrip() + suffix
            suffix_number += 1
        fields = {"name": name, "frame_type": "unknown", "calibration_state": "unknown"}
        row = writes.create_resource(session, "subframe_collection", group.id, fields)
    writes.attach_file(session, asset_id, "subframe_collection", row, index)
    return row


def finish_bindings(session, row, plan):
    """A failed association leaves the enclosing successful import transaction intact."""
    if not plan["master_ids"]:
        return None
    try:
        with session.begin_nested():
            new_ids = queries.unbound_ids(session, row.id, plan["master_ids"])
            comparisons = queries.comparisons(session, {"fields": data(row), "master_ids": new_ids})
            if any(item["previous_master_id"] for item in comparisons):
                raise StorageError("REVISION_CONFLICT",
                                   diagnostic=FailureEvidence("bind_calibration_masters", "revision_mismatch"))
            writes.add_bindings(session, row.id, new_ids)
    except StorageError as exc:
        evidence = record_item_failure(exc, "bind_calibration_masters", "calibration_binding_rejected")
        return {**evidence, "master_ids": plan["master_ids"], "details": exc.details}
    return None


def inspect_folder(runtime, path, *, limit, after):
    names = runtime.imports.inspect_folder(path)
    if limit is None:
        return {"names": names}
    if after is not None and after not in names:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("inspect_source_folder", "revision_mismatch"))
    start = names.index(after) + 1 if after is not None else 0
    items = names[start:start + limit]
    return {"items": items, "total": len(names), "next": items[-1] if start + limit < len(names) else None}
