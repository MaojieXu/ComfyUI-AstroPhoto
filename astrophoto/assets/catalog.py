"""Typed catalog validation and persistence."""

from datetime import UTC, datetime
from pathlib import Path
from unicodedata import normalize

from sqlalchemy import delete, func, select, tuple_

from ..core.errors import StorageError
from ..database.catalog_models import (
    AssetName, CalibrationBinding, CalibrationMaster, ImageResult, Subframe, SubframeCollection,
)
from ..database.catalog_models import CATALOG_MODELS as MODELS
from ..database.equipment_models import Equipment, OpticalTrain
from ..database.models import Asset, AssetLocation, StorageLocation
from ..database.library_models import AssetAttributes, LibraryRecord
from ..equipment.snapshots import train_members
from .library_rules import identifier, identifiers, label, properties
from .service import external_file

CAPTURE_PROPERTY_NAMES = {
    "exposure_seconds": "exposure", "iso": "iso", "gain": "gain", "offset": "offset",
    "binning": "binning", "readout_mode": "readout_mode", "temperature_c": "temperature",
}
MASTER_TYPES = {"dark", "bias", "dark_flat", "flat"}
OPTICAL_FIELDS = ("equipment_train_id", "filter_state", "filter_id")


def now():
    return datetime.now(UTC).isoformat()


def touch_dates(session, resource_id, *, created=False):
    key = 'catalog_dates_' + resource_id
    record = session.get(LibraryRecord, key)
    stamp = now()
    if record:
        record.data = {**date_fields(record), 'updated_at_utc': stamp}
    else:
        if not created:
            raise StorageError("RECOVERY_REQUIRED", "Catalog timestamp record is missing")
        session.add(LibraryRecord(id=key, kind='catalog_dates', data={
            'created_at_utc': stamp, 'updated_at_utc': stamp,
        }))


def forget_dates(session, resource_ids):
    session.execute(delete(LibraryRecord).where(
        LibraryRecord.id.in_(["catalog_dates_" + resource_id for resource_id in resource_ids])))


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


def read_dates(session, resource_id):
    return date_fields(session.get(LibraryRecord, "catalog_dates_" + resource_id))


def data(row, excluded=()):
    return {column.name: getattr(row, column.name) for column in row.__table__.columns
            if column.name not in excluded}


def require(session, model, key):
    row = session.get(model, identifier(key))
    if row is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND")
    return row


