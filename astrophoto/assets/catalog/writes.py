"""Catalog mutations in a caller-owned SQLAlchemy session."""

from sqlalchemy import delete, select, update

from ...core.clock import utc_now
from ...core.errors import StorageError
from ...database.catalog_models import (
    CATALOG_MODELS, AssetName, CalibrationBinding, CalibrationMaster, ImageResult, Subframe, SubframeCollection, Video,
)
from ...database.library_models import AssetAttributes, LibraryRecord
from .queries import check_name
from ...database.models import Asset
from .rules import CAPTURE_PROPERTY_NAMES, OPTICAL_FIELDS, date_fields, name_key, subframe_usage


def touch_assets(session, asset_ids):
    """Record a change on the file identity rows behind a catalog resource."""
    ids = list(asset_ids)
    if not ids:
        return
    stamp = utc_now()
    # Keep each statement within SQLite's parameter limit.
    for index in range(0, len(ids), 500):
        session.execute(update(Asset).where(Asset.id.in_(ids[index:index + 500])).values(updated_at_utc=stamp))


def touch_dates(session, resource_id, *, created=False):
    key = 'catalog_dates_' + resource_id
    record = session.get(LibraryRecord, key)
    stamp = utc_now()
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


def remove_master_bindings(session, asset_ids):
    session.execute(delete(CalibrationBinding).where(CalibrationBinding.master_id.in_(asset_ids)))


def remove_file_catalog(session, asset_ids):
    forget_dates(session, asset_ids)
    session.execute(delete(LibraryRecord).where(
        LibraryRecord.kind == "catalog_source", LibraryRecord.data["asset_id"].as_string().in_(asset_ids)))
    session.execute(delete(CalibrationMaster).where(CalibrationMaster.id.in_(asset_ids)))


def register_output_image(session, record_id, name, notes):
    reserve_name(session, name, record_id)
    touch_dates(session, record_id, created=True)
    stamp = utc_now()
    session.add(ImageResult(id=record_id, name=name, notes=notes, created_at_utc=stamp, updated_at_utc=stamp))


def reserve_name(session, name, resource_id):
    key = name_key(name)
    check_name(session, name, resource_id)
    existing = session.scalar(select(AssetName).where(AssetName.resource_id == resource_id))
    if existing:
        existing.name_key = key
    else:
        session.add(AssetName(name_key=key, resource_id=resource_id))
    session.flush()


def unlink_master(session, collection_id, master_id):
    key = collection_id, master_id
    row = session.get(CalibrationBinding, key)
    if row:
        session.delete(row)
        touch_dates(session, key[0])
    return {"deleted": True}


def add_bindings(session, collection_id, new_masters):
    for key in new_masters:
        master = session.get(CalibrationMaster, key)
        same_type = select(CalibrationMaster.id).where(CalibrationMaster.type == master.type, CalibrationMaster.id != key)
        session.execute(delete(CalibrationBinding).where(
            CalibrationBinding.collection_id == collection_id, CalibrationBinding.master_id.in_(same_type)))
        session.add(CalibrationBinding(collection_id=collection_id, master_id=key, created_at_utc=utc_now()))
    if new_masters:
        touch_dates(session, collection_id)


def change_frame_type(session, group, frame_type, compatible_types, incompatible_images):
    incompatible_masters = select(CalibrationMaster.id).where(CalibrationMaster.type.not_in(compatible_types))
    session.execute(delete(CalibrationBinding).where(
        CalibrationBinding.collection_id == group.id, CalibrationBinding.master_id.in_(incompatible_masters)))
    session.execute(update(CalibrationMaster).where(
        CalibrationMaster.source_collection_id == group.id, CalibrationMaster.type != frame_type
    ).values(source_collection_id=None))
    for image in incompatible_images:
        image.source_collection_id = None
    group.frame_type = frame_type


def sync_member_usage(session, group):
    records = select(AssetAttributes).join(Subframe, Subframe.id == AssetAttributes.asset_id).where(
        Subframe.collection_id == group.id)
    changed = []
    for record in session.scalars(records):
        record.attributes = {**record.attributes, **subframe_usage(group.frame_type, group.calibration_state)}
        record.revision += 1
        changed.append(record.asset_id)
    touch_assets(session, changed)


def change_fields(row, values):
    for field, value in values.items():
        setattr(row, field, value)


def revise_record(session, row, values):
    change_fields(row, values)
    row.updated_at_utc = utc_now()
    row.revision += 1
    touch_assets(session, [row.id])


def remove_master_role(session, image, master):
    remove_master_bindings(session, [master.id])
    image.revision = master.revision
    for key in (*CAPTURE_PROPERTY_NAMES, "binning_confirmed", "camera_id", "camera_snapshot", "source_collection_id"):
        setattr(image, key, getattr(master, key))
    session.delete(master)
    session.flush()


def add_master_role(session, image, fields):
    stamp = utc_now()
    master = CalibrationMaster(id=image.id, revision=image.revision, created_at_utc=stamp, updated_at_utc=stamp, **fields)
    session.add(master)
    session.flush()
    for key in (*CAPTURE_PROPERTY_NAMES, "source_collection_id"):
        setattr(image, key, None)
    image.binning_confirmed = False
    return master


def record_master_type(session, image_id, master_type):
    attributes = session.get(AssetAttributes, image_id)
    if attributes:
        attributes.attributes = {**attributes.attributes, "master_type": master_type, "usage": master_type, "role": "master_frame"}
        attributes.revision += 1


def sync_master_image(image, master):
    for field in ("name", "notes", *OPTICAL_FIELDS, "equipment_snapshot", "filter_snapshot", "camera_id", "camera_snapshot"):
        setattr(image, field, getattr(master, field))
    image.revision += 1


def create_resource(session, kind, key, fields):
    model = CATALOG_MODELS[kind]
    reserve_name(session, fields["name"], key)
    touch_dates(session, key, created=True)
    stamp = utc_now()
    row = model(id=key, created_at_utc=stamp, updated_at_utc=stamp, **fields)
    session.add(row)
    session.flush()
    return row


def attach_file(session, asset_id, kind, row, index):
    if kind == "calibration_master" and session.get(ImageResult, row.id) is None:
        session.add(ImageResult(id=row.id, name=row.name, notes=row.notes, equipment_train_id=row.equipment_train_id,
                                equipment_snapshot=row.equipment_snapshot, filter_state=row.filter_state,
                                filter_id=row.filter_id, filter_snapshot=row.filter_snapshot,
                                camera_id=row.camera_id, camera_snapshot=row.camera_snapshot))
        session.flush()
    elif kind == "subframe_collection":
        session.add(Subframe(id=asset_id, collection_id=row.id, frame_index=index))


def touch_collection(session, row):
    row.updated_at_utc = utc_now()
    row.revision += 1
    touch_dates(session, row.id)


def detach_equipment(session, equipment_id):
    """Clear live references when a device is deleted, retaining the capture-time snapshots."""
    for model in (CalibrationMaster, ImageResult):
        session.execute(update(model).where(model.camera_id == equipment_id).values(camera_id=None))
    for model in (CalibrationMaster, ImageResult, SubframeCollection, Video):
        session.execute(update(model).where(model.filter_id == equipment_id).values(filter_id=None, filter_state="unknown"))
