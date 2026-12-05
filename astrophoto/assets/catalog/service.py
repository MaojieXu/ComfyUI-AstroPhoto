"""Catalog use cases and the transactions that bind their database operations."""

from ...core.errors import StorageError
from ...database.catalog_models import CATALOG_MODELS, SubframeCollection
from ..library.managed_rename import catalog_edit
from . import planning, queries, selections, writes
from .rules import (
    CAPTURE_PROPERTY_NAMES, MASTER_TYPES, OPTICAL_FIELDS, binding_types, data, result_type_from_attributes, revision,
)


def list_resources(runtime, kind, filters):
    with runtime.db.session(transaction="read") as session:
        return queries.list_resources(session, kind, filters)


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
            raise StorageError("INVALID_CALIBRATION_MASTER")
    return source_id


def _master_fields(session, image, previous, purpose, patch):
    source_fields = (*CAPTURE_PROPERTY_NAMES, "source_collection_id")
    config = {"kind": "calibration_master", "name": image.name, "notes": image.notes, "master_type": purpose}
    config.update({field: previous[field] if previous else getattr(image, field) for field in source_fields})
    config.update({field: patch[field] for field in (*source_fields, "camera_id") if field in patch})
    fields = planning.prepare(session, config)["fields"]
    if set(patch).intersection(OPTICAL_FIELDS) or not patch.get("source_collection_id"):
        fields.update({key: getattr(image, key) for key in (*OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot")})
        if previous is None and "camera_id" not in patch:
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
        if result_type_from_attributes(metadata) != "master_frame" or "camera_id" in patch:
            raise StorageError("INVALID_REQUEST")
        purpose = metadata["master_type"]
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
    elif calibration_master and "camera_id" not in patch:
        changes["camera_id"], changes["camera_snapshot"] = queries.inherited_camera_binding(session, changes["equipment_snapshot"])
    return changes


def update_resource(session, kind, resource_id, patch, rename_directories):
    row, image, master = queries.edit_records(session, kind, resource_id)
    if "revision" in patch:
        revision(master or row, patch["revision"])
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
    if "notes" in patch:
        changes["notes"] = patch["notes"]
    if new_name is not None and new_name != target.name:
        rename_directories(session, target_kind, target.id, new_name)
        changes["name"] = new_name
    writes.revise_record(target, changes)
    if master is not None:
        writes.sync_master_image(image, master)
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


def assign_masters(session, collection_id, master_ids, *, preview=False):
    if type(preview) is not bool:
        raise StorageError("INVALID_REQUEST")
    collection = queries.require(session, SubframeCollection, collection_id)
    rows = queries.comparisons(session, {"fields": data(collection), "master_ids": master_ids})
    if not preview:
        writes.add_bindings(session, collection.id, queries.unbound_ids(session, collection.id, master_ids))
    return {"items": rows}


def assign(runtime, collection_id, master_ids, *, preview):
    with runtime.db.session(transaction="read" if preview else "write") as session:
        return assign_masters(session, collection_id, master_ids, preview=preview)


def unbind(runtime, collection_id, master_id):
    with runtime.db.session(transaction="write") as session:
        return writes.unlink_master(session, collection_id, master_id)


def publish(session, asset_id, plan, collection_id=None, index=0):
    """Recheck live equipment at publication and attach the file in the import's transaction."""
    kind = plan["kind"]
    key = collection_id if kind == "subframe_collection" else asset_id
    row = queries.find_resource(session, kind, key)
    if row is None:
        fields = plan["fields"]
        if kind == "calibration_master":
            fields = {**fields, "camera_id": queries.current_camera_id(session, fields.get("camera_id"))}
        if (filter_id := fields.get("filter_id")) and not queries.device_exists(session, filter_id):
            fields = {**fields, "filter_id": None, "filter_state": "unknown"}
        row = writes.create_resource(session, kind, key, fields)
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
            queries.comparisons(session, {"fields": data(row), "master_ids": new_ids})
            writes.add_bindings(session, row.id, new_ids)
    except StorageError as exc:
        return {"code": exc.code, "master_ids": plan["master_ids"], "details": exc.details}
    return None


def inspect_folder(runtime, path, *, limit, after):
    names = runtime.imports.inspect_folder(path)
    if limit is None:
        return {"names": names}
    if after is not None and after not in names:
        raise StorageError("REVISION_CONFLICT")
    start = names.index(after) + 1 if after is not None else 0
    items = names[start:start + limit]
    return {"items": items, "total": len(names), "next": items[-1] if start + limit < len(names) else None}
