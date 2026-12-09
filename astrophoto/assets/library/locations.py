"""Resolution and identity-preserving relocation of registered files."""

import os
from pathlib import Path
from uuid import UUID

from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import resolve_managed, source_stat
from ...storage.paths import checked_path
from . import queries


class AssetService:
    def __init__(self, runtime):
        self.runtime = runtime
        self.db = runtime.db

    def resolve_asset(self, asset_id):
        with self.db.session() as session:
            placement = queries.location(session, asset_id)
        path = resolve_managed(self.runtime.workspaces, placement)
        source_stat(path)
        return path

    def resolve_collection_folder(self, collection_id):
        with self.db.session() as session:
            directory = queries.collection_folder(session, collection_id)
            return resolve_managed(self.runtime.workspaces, directory)

    def resolve_registered_path(self, value):
        path = checked_path(value)
        with self.db.session() as session:
            asset_id, output_id = queries.registered_ids(session, path)
        if output_id is not None:
            identity, resolved = output_id, self.runtime.library.resolve_output(output_id)
        elif asset_id is not None:
            identity, resolved = asset_id, self.resolve_asset(asset_id)
        else:
            raise StorageError("ASSET_NOT_FOUND", "FITS path must belong to a registered output or asset",
                               diagnostic=FailureEvidence("resolve_fits_location", "lookup_missing"))
        if os.path.normcase(str(resolved)) != os.path.normcase(str(path)):
            raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("resolve_fits_location", "source_changed"))
        return identity, resolved

    def list(self, after="", limit=100):
        with self.db.session() as session:
            rows = queries.asset_locations(session, after, limit)
        return {"assets": [
            {"id": record.id, "name": record.name, "size_bytes": record.size_bytes,
             "mtime_ns": str(record.mtime_ns),
             "workspace_id": placement.workspace_id}
            for record, placement in rows[:limit]
        ], "next": rows[limit - 1][0].id if len(rows) > limit else None}


def resolve_input(runtime, value):
    """Resolve an asset ID or an absolute local FITS path."""
    if not isinstance(value, str) or not value:
        raise StorageError("FITS_INVALID", diagnostic=FailureEvidence("resolve_fits_location", "source_path_invalid"))
    try:
        asset_id = str(UUID(value))
    except ValueError:
        asset_id = None
    if asset_id == value:
        return asset_id, runtime.assets.resolve_asset(asset_id)
    return resolve_fits_path(runtime, value)


def resolve_result(runtime, result_id):
    """Resolve a registered formal output."""
    return runtime.library.resolve_output(result_id)


def resolve_fits_path(runtime, value):
    """Resolve a local file path and identify it for run and preview receipts."""
    if not isinstance(value, str) or not value:
        raise StorageError("FITS_INVALID", diagnostic=FailureEvidence("resolve_fits_location", "source_path_invalid"))
    try:
        return runtime.assets.resolve_registered_path(value)
    except StorageError as exc:
        if exc.code != "ASSET_NOT_FOUND":
            raise
    path = Path(value)
    source_stat(path)
    return str(path), path