def choice(value, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise StorageError("INVALID_REQUEST")
    return value


def revision(row, expected):
    if type(expected) is not int or expected != row.revision:
        raise StorageError("REVISION_CONFLICT")


def name_key(name):
    return normalize("NFC", name.strip().casefold())


def check_name(session, name, resource_id=None):
    existing = session.get(AssetName, name_key(name))
    if existing and existing.resource_id != resource_id:
        raise StorageError("ASSET_NAME_CONFLICT", details={"name": name})


def reserve_name(session, name, resource_id):
    key = name_key(name)
    check_name(session, name, resource_id)
    existing = session.scalar(select(AssetName).where(AssetName.resource_id == resource_id))
    if existing:
        existing.name_key = key
    else:
        session.add(AssetName(name_key=key, resource_id=resource_id))
    session.flush()


def optical(session, fields):
    train_id, filter_id = fields.get("equipment_train_id"), fields.get("filter_id")
    state = choice(fields.get("filter_state", "unknown"), {"selected", "none", "unknown"})
    if (filter_id is not None) != (state == "selected"):
        raise StorageError("INVALID_LIBRARY_REFERENCE")
    train = require(session, OpticalTrain, train_id) if train_id is not None else None
    if train and (train.deleted_at_utc or train.archived_at_utc):
        raise StorageError("INVALID_LIBRARY_REFERENCE")
    members = train_members(session, train) if train else None
    if filter_id is not None and (not train or filter_id not in train.filter_ids):
        raise StorageError("INVALID_LIBRARY_REFERENCE")
    selected = require(session, Equipment, filter_id) if filter_id is not None else None
    if selected and (selected.equipment_type != "filter" or selected.archived_at_utc):
        raise StorageError("INVALID_LIBRARY_REFERENCE")
    snapshot = data(train) if train else None
    if train:
        snapshot["components"] = [data(row) for row in members]
    return {"equipment_train_id": train_id, "equipment_snapshot": snapshot, "filter_state": state,
            "filter_id": filter_id, "filter_snapshot": data(selected) if selected else None}


def prepare(session, body):
    """Validate explicit metadata and freeze the selected optical train at preflight."""
    if not isinstance(body, dict):
        raise StorageError("INVALID_REQUEST")
    body = dict(body)
    master_type = body.get("master_type")
    if master_type is not None and body.get("kind") == "image_result":
        choice(master_type, MASTER_TYPES | {"light", "unknown"})
        if body.get("asset_type") != "master_frame":
            raise StorageError("INVALID_REQUEST")
        if master_type in MASTER_TYPES:
            body.update(kind="calibration_master")
            body.pop("asset_type", None)
    kind = choice(body.get("kind"), MODELS)
    allowed = {"kind", "name", "notes"}
    if kind == "image_result":
        allowed.update(("asset_type", "master_type"))
    allowed.update(OPTICAL_FIELDS)
    ordinary_master = kind == "image_result" and body.get("asset_type") == "master_frame"
    if kind in {"subframe_collection", "calibration_master"} or ordinary_master:
        allowed.update(CAPTURE_PROPERTY_NAMES)
    if ordinary_master:
        allowed.add("source_collection_id")
    if kind == "subframe_collection":
        allowed.update(("frame_type", "calibration_state", "master_ids"))
    if kind == "calibration_master":
        allowed.update(("master_type", "source_collection_id", "camera_id"))
    if body.keys() - allowed:
        raise StorageError("INVALID_REQUEST")
    notes = body.get("notes")
    fields = {"name": label(body.get("name")), "notes": label(notes, 4000) if notes is not None else None}
    source = None
    if kind == "calibration_master":
        fields["type"] = choice(body.get("master_type"), MASTER_TYPES)
        if body.get("source_collection_id") is not None:
            source = require(session, SubframeCollection, body["source_collection_id"])
            if source.frame_type != fields["type"]:
                raise StorageError("INVALID_CALIBRATION_MASTER")
        fields["source_collection_id"] = source.id if source else None
    if ordinary_master:
        source = (require(session, SubframeCollection, body["source_collection_id"])
                  if body.get("source_collection_id") is not None else None)
        if source and master_type is not None and master_type != "unknown" and source.frame_type != master_type:
            raise StorageError("INVALID_CALIBRATION_MASTER")
        fields["source_collection_id"] = source.id if source else None
    if kind in {"subframe_collection", "calibration_master"} or ordinary_master:
        values = properties({property_name: body[key] for key, property_name in CAPTURE_PROPERTY_NAMES.items() if key in body})
        fields.update({key: values.get(property_name, getattr(source, key, None)) for key, property_name in CAPTURE_PROPERTY_NAMES.items()})
    if source and not any(key in body for key in OPTICAL_FIELDS):
        fields.update({key: getattr(source, key) for key in (*OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot")})
    else:
        fields.update(optical(session, body))
    if kind == "calibration_master":
        camera_id, camera_snapshot = (
            camera_binding(session, body["camera_id"]) if "camera_id" in body
            else inherited_camera_binding(session, fields["equipment_snapshot"])
        )
        fields.update(camera_id=camera_id, camera_snapshot=camera_snapshot)
    masters = []
    if kind == "subframe_collection":
        fields["frame_type"] = choice(body.get("frame_type", "unknown"), MASTER_TYPES | {"light", "unknown"})
        fields["calibration_state"] = choice(body.get("calibration_state", "unknown"),
                                             {"unknown", "calibrated", "uncalibrated"})
        masters = identifiers(body.get("master_ids", []))
    plan = {"kind": kind, "fields": fields, "master_ids": masters}
    if master_type is not None:
        plan["master_type"] = master_type
    plan["asset_type"] = (choice(body.get("asset_type", "image_result"), {"master_frame", "image_result"})
                          if kind == "image_result" else "master_frame" if kind == "calibration_master" else kind)
    return plan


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
    values = {"camera_id": (snapshot["camera_id"] if snapshot is not None else None, master_camera)}
    for key in ("iso", "gain", "offset", "binning", "readout_mode"):
        values[key] = (fields[key], getattr(master, key))
    # ISO and gain describe different capture modes. Skip the unused parameter
    # when both sides supplied the other one.
    for key, other in (("iso", "gain"), ("gain", "iso")):
        if values[key] == (None, None) and None not in values[other]:
            del values[key]
    if master.type in {"dark", "dark_flat"}:
        values["exposure_seconds"] = (fields["exposure_seconds"], master.exposure_seconds)
    if master.type == "flat":
        values.update(equipment_train_id=(fields["equipment_train_id"], master.equipment_train_id),
                      filter=(capture_filter(fields["filter_state"], fields["filter_id"], fields.get("filter_snapshot")),
                              capture_filter(master.filter_state, master.filter_id, master.filter_snapshot)),
                      optical_state=(None, None))
    result = {}
    for key, (actual, expected) in values.items():
        if actual in (None, "unknown") or expected in (None, "unknown"):
            status = "unknown"
        else:
            status = "match" if actual == expected else "difference"
        result[key] = {"status": status, "actual": actual, "expected": expected}
    return result


def binding_types(frame_type):
    return {"light": {"dark", "bias", "flat"}, "flat": {"bias", "dark_flat"}}.get(frame_type, set())


def assign_masters(session, collection_id, master_ids, *, preview=False):
    if type(preview) is not bool:
        raise StorageError("INVALID_REQUEST")
    keys = identifiers(master_ids)
    collection = require(session, SubframeCollection, collection_id)
    rows = comparisons(session, {"fields": data(collection), "master_ids": keys})
    if not preview:
        bind(session, collection, keys)
    return {"items": rows}


def unlink_master(session, collection_id, master_id):
    key = identifier(collection_id), identifier(master_id)
    row = session.get(CalibrationBinding, key)
    if row:
        session.delete(row)
        touch_dates(session, key[0])
    return {"deleted": True}


def update_collection_capture(session, row, body):
    """Update capture rules and dependent records in the caller's transaction."""
    frame_type = (choice(body["frame_type"], MASTER_TYPES | {"light", "unknown"})
                  if "frame_type" in body else row.frame_type)
    if frame_type != row.frame_type:
        allowed = binding_types(frame_type)
        bound = session.execute(select(CalibrationBinding, CalibrationMaster.type).join(
            CalibrationMaster, CalibrationBinding.master_id == CalibrationMaster.id
        ).where(CalibrationBinding.collection_id == row.id))
        for binding, master_type in bound:
            if master_type not in allowed:
                session.delete(binding)
        for master_source in session.scalars(select(CalibrationMaster).where(CalibrationMaster.source_collection_id == row.id)):
            if master_source.type != frame_type:
                master_source.source_collection_id = None
        sources = session.execute(select(ImageResult, AssetAttributes.attributes).outerjoin(
            AssetAttributes, ImageResult.id == AssetAttributes.asset_id
        ).where(ImageResult.source_collection_id == row.id))
        for image_source, attrs in sources:
            result_type = result_type_from_attributes(attrs)
            if (result_type == "master_frame" or "master_type" in attrs) and attrs["master_type"] not in ("unknown", frame_type):
                image_source.source_collection_id = None
        row.frame_type = frame_type
    if "calibration_state" in body:
        row.calibration_state = choice(body["calibration_state"], {"unknown", "calibrated", "uncalibrated"})
    values = properties({property_name: body[key] for key, property_name in CAPTURE_PROPERTY_NAMES.items() if key in body})
    for key, property_name in CAPTURE_PROPERTY_NAMES.items():
        if property_name in values:
            setattr(row, key, values[property_name])
    if "frame_type" in body or "calibration_state" in body:
        for attrs in session.scalars(select(AssetAttributes).join(Subframe, Subframe.id == AssetAttributes.asset_id)
                                     .where(Subframe.collection_id == row.id)):
            attrs.attributes = {**attrs.attributes, "usage": row.frame_type, "calibration_state": row.calibration_state}
            attrs.revision += 1


def current_camera_id(session, camera_id):
    camera = session.get(Equipment, camera_id) if camera_id else None
    return camera.id if camera and camera.equipment_type == "camera" else None


def inherited_camera_binding(session, snapshot):
    if snapshot is None:
        return None, None
    if not isinstance(snapshot, dict) or "camera_id" not in snapshot or not isinstance(snapshot.get("components"), list):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot")
    camera_id = snapshot["camera_id"]
    components = snapshot["components"]
    if any(not isinstance(item, dict) or "id" not in item or "equipment_type" not in item for item in components):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot components")
    historical = next((item for item in components if item["id"] == camera_id), None) if camera_id is not None else None
    if camera_id is not None and historical is None:
        raise StorageError("RECOVERY_REQUIRED", "Historical camera snapshot is missing")
    camera = session.get(Equipment, camera_id) if camera_id else None
    if (historical and historical["equipment_type"] != "camera") or (camera and camera.equipment_type != "camera"):
        raise StorageError("RECOVERY_REQUIRED", "Historical camera reference has an incorrect type")
    return camera.id if camera else None, historical


def camera_binding(session, camera_id):
    if camera_id is None:
        return None, None
    camera = require(session, Equipment, camera_id)
    if camera.equipment_type != "camera" or camera.archived_at_utc:
        raise StorageError("INVALID_LIBRARY_REFERENCE")
    return camera.id, data(camera)


def comparisons(session, plan):
    return [{"id": key, "name": master.name, "fields": comparison(plan["fields"], master)}
            for key in plan["master_ids"] for master in [require(session, CalibrationMaster, key)]]


def preflight(runtime, body, existing_id=None):
    with runtime.db.session(transaction="read") as session:
        plan = prepare(session, body)
        check_name(session, plan["fields"]["name"], existing_id)
        plan["comparison"] = comparisons(session, plan)
    return plan


def import_attributes(plan):
    # Prepare file metadata used for placement and asset details.
    fields = plan["fields"]
    kind = plan["kind"]
    if kind == "video":
        return {"file_kind": "video"}
    if kind == "subframe_collection":
        return {"role": "raw", "usage": fields["frame_type"], "calibration_state": fields["calibration_state"]}
    if kind == "calibration_master":
        return {"role": "master_frame", "usage": fields["type"], "master_type": fields["type"]}
    result = {"role": "processed" if plan["asset_type"] == "image_result" else "master_frame"}
    if plan.get("master_type") is not None:
        result["master_type"] = plan["master_type"]
    return result


def finish_bindings(session, row, plan):
    if not plan["master_ids"]:
        return None
    try:
        with session.begin_nested():
            bind(session, row, plan["master_ids"])
    except StorageError as exc:
        return {"code": exc.code, "master_ids": plan["master_ids"], "details": exc.details}
    return None


def bind(session, collection, masters):
    fields = data(collection)
    pending = [key for key in masters if session.get(CalibrationBinding, (collection.id, key)) is None]
    rows = comparisons(session, {"fields": fields, "master_ids": pending})
    for key in pending:
        session.add(CalibrationBinding(collection_id=collection.id, master_id=key, created_at_utc=now()))
    if pending:
        touch_dates(session, collection.id)
    return rows


def publish(session, asset_id, plan, collection_id=None, index=0):
    kind, fields = plan["kind"], plan["fields"]
    model = MODELS[kind]
    key = collection_id if kind == "subframe_collection" else asset_id
    row = session.get(model, key)
    if row is None:
        if kind == "calibration_master":
            fields = {**fields, "camera_id": current_camera_id(session, fields.get("camera_id"))}
        if (filter_id := fields.get("filter_id")) and session.get(Equipment, filter_id) is None:
            fields = {**fields, "filter_id": None, "filter_state": "unknown"}
        reserve_name(session, fields["name"], key)
        touch_dates(session, key, created=True)
        stamp = now()
        timestamps = {"created_at_utc": stamp, "updated_at_utc": stamp} if hasattr(model, "created_at_utc") else {}
        row = model(id=key, **fields, **timestamps)
        session.add(row)
        session.flush()
    if kind == "calibration_master" and session.get(ImageResult, key) is None:
        session.add(ImageResult(id=key, name=row.name, notes=row.notes, equipment_train_id=row.equipment_train_id,
                                equipment_snapshot=row.equipment_snapshot, filter_state=row.filter_state,
                                filter_id=row.filter_id, filter_snapshot=row.filter_snapshot))
        session.flush()
    if kind == "subframe_collection":
        session.add(Subframe(id=asset_id, collection_id=key, frame_index=index))
    return row


def publish_unclassified_subframe(session, asset_id, group, index):
    existing = session.get(SubframeCollection, group.id)
    if existing is None:
        base = group.data["name"].strip()[:120].rstrip()
        name, suffix_number = base, 2
        while session.get(AssetName, name_key(name)) is not None:
            suffix = f" ({suffix_number})"
            name = base[:120 - len(suffix)].rstrip() + suffix
            suffix_number += 1
    else:
        name = existing.name
    plan = {"kind": "subframe_collection",
            "fields": {"name": name, "frame_type": "unknown", "calibration_state": "unknown"}}
    return publish(session, asset_id, plan, group.id, index)


def location(runtime, session, key):
    row = runtime.assets._location(session, key)
    workspace = session.get(StorageLocation, row.workspace_id) if row.workspace_id else None
    return location_fields(session, row, workspace)


def location_fields(session, row, workspace):
    external = str(external_file(session, row)) if row.storage_mode == "external_reference" else None
    path = external or (str(Path(workspace.root_path) / row.relative_key) if workspace and row.relative_key else None)
    return {"storage_mode": row.storage_mode, "workspace_id": row.workspace_id,
            "external_path": external, "relative_path": row.relative_key, "file_path": path}


def collection_members(session, collection_id, *, after=None, limit=None, member_id=None):
    query = (select(Subframe, Asset, AssetLocation, StorageLocation)
             .select_from(Subframe)
             .join(Asset, Asset.id == Subframe.id)
             .outerjoin(AssetLocation, AssetLocation.asset_id == Subframe.id)
             .outerjoin(StorageLocation, StorageLocation.id == AssetLocation.workspace_id)
             .where(Subframe.collection_id == collection_id)
             .order_by(Subframe.frame_index, Subframe.id))
    if member_id is not None:
        query = query.where(Subframe.id == member_id)
    if after is not None:
        query = query.where(tuple_(Subframe.frame_index, Subframe.id) > after)
    if limit is not None:
        query = query.limit(limit)
    items = []
    for member, asset, registered, workspace in session.execute(query):
        if registered is None:
            raise StorageError("ASSET_NOT_FOUND")
        items.append({"id": member.id, "collection_id": collection_id, "file_name": asset.name,
                      "size_bytes": asset.size_bytes, **location_fields(session, registered, workspace)})
    return items


def view(runtime, session, kind, row, *, detail=False, bindings=False):
    result = data(row)
    result["asset_type"] = image_result_type(session, row.id) if kind == "image_result" else ("master_frame" if kind == "calibration_master" else kind)
    if kind == "calibration_master":
        result["master_type"] = result.pop("type")
    result.update(read_dates(session, row.id))
    if kind == "subframe_collection":
        result["count"] = session.scalar(select(func.count()).select_from(Subframe).where(Subframe.collection_id == row.id))
        facts = session.execute(select(Asset.name, AssetLocation.workspace_id).select_from(Subframe)
                                .join(Asset, Asset.id == Subframe.id)
                                .join(AssetLocation, AssetLocation.asset_id == Subframe.id)
                                .where(Subframe.collection_id == row.id)).all()
        result["extensions"] = sorted({Path(name).suffix.lstrip(".").lower() for name, _ in facts if Path(name).suffix})
        result["workspace_ids"] = sorted({workspace or "external" for _, workspace in facts})
        if detail:
            result["subframes"] = collection_members(session, row.id)
        if detail or bindings:
            result["master_ids"] = list(session.scalars(select(CalibrationBinding.master_id)
                                        .where(CalibrationBinding.collection_id == row.id)))
    else:
        result.update(location(runtime, session, row.id))
        asset = session.get(Asset, row.id)
        result["file_name"] = asset.name if asset else None
        result["extensions"] = [Path(asset.name).suffix.lstrip(".").lower()] if asset and Path(asset.name).suffix else []
        result["workspace_ids"] = [result["workspace_id"] or "external"]
        if kind == "image_result":
            master = session.get(CalibrationMaster, row.id)
            attrs = session.get(AssetAttributes, row.id)
            result["master_type"] = master.type if master else (attrs.attributes["master_type"] if result["asset_type"] == "master_frame" else None)
            if master:
                result["revision"] = master.revision
                for key in ("camera_id", "camera_snapshot", "source_collection_id", *CAPTURE_PROPERTY_NAMES):
                    result[key] = getattr(master, key)
                source = session.get(SubframeCollection, master.source_collection_id) if master.source_collection_id else None
                result["source_collection_name"] = source.name if source else None
            elif result["asset_type"] == "master_frame":
                source = session.get(SubframeCollection, row.source_collection_id) if row.source_collection_id else None
                result["source_collection_name"] = source.name if source else None
            else:
                for key in ("source_collection_id", *CAPTURE_PROPERTY_NAMES):
                    result.pop(key, None)
    return result


def result_type_from_attributes(attributes):
    role = attributes.get("role") if isinstance(attributes, dict) else None
    if not isinstance(role, str) or role not in {"processed", "master_frame"}:
        raise StorageError("RECOVERY_REQUIRED", "Image result role is missing or invalid")
    if role == "master_frame" and (not isinstance(attributes.get("master_type"), str)
                                    or attributes["master_type"] not in MASTER_TYPES | {"light", "unknown"}):
        raise StorageError("RECOVERY_REQUIRED", "Master frame purpose is missing or invalid")
    return "image_result" if role == "processed" else "master_frame"


def image_result_type(session, asset_id):
    attrs = session.get(AssetAttributes, asset_id)
    return result_type_from_attributes(attrs.attributes if attrs else None)


def update_resource(service, session, kind, resource_id, body, rename_directories):
    """Apply a catalog edit and its dependent changes within the caller-owned transaction."""
    body = dict(body)
    requested_kind = kind
    row = require(session, MODELS[kind], resource_id)
    if "revision" in body:
        current = session.get(CalibrationMaster, row.id) if kind == "image_result" else None
        revision(current or row, body["revision"])
    touch_dates(session, row.id)
    if "name" in body:
        reserve_name(session, label(body["name"]), row.id)
    image = row if kind == "image_result" else None
    if kind == "calibration_master":
        image = require(session, ImageResult, row.id)
        if "master_type" in body:
            requested_kind = "image_result"
    master = session.get(CalibrationMaster, row.id) if image else None
    old_master = data(master) if master else None
    desired = body.pop("master_type", None) if image else None
    if desired is not None:
        choice(desired, MASTER_TYPES | {"light", "unknown"})
        if image_result_type(session, image.id) != "master_frame":
            raise StorageError("INVALID_REQUEST")
        source_id = body.get("source_collection_id", master.source_collection_id if master else image.source_collection_id)
        source = require(session, SubframeCollection, source_id) if source_id is not None else None
        if source and desired != "unknown" and source.frame_type != desired:
            raise StorageError("INVALID_CALIBRATION_MASTER")
        if master and desired != master.type:
            session.execute(delete(CalibrationBinding).where(CalibrationBinding.master_id == master.id))
            image.revision = master.revision
            for key in (*CAPTURE_PROPERTY_NAMES, "source_collection_id"):
                setattr(image, key, getattr(master, key))
            session.delete(master)
            session.flush()
            master = None
        if desired in MASTER_TYPES and not master:
            config = {"kind": "calibration_master", "name": image.name, "notes": image.notes, "master_type": desired}
            if not old_master:
                config.update({key: getattr(image, key) for key in (*CAPTURE_PROPERTY_NAMES, "source_collection_id")})
            if old_master:
                config.update({key: old_master[key] for key in CAPTURE_PROPERTY_NAMES})
                if old_master.get("source_collection_id"):
                    config["source_collection_id"] = old_master["source_collection_id"]
            config.update({key: value for key, value in body.items() if key in (*CAPTURE_PROPERTY_NAMES, "camera_id", "source_collection_id")})
            plan = prepare(session, config)
            if set(body) & set(OPTICAL_FIELDS) or not body.get("source_collection_id"):
                plan["fields"].update({key: getattr(image, key) for key in (*OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot")})
                if "camera_id" not in body and not old_master:
                    plan["fields"]["camera_id"], plan["fields"]["camera_snapshot"] = inherited_camera_binding(
                        session, image.equipment_snapshot)
            if old_master and "camera_id" not in body:
                plan["fields"].update(camera_id=current_camera_id(session, old_master["camera_id"]),
                                      camera_snapshot=old_master["camera_snapshot"])
            stamp = now()
            master = CalibrationMaster(id=image.id, revision=image.revision, created_at_utc=stamp, updated_at_utc=stamp, **plan["fields"])
            session.add(master)
            session.flush()
            for key in (*CAPTURE_PROPERTY_NAMES, "source_collection_id"):
                setattr(image, key, None)
        attrs = session.get(AssetAttributes, image.id)
        if attrs:
            attrs.attributes = {**attrs.attributes, "master_type": desired, "role": "master_frame"}
            attrs.revision += 1
    if image and not master and set(body) & {"camera_id", "source_collection_id", *CAPTURE_PROPERTY_NAMES}:
        if image_result_type(session, image.id) != "master_frame" or "camera_id" in body:
            raise StorageError("INVALID_REQUEST")
        if "source_collection_id" in body:
            source_id = body["source_collection_id"]
            source = require(session, SubframeCollection, source_id) if source_id is not None else None
            attrs = session.get(AssetAttributes, image.id)
            master_type = desired if desired is not None else attrs.attributes["master_type"]
            if source and master_type != "unknown" and source.frame_type != master_type:
                raise StorageError("INVALID_CALIBRATION_MASTER")
            image.source_collection_id = source.id if source else None
        values = properties({property_name: body[key] for key, property_name in CAPTURE_PROPERTY_NAMES.items() if key in body})
        for key, property_name in CAPTURE_PROPERTY_NAMES.items():
            if property_name in values:
                setattr(image, key, values[property_name])
    if master:
        kind, row = "calibration_master", master
    if kind == "calibration_master":
        if "camera_id" in body:
            row.camera_id, row.camera_snapshot = camera_binding(session, body["camera_id"])
        if "source_collection_id" in body:
            source_id = body["source_collection_id"]
            source = require(session, SubframeCollection, source_id) if source_id is not None else None
            if source and source.frame_type != row.type:
                raise StorageError("INVALID_CALIBRATION_MASTER")
            row.source_collection_id = source.id if source else None
        values = properties({property_name: body[key] for key, property_name in CAPTURE_PROPERTY_NAMES.items() if key in body})
        for key, property_name in CAPTURE_PROPERTY_NAMES.items():
            if property_name in values:
                setattr(row, key, values[property_name])
    if kind == "subframe_collection":
        update_collection_capture(session, row, body)
    if "name" in body:
        new_name = label(body["name"])
        if new_name != row.name:
            rename_directories(session, kind, row.id, new_name)
        row.name = new_name
    if "notes" in body:
        row.notes = label(body["notes"], 4000) if body["notes"] is not None else None
    if set(body) & set(OPTICAL_FIELDS):
        values = {key: body.get(key, getattr(row, key)) for key in OPTICAL_FIELDS}
        train_changed = values["equipment_train_id"] != row.equipment_train_id
        if train_changed:
            values.update(filter_id=body.get("filter_id"), filter_state=body.get("filter_state", "unknown"))
        binding = optical(session, values)
        if not train_changed:
            binding.pop("equipment_snapshot")
        for key, value in binding.items():
            setattr(row, key, value)
        if kind == "calibration_master" and train_changed and "camera_id" not in body:
            row.camera_id, row.camera_snapshot = inherited_camera_binding(session, row.equipment_snapshot)
    if hasattr(row, "updated_at_utc"):
        row.updated_at_utc = now()
    row.revision += 1
    if kind == "calibration_master":
        image = image or session.get(ImageResult, row.id)
        if image:
            for key in ("name", "notes", "equipment_train_id", "equipment_snapshot", "filter_state", "filter_id", "filter_snapshot"):
                setattr(image, key, getattr(row, key))
            image.revision += 1
    if requested_kind == "image_result" and image:
        return view(service, session, "image_result", image, detail=True)
    return view(service, session, kind, row, detail=True)
