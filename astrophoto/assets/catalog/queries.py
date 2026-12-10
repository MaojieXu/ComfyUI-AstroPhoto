"""SQLAlchemy reads and public projections for classified assets."""

from pathlib import Path

from sqlalchemy import func, select, tuple_

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import (
    CATALOG_MODELS, AssetName, CalibrationBinding, CalibrationMaster, ImageResult, ProjectNode, Subframe, SubframeCollection,
)
from ...database.equipment_models import OpticalTrain
from ...database.library_models import AssetAttributes, LibraryRecord
from ...database.models import Asset, AssetLocation, StorageLocation
from ...equipment.devices import queries as device_queries
from ...equipment.snapshots import train_members
from ..library.queries import location as asset_location
from ..library_rules import identifier
from ..pagination import filtered_page
from .rules import (
    CAPTURE_PROPERTY_NAMES, binding_types, choice, comparison, data, date_fields, name_key, result_type_from_attributes,
)


def read_dates(session, resource_id):
    return date_fields(session.get(LibraryRecord, "catalog_dates_" + resource_id))


def require(session, model, key):
    row = session.get(model, identifier(key))
    if row is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                           diagnostic=FailureEvidence("resolve_record", "lookup_missing"))
    return row


def check_name(session, name, resource_id=None):
    existing = session.get(AssetName, name_key(name))
    if existing and existing.resource_id != resource_id:
        raise StorageError("ASSET_NAME_CONFLICT", details={"name": name},
                           diagnostic=FailureEvidence("reserve_catalog_name", "duplicate_resource"))


def name_in_use(session, name):
    return session.get(AssetName, name_key(name)) is not None


def collection_by_name(session, name):
    entry = session.get(AssetName, name_key(name))
    row = session.get(SubframeCollection, entry.resource_id) if entry else None
    if row is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": name},
                           diagnostic=FailureEvidence("resolve_record", "lookup_missing"))
    return row


def master_by_name(session, name):
    entry = session.get(AssetName, name_key(name))
    row = session.get(CalibrationMaster, entry.resource_id) if entry else None
    if row is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": name},
                           diagnostic=FailureEvidence("resolve_record", "lookup_missing"))
    return row


def find_resource(session, kind, key):
    return session.get(CATALOG_MODELS[kind], key)


def device_exists(session, key):
    return device_queries.get(session, key) is not None


def _require_device(session, key):
    device = device_queries.get(session, identifier(key))
    if device is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                           diagnostic=FailureEvidence("resolve_record", "lookup_missing"))
    return device


def optical(session, fields):
    train_id, filter_id = fields.get("equipment_train_id"), fields.get("filter_id")
    state = choice(fields.get("filter_state", "unknown"), {"selected", "none", "unknown"})
    if (filter_id is not None) != (state == "selected"):
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("resolve_optical_binding", "state_conflict"))
    train = require(session, OpticalTrain, train_id) if train_id is not None else None
    if train and train.deleted_at_utc:
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("resolve_optical_binding", "state_conflict"))
    members = train_members(session, train) if train else None
    if filter_id is not None and (not train or filter_id not in train.filter_ids):
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("resolve_optical_binding", "lookup_missing"))
    selected = _require_device(session, filter_id) if filter_id is not None else None
    if selected and selected.equipment_type != "filter":
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("resolve_optical_binding", "state_conflict"))
    snapshot = data(train) if train else None
    if train:
        snapshot["components"] = [device_queries.public_record(row) for row in members]
    return {"equipment_train_id": train_id, "equipment_snapshot": snapshot, "filter_state": state,
            "filter_id": filter_id, "filter_snapshot": device_queries.public_record(selected) if selected else None}


def current_camera_id(session, camera_id):
    camera = device_queries.get(session, camera_id) if camera_id else None
    return camera.id if camera and camera.equipment_type == "camera" else None


def inherited_camera_binding(session, snapshot):
    if snapshot is None:
        return None, None
    if not isinstance(snapshot, dict) or "camera_id" not in snapshot or not isinstance(snapshot.get("components"), list):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot",
                           diagnostic=FailureEvidence("read_historical_optics", "read_failed"))
    camera_id = snapshot["camera_id"]
    components = snapshot["components"]
    if any(not isinstance(item, dict) or "id" not in item or "equipment_type" not in item for item in components):
        raise StorageError("RECOVERY_REQUIRED", "Invalid equipment snapshot components",
                           diagnostic=FailureEvidence("read_historical_optics", "read_failed"))
    historical = next((item for item in components if item["id"] == camera_id), None) if camera_id is not None else None
    if camera_id is not None and historical is None:
        raise StorageError("RECOVERY_REQUIRED", "Historical camera snapshot is missing",
                           diagnostic=FailureEvidence("read_historical_optics", "read_failed"))
    camera = device_queries.get(session, camera_id) if camera_id else None
    if (historical and historical["equipment_type"] != "camera") or (camera and camera.equipment_type != "camera"):
        raise StorageError("RECOVERY_REQUIRED", "Historical camera reference has an incorrect type",
                           diagnostic=FailureEvidence("read_historical_optics", "read_failed"))
    return camera.id if camera else None, historical


