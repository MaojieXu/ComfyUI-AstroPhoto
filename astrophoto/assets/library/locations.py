"""Resolution and identity-preserving relocation of registered files."""

import os

from ...core.errors import StorageError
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
            raise StorageError("ASSET_NOT_FOUND", "FITS path must belong to a registered output or asset")
        if os.path.normcase(str(resolved)) != os.path.normcase(str(path)):
            raise StorageError("SOURCE_CHANGED")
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
