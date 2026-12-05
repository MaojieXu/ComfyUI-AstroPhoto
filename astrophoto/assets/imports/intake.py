"""Register files prepared by either import transport."""

from dataclasses import dataclass

from ..catalog import rules, service as catalog_service
from ..groups.writes import link_frame
from ..library import writes as library_writes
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
