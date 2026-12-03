"""Reads used while planning, publishing and recovering host-path imports."""

from hashlib import sha256
import os

from sqlalchemy import func, select

from ...core.errors import StorageError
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
        raise StorageError("OBJECT_CONFLICT")
    return True


def source_key(group_id, source):
    return "catalog_source_" + sha256((group_id + "\0" + os.path.normcase(source)).encode()).hexdigest()


def collection(session, group_id):
    return session.get(SubframeCollection, group_id)


def require_collection(session, group_id):
    return require(session, SubframeCollection, group_id)


def source_exists(session, group_id, source):
    return session.get(LibraryRecord, source_key(group_id, source)) is not None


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
