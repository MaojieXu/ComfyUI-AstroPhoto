"""SQLAlchemy read operations and file record projections."""

from pathlib import Path

from sqlalchemy import func, select

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import (
    CATALOG_MODELS, CalibrationMaster, CollectionDirectory, ImageResult, Subframe, SubframeCollection, Video,
)
from ...database.equipment_models import Equipment, OpticalTrain
from ...database.library_models import AssetAttributes, AssetImportFrame, FormalOutput, LibraryRecord
from ...database.models import Asset, AssetLocation, StorageLocation
from ...equipment.devices.queries import NOT_DELETED


def existing_asset(session, asset_id):
    return session.get(Asset, asset_id)


NODE_RESULT_INTAKE = "node_result_intake"


def node_result_intent(session, result_id):
    row = session.get(LibraryRecord, f"{NODE_RESULT_INTAKE}_{result_id}")
    if row is not None and row.kind != NODE_RESULT_INTAKE:
        raise StorageError("RECOVERY_REQUIRED", "Invalid node result intake record",
                           diagnostic=FailureEvidence("resolve_node_result", "read_failed"))
    return row


def node_result_intents(session):
    return list(session.scalars(select(LibraryRecord).where(LibraryRecord.kind == NODE_RESULT_INTAKE)))


def asset(session, asset_id):
    row = existing_asset(session, asset_id)
    if row is None:
        raise StorageError("ASSET_NOT_FOUND", diagnostic=FailureEvidence("resolve_asset", "lookup_missing"))
    return row


def location(session, asset_id):
    row = session.scalar(select(AssetLocation).where(AssetLocation.asset_id == asset_id))
    if row is None:
        raise StorageError("ASSET_NOT_FOUND", diagnostic=FailureEvidence("resolve_asset", "lookup_missing"))
    return row


def collection_folder(session, collection_id):
    group = session.get(SubframeCollection, collection_id)
    if group is None:
        raise StorageError("ASSET_NOT_FOUND", diagnostic=FailureEvidence("resolve_collection", "lookup_missing"))
    directory = session.scalar(select(CollectionDirectory).where(CollectionDirectory.collection_id == collection_id))
    if directory is None:
        raise StorageError("SOURCE_NOT_FOUND", "Subframe group has no folder",
                           diagnostic=FailureEvidence("resolve_collection", "state_conflict"))
    return directory


def registered_ids(session, path):
    """Prefer a formal output when the same resolved path is registered twice."""
    asset_id = None
    for workspace in session.scalars(select(StorageLocation)):
        try:
            relative = path.relative_to(Path(workspace.root_path)).as_posix()
        except ValueError:
            continue
        output_id = session.scalar(select(FormalOutput.id).where(
            FormalOutput.workspace_id == workspace.id, FormalOutput.relative_key == relative))
        if output_id is not None:
            return asset_id, output_id
        if asset_id is None:
            asset_id = session.scalar(select(AssetLocation.asset_id).where(
                AssetLocation.workspace_id == workspace.id, AssetLocation.relative_key == relative))
    return asset_id, None


def asset_locations(session, after, limit):
    return session.execute(select(Asset, AssetLocation).join(AssetLocation)
                           .where(Asset.id > after).order_by(Asset.id).limit(limit + 1)).all()


def list_fits_assets(session, after="", limit=100):
    name = func.lower(Asset.name)
    return session.execute(select(Asset.id, Asset.name).where(
        Asset.id > after, (name.endswith(".fit") | name.endswith(".fits") | name.endswith(".fts"))
    ).order_by(Asset.id).limit(limit + 1)).all()


def formal_output(session, output_id):
    return session.get(FormalOutput, output_id)


def has_session_outputs(session, workspace_id, run_id):
    return session.scalar(select(FormalOutput.id).where(
        FormalOutput.workspace_id == workspace_id, FormalOutput.provenance["run_id"].as_string() == run_id,
    ).limit(1)) is not None


def attributes(session, asset_id):
    row = session.get(AssetAttributes, asset_id)
    return row.attributes if row else {}


def asset_fields(record, placement, details, frame, typed=None):
    attrs = details.attributes if details else {}
    result = {
        "id": record.id, "name": typed.name if typed else record.name,
        "size_bytes": record.size_bytes, "mtime_ns": str(record.mtime_ns),
        "revision": details.revision if details else 0, "attributes": attrs,
        "workspace_id": placement.workspace_id,
        "import_group_id": frame.group_id if frame else None, "import_index": frame.frame_index if frame else None,
        "created_at_utc": record.created_at_utc, "updated_at_utc": record.updated_at_utc,
    }
    if typed is not None:
        result["attributes"] = {**attrs, "notes": typed.notes}
        result["catalog_resource"] = next(kind for kind, model in CATALOG_MODELS.items() if type(typed) is model)
    return result


