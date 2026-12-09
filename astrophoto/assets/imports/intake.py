"""Register files prepared by either import transport."""

from dataclasses import dataclass

from ...core.errors import StorageError
from ...system.runlog import record_item_failure
from ..catalog import rules, service as catalog_service
from ..groups.writes import link_frame
from ..library import writes as library_writes
from ..projects.schemas import AddReferences
from ..projects import service as project_service
from ..projects import queries as project_queries
from .writes import register_collection_directory


@dataclass(frozen=True)
class PublishedFile:
    id: str
    name: str
    size_bytes: int
    mtime_ns: int
    workspace_id: str
    relative_key: str


def register_file(session, library, file: PublishedFile, attributes, *, catalog, group=None, index=0):
    """Register one published file, its classification, and its group in the caller's transaction."""
    library_writes.insert_asset(session, file.id, file.name, file.size_bytes, file.mtime_ns)
    library_writes.insert_location(session, file.id, workspace_id=file.workspace_id, relative_key=file.relative_key)
    group_id = group.id if group is not None else None
    if group_id is not None:
        link_frame(session, file.id, group_id, index)
    resource = None
    if catalog:
        resource = catalog_service.publish(session, file.id, catalog, group_id, index)
        attributes = {**attributes, "notes": resource.notes}
    elif group is not None:
        resource = catalog_service.publish_unclassified_subframe(session, file.id, group, index)
    if group_id is not None:
        attributes = {**attributes, **rules.subframe_usage(resource.frame_type, resource.calibration_state)}
        register_collection_directory(session, file.workspace_id, file.relative_key, resource.id)
    library.finish_import(session, file.id, attributes)
    return resource


def associate_project(session, target, catalog, resource_id):
    """Attempt a project reference without rolling back the imported resource."""
    kind = catalog["kind"]
    if kind == "calibration_master":
        kind = "image_result"
    body = AddReferences.model_validate({"parent_path": target.get("parent_path", "/"), "assets": [
        {"kind": kind, "resource_id": resource_id},
    ]})
    try:
        with session.begin_nested():
            project_id = target.get("project_id")
            if project_id is None:
                project = project_queries.by_name(session, rules.name_key(target["project_name"]))
                if project is None:
                    raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": target["project_name"]})
                project_id = project.id
            result = project_service.add_references_in_session(session, project_id, body)
        return {"project_reference": result["items"][0]["id"]}
    except StorageError as exc:
        return {"project_error": record_item_failure(exc, "associate_import_project", "project_association_rejected")}