def camera_binding(session, camera_id):
    if camera_id is None:
        return None, None
    camera = _require_device(session, camera_id)
    if camera.equipment_type != "camera":
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("resolve_camera_binding", "state_conflict"))
    return camera.id, device_queries.public_record(camera)


def comparisons(session, plan):
    result = []
    masters = [require(session, CalibrationMaster, key) for key in plan["master_ids"]]
    if len({master.type for master in masters}) != len(masters):
        raise StorageError("INVALID_CALIBRATION_MASTER",
                           diagnostic=FailureEvidence("compare_calibration_masters", "duplicate_resource"))
    collection_id = plan["fields"].get("id")
    bound = list(session.scalars(select(CalibrationMaster).join(
        CalibrationBinding, CalibrationBinding.master_id == CalibrationMaster.id
    ).where(CalibrationBinding.collection_id == collection_id))) if collection_id else []
    effective = [row for row in bound if row.type not in {master.type for master in masters}] + masters
    for master in masters:
        previous = next((row for row in bound if row.type == master.type and row.id != master.id), None)
        result.append({"id": master.id, "name": master.name, "fields": comparison(plan["fields"], master),
                       "previous_master_id": previous.id if previous else None,
                       "previous_master_name": previous.name if previous else None,
                       "bias_exposure_seconds": master.exposure_seconds if master.type == "bias" else None,
                       "warnings": calibration_warnings(master, effective)})
    return result


def calibration_warnings(master, bound):
    warnings = []
    if master.type == "bias":
        warnings.append("check_bias_exposure")
        others = [row for row in bound if row.type != "bias"]
    else:
        others = [master] if any(row.type == "bias" for row in bound) else []
    for row in others:
        if row.bias_calibration_state == "calibrated":
            warnings.append("possible_duplicate_bias")
        elif row.bias_calibration_state == "unknown":
            warnings.append("bias_calibration_unknown")
    return sorted(set(warnings))


def location(session, key):
    row = asset_location(session, key)
    workspace = session.get(StorageLocation, row.workspace_id) if row.workspace_id else None
    return location_fields(session, row, workspace)


def location_fields(session, row, workspace):
    path = str(Path(workspace.root_path) / row.relative_key) if workspace else None
    return {"workspace_id": row.workspace_id, "relative_path": row.relative_key, "file_path": path}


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
            raise StorageError("ASSET_NOT_FOUND",
                               diagnostic=FailureEvidence("read_collection_members", "lookup_missing"))
        items.append({"id": member.id, "collection_id": collection_id, "file_name": asset.name,
                      "size_bytes": asset.size_bytes, **location_fields(session, registered, workspace)})
    return items


def image_result_type(session, asset_id):
    attrs = session.get(AssetAttributes, asset_id)
    return result_type_from_attributes(attrs.attributes if attrs else None)


def view(session, kind, row, *, detail=False, bindings=False):
    result = data(row, excluded=("binning_confirmed",))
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
        result["workspace_ids"] = sorted({workspace for _, workspace in facts})
        if detail:
            result["subframes"] = collection_members(session, row.id)
        if detail or bindings:
            result["master_ids"] = list(session.scalars(select(CalibrationBinding.master_id)
                                        .where(CalibrationBinding.collection_id == row.id)))
    else:
        result.update(location(session, row.id))
        asset = session.get(Asset, row.id)
        result["file_name"] = asset.name if asset else None
        result["extensions"] = [Path(asset.name).suffix.lstrip(".").lower()] if asset and Path(asset.name).suffix else []
        result["workspace_ids"] = [result["workspace_id"]]
        if kind == "image_result":
            master = session.get(CalibrationMaster, row.id)
            attrs = session.get(AssetAttributes, row.id)
            result["master_type"] = master.type if master else (attrs.attributes["master_type"] if result["asset_type"] == "master_frame" else None)
            if master:
                result["revision"] = master.revision
                for key in ("camera_id", "camera_snapshot", "source_collection_id", "bias_calibration_state", *CAPTURE_PROPERTY_NAMES):
                    result[key] = getattr(master, key)
                source = session.get(SubframeCollection, master.source_collection_id) if master.source_collection_id else None
                result["source_collection_name"] = source.name if source else None
            elif result["asset_type"] == "master_frame":
                source = session.get(SubframeCollection, row.source_collection_id) if row.source_collection_id else None
                result["source_collection_name"] = source.name if source else None
            else:
                result.pop("source_collection_id", None)
    return result


