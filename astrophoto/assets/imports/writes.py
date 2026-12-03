"""Import mutations applied in the job owner's transaction."""

from ...core.errors import StorageError
from ...database.catalog_models import CollectionDirectory
from ...database.library_models import LibraryRecord
from ..catalog import rules, writes as catalog_writes
from . import queries


def register_collection_directory(session, workspace, relative, collection):
    directory = relative.rpartition("/")[0]
    claims = queries.collection_directories(session, collection)
    if any((claim.workspace_id, claim.relative_key) != (workspace, directory) for claim in claims):
        raise StorageError("OBJECT_CONFLICT", "Subframe group already owns another folder")
    if not queries.group_owns_directory(session, workspace, collection, relative):
        session.add(CollectionDirectory(workspace_id=workspace, relative_key=directory, collection_id=collection))


def save_preview(session, preview_id, created_at, payload, files, workspace_id, catalog):
    for prior in queries.expired_previews(session, created_at):
        session.delete(prior)
    session.add(LibraryRecord(id=preview_id, kind="import_preview", data={
        "expires": created_at + 1800, "payload": payload, "files": files,
        "workspace_id": workspace_id, "catalog": catalog,
    }))


def advance_collection(session, group):
    group.revision += 1
    group.updated_at_utc = rules.now()
    catalog_writes.touch_dates(session, group.id)


def record_source(session, source_id, asset_id):
    session.add(LibraryRecord(id=source_id, kind="catalog_source", data={"asset_id": asset_id}))
