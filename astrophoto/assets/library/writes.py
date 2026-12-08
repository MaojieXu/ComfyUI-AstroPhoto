"""Mutations to file registrations in the caller's transaction."""

from sqlalchemy import delete, select, update

from ...core.clock import utc_now
from ...database.catalog_models import CollectionDirectory
from ...database.library_models import AssetAttributes, AssetImportFrame, FormalOutput, LibraryRecord
from ...database.models import Asset, AssetLocation
from ..catalog.writes import (
    register_output_image, remove_file_catalog, remove_master_bindings, touch_assets, touch_dates,
)
from ..projects.writes import unlink_resources
from .queries import NODE_RESULT_INTAKE


def remove_workspace_assets(session, record_ids):
    """Remove workspace assets and orphaned import groups within the caller's transaction."""
    groups = set()
    for start in range(0, len(record_ids), 500):
        groups.update(session.scalars(select(AssetImportFrame.group_id)
                      .where(AssetImportFrame.asset_id.in_(record_ids[start:start + 500]))))
    remove_assets(session, record_ids)
    for group_id in groups:
        if not session.scalar(select(AssetImportFrame.asset_id).where(AssetImportFrame.group_id == group_id).limit(1)):
            session.execute(delete(LibraryRecord).where(LibraryRecord.id == group_id,
                                                       LibraryRecord.kind == "import_group"))


def remove_workspace_dependents(session, workspace, outputs, record_ids):
    """Delete workspace-owned rows and unlink surviving formal output sources."""
    session.execute(delete(CollectionDirectory).where(CollectionDirectory.workspace_id == workspace))
    for output in outputs:
        session.execute(delete(FormalOutput).where(FormalOutput.id == output.id))
    for start in range(0, len(record_ids), 500):
        session.execute(update(FormalOutput).where(FormalOutput.source_id.in_(record_ids[start:start + 500]))
                        .values(source_id=None))


def remove_workspace_row(session, row):
    """Remove the workspace row inside the caller's transaction."""
    session.delete(row)


def insert_asset(session, asset_id, name, size_bytes, mtime_ns):
    stamp = utc_now()
    record = Asset(id=asset_id, name=name, size_bytes=size_bytes, mtime_ns=mtime_ns,
                   created_at_utc=stamp, updated_at_utc=stamp)
    session.add(record)
    session.flush()
    return record


def insert_location(session, asset_id, *, location_id=None, **placement):
    session.add(AssetLocation(id=location_id or asset_id, asset_id=asset_id, **placement))


def add_attributes(session, asset_id, values):
    session.add(AssetAttributes(asset_id=asset_id, attributes=values))


def set_attributes(session, asset_id, row, values, *, reclassified_image=None):
    if row is None:
        add_attributes(session, asset_id, values)
    else:
        row.attributes = values
        row.revision += 1
    touched = [asset_id]
    if reclassified_image is not None:
        reclassified_image.revision += 1
        touch_dates(session, reclassified_image.id)
        touched.append(reclassified_image.id)
    touch_assets(session, touched)
    session.flush()


def detach_equipment(session, equipment_id):
    touched = []
    for row in session.scalars(select(AssetAttributes)):
        changes = {}
        if row.attributes.get("camera_id") == equipment_id:
            changes["camera_id"] = None
        ids = row.attributes.get("equipment_ids") or []
        if equipment_id in ids:
            changes["equipment_ids"] = [item for item in ids if item != equipment_id]
        if changes:
            row.attributes = {**row.attributes, **changes}
            row.revision += 1
            touched.append(row.asset_id)
    touch_assets(session, touched)


def remove_assets(session, record_ids, removed_collection_id=None):
    if not record_ids and removed_collection_id is None:
        return
    # Keep each statement within SQLite's parameter limit.
    batches = [record_ids[index:index + 500] for index in range(0, len(record_ids), 500)]
    for batch in batches:
        remove_master_bindings(session, batch)
        unlink_resources(session, ("video", "image_result"), batch)
    removed_ids = set(record_ids)
    for attrs in session.scalars(select(AssetAttributes)):
        if attrs.asset_id in removed_ids:
            continue
        removed = {field: None for field in ("source_asset_id", "calibration_source_asset_id")
                   if isinstance(value := attrs.attributes.get(field), str) and value in removed_ids}
        if removed_collection_id and attrs.attributes.get("source_collection_id") == removed_collection_id:
            removed["source_collection_id"] = None
        if removed:
            attrs.attributes = {**attrs.attributes, **removed}
            attrs.revision += 1
    for batch in batches:
        remove_file_catalog(session, batch)
        session.execute(delete(FormalOutput).where(FormalOutput.id.in_(batch)))
        session.execute(delete(AssetLocation).where(AssetLocation.asset_id.in_(batch)))
        session.execute(delete(Asset).where(Asset.id.in_(batch)))


def register_outputs(session, workspace_id, records):
    session.add_all([
        FormalOutput(id=output_id, workspace_id=workspace_id, relative_key=relative_key,
                     source_id=source_id, provenance=provenance)
        for output_id, relative_key, source_id, provenance in records
    ])


def register_image_result(session, record, attributes, *, name=None):
    register_output_image(session, record.id, record.name if name is None else name, attributes.get("notes"))
    add_attributes(session, record.id, attributes)
    session.flush()


def begin_node_result_intake(session, result_id, data):
    session.add(LibraryRecord(id=f"{NODE_RESULT_INTAKE}_{result_id}", kind=NODE_RESULT_INTAKE, data=data))


def record_node_result_copy(intent, staged_fingerprint):
    intent.data = {**intent.data, "fingerprint": staged_fingerprint}


def finish_node_result_intake(session, intent):
    session.delete(intent)
