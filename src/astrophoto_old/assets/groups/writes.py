"""Register import groups and file membership in the import transaction."""

from datetime import date
from pathlib import Path

from ...core.errors import FailureEvidence, StorageError
from ...database.library_models import AssetImportFrame, LibraryRecord


def create_group(session, group_id, first_filename, *, name=None):
    group = session.get(LibraryRecord, group_id)
    if group is None:
        name = name or f"{date.today().isoformat()} · {Path(first_filename).stem}"
        group = LibraryRecord(id=group_id, kind="import_group", data={"name": name})
        session.add(group)
        session.flush()
    elif group.kind != "import_group":
        raise StorageError("INVALID_LIBRARY_REFERENCE",
                           diagnostic=FailureEvidence("create_calibration_group", "state_conflict"))
    return group


def link_frame(session, asset_id, group_id, index):
    session.add(AssetImportFrame(asset_id=asset_id, group_id=group_id, frame_index=index))
