"""Asset metadata and identity-preserving location resolution."""

import os
from pathlib import Path

from sqlalchemy import select

from ..core.errors import StorageError
from ..database.library_models import FormalOutput
from ..database.models import Asset, AssetLocation, StorageLocation
from ..database.catalog_models import CollectionDirectory, SubframeCollection
from ..storage.manager import resolve_managed, source_stat
from ..storage.paths import checked_path


def external_file(session, location):
    if location.external_collection_id is None:
        return Path(location.external_path)
    collection = session.get(SubframeCollection, location.external_collection_id)
    asset = session.get(Asset, location.asset_id)
    if not collection or not collection.external_folder or not asset or Path(asset.name).name != asset.name:
        raise StorageError("RECOVERY_REQUIRED", "Invalid external subframe registration")
    return Path(collection.external_folder) / asset.name


def external_registrations(session, path):
    key = os.path.normcase(str(path))
    yield from session.scalars(select(AssetLocation).where(AssetLocation.external_key == key))
    folder_key = os.path.normcase(str(Path(path).parent))
    groups = [key for key, folder in session.execute(select(SubframeCollection.id, SubframeCollection.external_folder)
              .where(SubframeCollection.external_folder.is_not(None))) if os.path.normcase(folder) == folder_key]
    if groups:
        name_key = os.path.normcase(Path(path).name)
        rows = session.execute(select(AssetLocation, Asset.name)
                               .join(Asset, AssetLocation.asset_id == Asset.id)
                               .where(AssetLocation.external_collection_id.in_(groups)))
        yield from (location for location, name in rows if os.path.normcase(name) == name_key)


class AssetService:
    def __init__(self, runtime):
        self.runtime = runtime
        self.db = runtime.db

    def _location(self, session, asset_id):
        location = session.scalar(select(AssetLocation).where(AssetLocation.asset_id == asset_id))
        if location is None:
            raise StorageError("ASSET_NOT_FOUND")
        return location

    def resolve_asset(self, asset_id):
        with self.db.session() as session:
            location = self._location(session, asset_id)
            external = external_file(session, location) if location.storage_mode == "external_reference" else None
        path = (checked_path(external) if external is not None
                else resolve_managed(self.runtime.workspaces, location))
        source_stat(path)
        return path

    def resolve_collection_folder(self, collection_id):
        with self.db.session() as session:
            collection = session.get(SubframeCollection, collection_id)
            if collection is None:
                raise StorageError("ASSET_NOT_FOUND")
            if collection.external_folder:
                return checked_path(collection.external_folder)
            directory = session.scalar(select(CollectionDirectory).where(
                CollectionDirectory.collection_id == collection_id))
            if directory is None:
                raise StorageError("SOURCE_NOT_FOUND", "Subframe group has no folder")
            return resolve_managed(self.runtime.workspaces, directory)

    def resolve_registered_path(self, value):
        """Resolve a node path to its formal output or asset identity."""
        path = checked_path(value)
        key = os.path.normcase(str(path))
        with self.db.session() as session:
            asset_id = min((row.asset_id for row in external_registrations(session, path)), default=None)
            for workspace in session.scalars(select(StorageLocation)):
                try:
                    relative = path.relative_to(Path(workspace.root_path)).as_posix()
                except ValueError:
                    continue
                output_id = session.scalar(select(FormalOutput.id).where(
                    FormalOutput.workspace_id == workspace.id, FormalOutput.relative_key == relative
                ))
                if output_id is not None:
                    break
                if asset_id is None:
                    asset_id = session.scalar(select(AssetLocation.asset_id).where(
                        AssetLocation.workspace_id == workspace.id, AssetLocation.relative_key == relative
                    ))
            else:
                output_id = None
        if output_id is not None:
            identity, resolved = output_id, self.runtime.library.resolve_output(output_id)
        elif asset_id is not None:
            identity, resolved = asset_id, self.resolve_asset(asset_id)
        else:
            raise StorageError("ASSET_NOT_FOUND", "FITS path must belong to a registered output or asset")
        if os.path.normcase(str(resolved)) != key:
            raise StorageError("SOURCE_CHANGED")
        return identity, resolved

    def relocate(self, asset_id, value):
        path = self.runtime.imports.validate_selected_source_path(value)
        info = source_stat(path)
        with self.runtime.workspaces.lock(), self.db.session() as session:
            location = self._location(session, asset_id)
            if location.storage_mode != "external_reference":
                raise StorageError("ASSET_NOT_EXTERNAL")
            if location.external_collection_id is not None:
                raise StorageError("INVALID_SOURCES", "Re-register the subframe group folder to change its location")
            asset = session.get(Asset, asset_id)
            if asset.size_bytes != info.st_size:
                raise StorageError("SOURCE_CHANGED")
            key = os.path.normcase(str(path))
            location.external_path, location.external_key = str(path), key
            asset.name, asset.mtime_ns = path.name, info.st_mtime_ns
        return {"asset_id": asset_id, "relocated": True}

    def list(self, after="", limit=100):
        with self.db.session() as session:
            rows = session.execute(select(Asset, AssetLocation).join(AssetLocation).where(
                Asset.id > after
            ).order_by(Asset.id).limit(limit + 1)).all()
        return {"assets": [
            {"id": asset.id, "name": asset.name, "size_bytes": asset.size_bytes,
             "mtime_ns": str(asset.mtime_ns), "storage_mode": location.storage_mode,
             "workspace_id": location.workspace_id}
            for asset, location in rows[:limit]
        ], "next": rows[limit - 1][0].id if len(rows) > limit else None}

