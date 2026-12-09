"""Database reads used to identify managed files, their dependencies and rename targets."""

from sqlalchemy import select

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import (
    CATALOG_MODELS, CalibrationBinding, CalibrationMaster, CollectionDirectory, ImageResult,
    Project, ProjectNode, Subframe, SubframeCollection,
)
from ...database.library_models import AssetAttributes
from ...database.models import Asset, AssetLocation
from ...storage.import_planner import disk_name_key
from ..catalog import queries as catalog_queries
from ..catalog import rules as catalog_rules


def registered_asset_ids(session, candidates):
    ordered = sorted(candidates)
    existing = set()
    for start in range(0, len(ordered), 500):
        existing.update(session.scalars(select(Asset.id).where(Asset.id.in_(ordered[start:start + 500]))))
    return existing


def deletion_target(session, kind, ident, member_id=None):
    if kind == "asset_lookup":
        if frame := session.get(Subframe, ident):
            return "subframe_collection", frame.collection_id, ident
        for candidate in ("calibration_master", "image_result", "video"):
            if session.get(CATALOG_MODELS[candidate], ident):
                return candidate, ident, None
        return "asset", ident, None
    return catalog_rules.choice(kind, CATALOG_MODELS), ident, member_id


def affected_assets(session, kind, ident, member_id):
    if kind == "subframe_collection":
        group = catalog_queries.require(session, SubframeCollection, ident)
        statement = select(Subframe.id).where(Subframe.collection_id == group.id)
        if member_id:
            if session.scalar(statement.where(Subframe.id == member_id)) is None:
                raise StorageError("INVALID_LIBRARY_REFERENCE",
                                   diagnostic=FailureEvidence("resolve_deletion_target", "lookup_missing"))
            member = catalog_queries.require(session, Asset, member_id)
            return group, [member_id], member.name
        return group, list(session.scalars(statement)), group.name
    if member_id:
        raise StorageError("INVALID_REQUEST")
    record = catalog_queries.require(session, Asset if kind == "asset" else CATALOG_MODELS[kind], ident)
    if kind == "image_result":
        record = session.get(CalibrationMaster, ident) or record
    return record, [ident], record.name


def affected_projects(session, related_ids):
    projects = []
    for start in range(0, len(related_ids), 500):
        query = (select(Project.name, ProjectNode.name, ProjectNode.id, ProjectNode.revision)
                 .join(Project, Project.id == ProjectNode.project_id)
                 .where(ProjectNode.resource_id.in_(related_ids[start:start + 500])))
        projects.extend(dict(project=p, name=n, id=i, revision=r) for p, n, i, r in session.execute(query))
    return projects


def affected_bindings(session, kind, ident, member_id):
    if kind == "subframe_collection" and member_id is None:
        condition = CalibrationBinding.collection_id == ident
    elif kind in ("image_result", "calibration_master", "asset"):
        condition = CalibrationBinding.master_id == ident
    else:
        return []
    rows = session.execute(
        select(CalibrationBinding.collection_id, SubframeCollection.name,
               CalibrationBinding.master_id, CalibrationMaster.name)
        .select_from(CalibrationBinding)
        .outerjoin(SubframeCollection, SubframeCollection.id == CalibrationBinding.collection_id)
        .outerjoin(CalibrationMaster, CalibrationMaster.id == CalibrationBinding.master_id)
        .where(condition)
    )
    return [dict(collection_id=cid, collection=collection, master_id=mid, master=master)
            for cid, collection, mid, master in rows]


def affected_sources(session, removed_collection_id, member_ids, related_ids):
    sources = []
    if removed_collection_id is not None:
        for model in (CalibrationMaster, ImageResult):
            rows = session.execute(select(model.id, model.name, model.revision)
                                   .where(model.source_collection_id == removed_collection_id))
            sources.extend(dict(id=key, name=name, kind=model.__tablename__, revision=revision)
                           for key, name, revision in rows)
    rows = session.execute(
        select(AssetAttributes.asset_id, Asset.name, AssetAttributes.attributes, AssetAttributes.revision)
        .select_from(AssetAttributes).outerjoin(Asset, Asset.id == AssetAttributes.asset_id)
    )
    for asset_id, name, attributes, revision in rows:
        if asset_id in member_ids:
            continue
        for field in ("source_asset_id", "calibration_source_asset_id", "source_collection_id"):
            if isinstance(value := attributes.get(field), str) and value in related_ids:
                sources.append(dict(id=asset_id, name=name, field=field, revision=revision))
    return sources


def file_locations(session, record_ids):
    found = {}
    for start in range(0, len(record_ids), 500):
        rows = session.scalars(select(AssetLocation).where(AssetLocation.asset_id.in_(record_ids[start:start + 500])))
        for row in rows:
            if row.asset_id in found:
                raise StorageError("LIBRARY_RECORD_REFERENCED", "The asset has multiple file registrations",
                                   diagnostic=FailureEvidence("verify_managed_file", "duplicate_resource"))
            found[row.asset_id] = row
    if len(found) != len(record_ids):
        raise StorageError("ASSET_NOT_FOUND", diagnostic=FailureEvidence("verify_managed_file", "lookup_missing"))
    return [(key, found[key]) for key in record_ids]


def registered_directory(session, entry):
    if collection := entry.get("collection"):
        for key in (entry["old"], entry["new"]):
            claim = session.get(CollectionDirectory, (entry["workspace"], key))
            if claim and claim.collection_id == collection:
                return key
        return None
    location = session.get(AssetLocation, entry["location"])
    if location is not None and location.workspace_id == entry["workspace"]:
        return location.relative_key.rpartition("/")[0]
    return None


def conflicting_directory_claim(session, claim, new_key):
    others = session.scalars(select(CollectionDirectory.relative_key).where(
        CollectionDirectory.workspace_id == claim.workspace_id,
        CollectionDirectory.relative_key != claim.relative_key,
    ))
    target = disk_name_key(new_key)
    return any(disk_name_key(key) == target for key in others)


def rename_registrations(session, kind, resource_id):
    query = select(AssetLocation)
    if kind == "subframe_collection":
        query = query.join(Subframe, Subframe.id == AssetLocation.asset_id).where(
            Subframe.collection_id == resource_id)
    else:
        query = query.where(AssetLocation.asset_id == resource_id)
    groups = {}
    for location in session.scalars(query):
        if location.relative_key.startswith("objects/"):
            directory = location.relative_key.rpartition("/")[0]
            groups.setdefault((location.workspace_id, directory), []).append(location)
    claims = {}
    if kind == "subframe_collection":
        for claim in session.scalars(select(CollectionDirectory).where(CollectionDirectory.collection_id == resource_id)):
            key = (claim.workspace_id, claim.relative_key)
            claims[key] = claim
            groups.setdefault(key, [])
    return groups, claims
