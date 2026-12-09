"""Reads used while planning, publishing and recovering host-path imports."""

from sqlalchemy import func, select

from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import CollectionDirectory, Subframe, SubframeCollection
from ...database.library_models import LibraryRecord
from ...database.models import AssetLocation
from ..catalog.queries import require


def group_owns_directory(session, workspace, group, relative):
    directory = relative.rpartition("/")[0]
    record = session.get(CollectionDirectory, (workspace, directory))
    if record is None:
        return False
    if record.collection_id != group:
        raise StorageError("OBJECT_CONFLICT",
                           diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
    return True


def collection(session, group_id):
    return session.get(SubframeCollection, group_id)


def require_collection(session, group_id):
    return require(session, SubframeCollection, group_id)


def collection_directories(session, group_id):
    return list(session.scalars(select(CollectionDirectory).where(CollectionDirectory.collection_id == group_id)))


def preview_data(session, preview_id):
    row = session.get(LibraryRecord, preview_id)
    return row.data if row is not None and row.kind == "import_preview" else None


def expired_previews(session, cutoff):
    records = session.scalars(select(LibraryRecord).where(LibraryRecord.kind == "import_preview"))
    return (row for row in records if row.data["expires"] < cutoff)


def next_frame_index(session, group_id):
    last_index = session.scalar(select(func.max(Subframe.frame_index)).where(Subframe.collection_id == group_id))
    return (last_index or 0) + 1


def asset_registered(session, asset_id):
    return session.get(AssetLocation, asset_id) is not None