def listing_rows(session, kind):
    model = CATALOG_MODELS[kind]
    query = select(model, LibraryRecord).outerjoin(LibraryRecord, LibraryRecord.id == "catalog_dates_" + model.id)
    if kind == "image_result":
        query = (query.add_columns(AssetAttributes.attributes, CalibrationMaster)
                 .outerjoin(AssetAttributes, AssetAttributes.asset_id == model.id)
                 .outerjoin(CalibrationMaster, CalibrationMaster.id == model.id))
    for row, dates, *image_fields in session.execute(query.order_by(model.id)):
        summary = {**data(row, excluded=("binning_confirmed",)), **date_fields(dates)}
        summary["asset_type"] = "master_frame" if kind == "calibration_master" else kind
        if kind == "calibration_master":
            summary["master_type"] = summary.pop("type")
        if image_fields:
            attrs, master = image_fields
            result_type = result_type_from_attributes(attrs)
            summary["asset_type"] = result_type
            summary["master_type"] = master.type if master else (
                attrs["master_type"] if result_type == "master_frame" else None)
            if master:
                summary.update({field: getattr(master, field) for field in (*CAPTURE_PROPERTY_NAMES, "camera_id", "camera_snapshot")})

        yield row, summary


def _filter_value(row, field):
    if field == "equipment":
        return (row.get("equipment_snapshot") or {}).get("name")
    if field == "filter":
        return (row.get("filter_snapshot") or {}).get("name") if row.get("filter_state") == "selected" else None
    if field == "camera":
        camera = row.get("camera_snapshot")
        train = row.get("equipment_snapshot") or {}
        if camera is None and train.get("camera_id"):
            camera = next((component for component in train.get("components", [])
                           if component.get("id") == train["camera_id"]), None)
        return (camera or {}).get("name")
    return row.get(field)


def _camera_identity(row):
    return ((row.get("camera_snapshot") or {}).get("id")
            or (row.get("equipment_snapshot") or {}).get("camera_id"))


def filter_listing(rows, kind, filters):
    if asset_type := filters.get("asset_type"):
        rows = [row for row in rows if row["asset_type"] == asset_type]
    if camera_id := filters.get("camera_id"):
        rows = [row for row in rows if _camera_identity(row) == camera_id]
    for field in ("frame_type", "master_type", "calibration_state", *CAPTURE_PROPERTY_NAMES):
        value = filters.get(field)
        if value is not None and value != "":
            rows = [row for row in rows if row.get(field) == value]
    for field in ("equipment", "filter"):
        if value := filters.get(field):
            wanted = name_key(value)
            rows = [row for row in rows if (actual := _filter_value(row, field)) is not None and name_key(actual) == wanted]
    if unknown := filters.get("unknown"):
        for field in unknown.split(","):
            if field == "filter":
                rows = [row for row in rows if row.get("filter_state", "unknown") == "unknown"]
            else:
                rows = [row for row in rows if (value := _filter_value(row, field)) is None or value == "unknown"]
    return rows


def describe_candidate(summary, master, fields, selected):
    compared = comparison(fields, master)
    states = {item["status"] for item in compared.values()}
    summary.update(comparison=compared, warnings=calibration_warnings(master, selected),
                   status="difference" if "difference" in states else "unknown" if "unknown" in states else "match")


def calibration_candidates(session, fields, selected_ids, query):
    selected = [require(session, CalibrationMaster, key) for key in selected_ids]
    allowed = binding_types(fields["frame_type"])
    rows = []
    records = {}
    for row, summary in listing_rows(session, "calibration_master"):
        if row.type not in allowed:
            continue
        describe_candidate(summary, row, fields, selected)
        records[row.id] = row
        rows.append(summary)
    rows.sort(key=lambda row: (row["status"], name_key(row["name"]), row["id"]))
    result = filtered_page(rows, query)
    items = []
    for summary in result["items"]:
        item = view(session, "calibration_master", records[summary["id"]])
        item.update(comparison=summary["comparison"], status=summary["status"], warnings=summary["warnings"])
        items.append(item)
    return {**result, "items": items}


