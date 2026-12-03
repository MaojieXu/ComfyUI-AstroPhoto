"""Record managed directory changes and deletion results in the coordinator's transaction."""

from pathlib import Path

from sqlalchemy import update

from ..core.errors import StorageError
from ..database.catalog_models import CalibrationMaster, ImageResult
from ..storage.import_planner import managed_relative_key
from .catalog import writes as catalog_writes
from .library import writes as library_writes
from .managed_queries import conflicting_directory_claim
from .projects import writes as project_writes


def remove_collection(session, collection, removed_files):
    project_writes.unlink_resources(session, ("subframe_collection",), (collection.id,))
    for model in (CalibrationMaster, ImageResult):
        session.execute(update(model).where(model.source_collection_id == collection.id)
                        .values(source_collection_id=None))
    library_writes.remove_assets(session, removed_files, removed_collection_id=collection.id)
    catalog_writes.forget_dates(session, [collection.id])
    session.delete(collection)


def update_file_keys(locations, attributes, name):
    for location in locations:
        location.relative_key = managed_relative_key(Path(location.relative_key).name, attributes, name)


def move_directory_claim(session, claim, new_key):
    if claim.relative_key == new_key:
        return
    if conflicting_directory_claim(session, claim, new_key):
        raise StorageError("OBJECT_CONFLICT")
    claim.relative_key = new_key