def asset_data(session, record):
    placement = location(session, record.id)
    typed = next((row for model in (CalibrationMaster, ImageResult, Video)
                  if (row := session.get(model, record.id)) is not None), None)
    result = asset_fields(record, placement, session.get(AssetAttributes, record.id),
                          session.get(AssetImportFrame, record.id), typed)
    return result, placement


def group_locations(session, group_id):
    return session.scalars(select(AssetLocation).join(Subframe, Subframe.id == AssetLocation.asset_id)
                           .where(Subframe.collection_id == group_id))


def matches(value, match):
    if isinstance(value, list):
        return match in value
    if value is None:
        return match == "unknown"
    if type(value) in (int, float):
        return value == match
    return str(value).casefold() == match.casefold()


def file_rows(session, *, asset_ids=None, group_id=None, exclude_calibration=False):
    selection = select(Asset, AssetLocation, AssetAttributes, AssetImportFrame, Video, ImageResult, CalibrationMaster).join(
        AssetLocation, AssetLocation.asset_id == Asset.id
    ).outerjoin(AssetAttributes, AssetAttributes.asset_id == Asset.id).outerjoin(
        AssetImportFrame, AssetImportFrame.asset_id == Asset.id).outerjoin(
        Video, Video.id == Asset.id).outerjoin(ImageResult, ImageResult.id == Asset.id).outerjoin(
        CalibrationMaster, CalibrationMaster.id == Asset.id).order_by(Asset.id)
    if exclude_calibration:
        selection = selection.where(CalibrationMaster.id.is_(None))
    if group_id:
        selection = selection.outerjoin(Subframe, Subframe.id == Asset.id)
        selection = selection.where(Subframe.id.is_(None) if group_id == "ungrouped" else Subframe.collection_id == group_id)
    if asset_ids is not None:
        selection = selection.where(Asset.id.in_(asset_ids))
    for record, placement, details, frame, video, image, master in session.execute(selection):
        yield asset_fields(record, placement, details, frame, master or image or video), placement


def search_assets(session, query):
    group_id = query.get("import_group_id")
    ids = query.get("asset_ids")
    locations, rows = {}, []
    for row, placement in file_rows(session, asset_ids=ids or None,
                                    group_id=group_id, exclude_calibration=query.get("exclude_calibration") == "true"):
        rows.append(row)
        locations[row["id"]] = placement
    if term := query.get("q", "").strip().casefold():
        rows = [row for row in rows if any(
            term in str(value).casefold() for value in (row["name"], row["attributes"].get("target"),
                                                        row["attributes"].get("notes")) if value is not None)]
    for key, value in query.get("attributes", {}).items():
        rows = [row for row in rows if matches(row["attributes"].get(key), value)]
    for key in ("workspace_id",):
        if key in query:
            rows = [row for row in rows if matches(row[key], query[key])]
    if "extension" in query:
        suffix = "." + query["extension"].lstrip(".").casefold()
        rows = [row for row in rows if Path(row["name"]).suffix.casefold() == suffix]
    sort = query.get("sort", "import_index" if group_id and group_id != "ungrouped" else "id")
    field = sort.removeprefix("-")

    def value_for(row):
        value = row.get(field, row["attributes"].get(field))
        if field == "mtime_ns":
            return int(value)
        return value.casefold() if isinstance(value, str) else value

    known = [row for row in rows if value_for(row) is not None]
    missing = [row for row in rows if value_for(row) is None]
    known.sort(key=value_for, reverse=sort.startswith("-"))
    return known + missing, locations


def equipment_types(session, attrs):
    ids = set(attrs.get("equipment_ids") or [])
    if camera := attrs.get("camera_id"):
        ids.add(camera)
    if not ids:
        return {}
    return dict(session.execute(
        select(Equipment.id, Equipment.equipment_type).where(Equipment.id.in_(ids), NOT_DELETED)).all())


def optical_train(session, train_id):
    return session.get(OpticalTrain, train_id)


def collection_exists(session, collection_id):
    return session.get(SubframeCollection, collection_id) is not None


def edit_target(session, asset_id):
    return (asset(session, asset_id), session.get(AssetAttributes, asset_id), session.get(Subframe, asset_id),
            session.get(CalibrationMaster, asset_id), session.get(ImageResult, asset_id))