def list_resources(session, kind, query):
    kinds = ("subframe_collection", "video", "image_result") if kind == "assets" else (kind,)
    records, rows = {}, []
    for key in kinds:
        for row, summary in listing_rows(session, key):
            records[row.id] = (key, row)
            rows.append(summary)
    if camera_name := query.get("camera"):
        from ...equipment.devices import queries as device_queries
        camera = device_queries.by_name(session, camera_name)
        rows = ([row for row in rows if _camera_identity(row) == camera.id]
                if camera is not None and camera.equipment_type == "camera" else [])
    project_id = query.get("project_id")
    if project_name := query.get("project_name"):
        from ..projects import queries as project_queries
        project = project_queries.by_name(session, name_key(project_name))
        if project is None:
            raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": project_name},
                               diagnostic=FailureEvidence("resolve_project", "lookup_missing"))
        project_id = project.id
    if project_id:
        from ..projects import queries as project_queries
        project_queries.project(session, project_id)
        referenced = set(session.scalars(select(ProjectNode.resource_id).where(
            ProjectNode.project_id == project_id, ProjectNode.resource_id.is_not(None))))
        rows = [row for row in rows if row["id"] in referenced]
    collection_id = query.get("collection")
    collection_name = query.get("collection_name")
    expected_collection_id = query.get("expected_collection_id")
    if collection_id and collection_name:
        raise StorageError("INVALID_REQUEST")
    if collection_name:
        collection_id = collection_by_name(session, collection_name).id
    if expected_collection_id and expected_collection_id != collection_id:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("read_catalog", "revision_mismatch"))
    if collection_id:
        if kind != "calibration_master":
            raise StorageError("INVALID_REQUEST")
        collection = require(session, SubframeCollection, collection_id)
        allowed = binding_types(collection.frame_type)
        bound = set(session.scalars(select(CalibrationBinding.master_id).where(
            CalibrationBinding.collection_id == collection.id)))
        rows = [row for row in rows if row["id"] not in bound and row["master_type"] in allowed]
        capture = data(collection)
        bound_masters = list(session.scalars(select(CalibrationMaster).where(CalibrationMaster.id.in_(bound))))
        for summary in rows:
            describe_candidate(summary, records[summary["id"]][1], capture, bound_masters)
        rows.sort(key=lambda row: (row["status"], name_key(row["name"]), row["id"]))
    result = filtered_page(filter_listing(rows, kind, query), query)
    items = []
    for summary in result["items"]:
        resource_kind, row = records[summary["id"]]
        item = view(session, resource_kind, row)
        if "comparison" in summary:
            item.update(comparison=summary["comparison"], status=summary["status"], warnings=summary["warnings"])
        items.append(item)
    return {**result, "items": items, **({"collection_id": collection_id} if collection_id else {})}


def list_members(session, group_id, limit, after):
    group = require(session, SubframeCollection, group_id)
    total = session.scalar(select(func.count()).select_from(Subframe).where(Subframe.collection_id == group.id))
    cursor_key = None
    if after:
        cursor = session.get(Subframe, after)
        if cursor is None or cursor.collection_id != group.id:
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("read_collection_members", "revision_mismatch"))
        cursor_key = (cursor.frame_index, cursor.id)
    members = collection_members(session, group.id, after=cursor_key, limit=limit + 1)
    return {"items": members[:limit], "total": total, "collection_name": group.name,
            "next": members[limit - 1]["id"] if len(members) > limit else None}


def get_member(session, group_id, member_id):
    require(session, SubframeCollection, group_id)
    member = require(session, Subframe, member_id)
    if member.collection_id != group_id:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                           diagnostic=FailureEvidence("read_collection_members", "lookup_missing"))
    return collection_members(session, group_id, member_id=member.id)[0]


def linked_masters(session, group_id):
    group = require(session, SubframeCollection, group_id)
    statement = select(CalibrationMaster).join(CalibrationBinding, CalibrationBinding.master_id == CalibrationMaster.id)
    rows = session.scalars(statement.where(CalibrationBinding.collection_id == group.id).order_by(CalibrationMaster.id))
    masters = list(rows)
    items = []
    for row in masters:
        fields = comparison(data(group), row)
        states = {item["status"] for item in fields.values()}
        item = view(session, "calibration_master", row)
        item.update(comparison=fields, status="difference" if "difference" in states else "unknown" if "unknown" in states else "match",
                    warnings=calibration_warnings(row, masters))
        items.append(item)
    return {"items": items}


def unbound_ids(session, group_id, master_ids):
    return [key for key in master_ids if session.get(CalibrationBinding, (group_id, key)) is None]


def edit_records(session, kind, resource_id):
    row = require(session, CATALOG_MODELS[kind], resource_id)
    if kind == "calibration_master":
        return row, require(session, ImageResult, row.id), row
    if kind == "image_result":
        return row, row, session.get(CalibrationMaster, row.id)
    return row, None, None


def images_from_collection(session, group_id):
    return session.execute(select(ImageResult, AssetAttributes.attributes).outerjoin(
        AssetAttributes, ImageResult.id == AssetAttributes.asset_id
    ).where(ImageResult.source_collection_id == group_id))


def image_metadata(session, image_id):
    record = session.get(AssetAttributes, image_id)
    return record.attributes if record else None
