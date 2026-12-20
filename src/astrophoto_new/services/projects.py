"""Project-level optimistic concurrency for logical folders and asset positions."""

from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import select

from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..core.receipts import Committed
from ..database.models import Asset, Project, ProjectAsset, ProjectFolder
from ..database.repositories.organization import check_version
from ..database.repositories.projects import browse_projects, check_name, counts, detail, folder, project, summary
from ..database.session import ChangeScope, Database
from ..domain.equipment import name_key
from ..schemas.equipment_common import Page
from ..schemas.organization import ConfirmDelete, Summary
from ..schemas.projects import (
    AddAssets,
    AssetsAdded,
    FolderChanged,
    FolderCreate,
    FolderUpdate,
    ProjectCreate,
    ProjectDeleted,
    ProjectDetail,
    ProjectQuery,
    ProjectUpdate,
    Version,
)
from .assets.tokens import AssetTokens


@dataclass(frozen=True, slots=True)
class ProjectService:
    database: Database
    tokens: AssetTokens

    def list(self, query: ProjectQuery) -> Page[Summary]:
        after = self.tokens.list_key(query, purpose="projects")
        with self.database.read() as db:
            rows, total, key, sizes = browse_projects(db, query, after)
            if sizes is None:
                sizes = counts(db, [r.id for r in rows])
            return Page[Summary](
                items=[summary(r, sizes.get(r.id, 0)) for r in rows],
                total=total,
                next_cursor=self.tokens.list_cursor(query, key, purpose="projects"),
            )

    def get(self, target: int | str) -> ProjectDetail:
        with self.database.read() as db:
            return detail(db, project(db, target))

    def create(self, data: ProjectCreate) -> Committed:
        with self.database.write() as tx:
            db = tx.session
            check_name(db, data.name)
            row = Project(name=data.name, name_key=name_key(data.name), notes=data.notes)
            db.add(row)
            db.flush()
            tx.reference = {"resource_id": row.id}
            root = ProjectFolder(project_id=row.id, name="Root", name_key="root")
            db.add(root)
            db.flush()
            for name in ("原始素材", "校准素材", "处理结果"):
                db.add(ProjectFolder(project_id=row.id, parent_id=root.id, name=name, name_key=name_key(name)))
            db.flush()
            tx.changed(ChangeScope.LIBRARY)
            return Committed(detail(db, row), tx.reference)

    @contextmanager
    def _write(self, id: int, expected: int):
        with self.database.write() as tx:
            row = project(tx.session, id)
            check_version(row.row_version, expected)
            tx.reference = {"resource_id": id}
            yield tx.session, row, tx.reference
            if row in tx.session.deleted or row.row_version != expected:
                tx.changed(ChangeScope.LIBRARY)

    def update(self, id: int, data: ProjectUpdate) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            fields = data.model_dump(exclude_unset=True, include=set(ProjectCreate.model_fields))
            if any(getattr(row, k) != v for k, v in fields.items()):
                if "name" in fields:
                    check_name(db, fields["name"], exclude=id)
                    row.name_key = name_key(fields["name"])
                for k, v in fields.items():
                    setattr(row, k, v)
                row.row_version += 1
                db.flush()
            return Committed(detail(db, row), ref)

    def delete(self, id: int, data: ConfirmDelete) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            count = sum(f.asset_count for f in detail(db, row).folders)
            db.delete(row)
            return Committed(ProjectDeleted(id=id, removed_count=count), ref)

    def folder_create(self, id: int, data: FolderCreate) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            folder(db, id, data.parent_id)
            check_name(db, data.name, parent=data.parent_id)
            new = ProjectFolder(project_id=id, parent_id=data.parent_id, name=data.name, name_key=name_key(data.name))
            db.add(new)
            row.row_version += 1
            db.flush()
            return Committed(FolderChanged(folder_id=new.id, row_version=row.row_version), ref)

    def folder_update(self, id: int, folder_id: int, data: FolderUpdate) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            item = folder(db, id, folder_id)
            if item.parent_id is None:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "root_folder"})
            if item.name != data.name:
                check_name(db, data.name, parent=item.parent_id, exclude=item.id)
                item.name = data.name
                item.name_key = name_key(data.name)
                row.row_version += 1
            return Committed(FolderChanged(folder_id=item.id, row_version=row.row_version), ref)

    def folder_delete(self, id: int, folder_id: int, data: ConfirmDelete) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            item = folder(db, id, folder_id)
            if item.parent_id is None:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "root_folder"})
            subtree = {folder_id}
            count = 0
            # Folders are created under an existing parent, never reparented.
            for child in detail(db, row).folders:
                if child.id == folder_id or child.parent_id in subtree:
                    subtree.add(child.id)
                    count += child.asset_count
            db.delete(item)
            row.row_version += 1
            return Committed(
                FolderChanged(folder_id=folder_id, row_version=row.row_version, removed_count=count, removed_folder_count=len(subtree)), ref
            )

    def add_assets(self, id: int, folder_id: int, data: AddAssets) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            folder(db, id, folder_id)
            ids = set(data.asset_ids)
            if set(db.scalars(select(Asset.id).where(Asset.id.in_(ids)))) != ids:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            existing = set(db.scalars(select(ProjectAsset.asset_id).where(ProjectAsset.folder_id == folder_id)))
            added = ids - existing
            if added:
                db.add_all(ProjectAsset(folder_id=folder_id, asset_id=i) for i in sorted(added))
                row.row_version += 1
            return Committed(AssetsAdded(added_count=len(added), skipped_count=len(ids) - len(added), row_version=row.row_version), ref)

    def remove_asset(self, id: int, folder_id: int, asset_id: int, data: Version) -> Committed:
        with self._write(id, data.expected_version) as (db, row, ref):
            folder(db, id, folder_id)
            item = db.scalar(select(ProjectAsset).where(ProjectAsset.folder_id == folder_id, ProjectAsset.asset_id == asset_id))
            if item is None:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            db.delete(item)
            row.row_version += 1
            return Committed(FolderChanged(folder_id=folder_id, row_version=row.row_version, removed_count=1), ref)
