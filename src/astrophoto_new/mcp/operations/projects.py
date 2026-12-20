"""Organize live asset references in virtual project directories."""

from ...schemas.common import ResourceId
from ...schemas.equipment_common import Page
from ...schemas.organization import ConfirmDelete, Summary, Target
from ...schemas.projects import (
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
from .organization import organization_operation

CATEGORY = "projects"
DESCRIPTION = "Organize live asset references in virtual project directories."


class UpdateArgs(ProjectUpdate):
    project_id: ResourceId


class DeleteArgs(ConfirmDelete):
    project_id: ResourceId


class FolderCreateArgs(FolderCreate):
    project_id: ResourceId


class FolderUpdateArgs(FolderUpdate):
    project_id: ResourceId
    folder_id: ResourceId


class FolderDeleteArgs(ConfirmDelete):
    project_id: ResourceId
    folder_id: ResourceId


class AddAssetsArgs(AddAssets):
    project_id: ResourceId
    folder_id: ResourceId


class RemoveAssetArgs(Version):
    project_id: ResourceId
    folder_id: ResourceId
    asset_id: ResourceId


def operations(app):
    op = organization_operation(app, CATEGORY, lambda services: services.projects)
    return [
        op(
            "project_list",
            "Filter by name, UTC ranges or has_assets. Keep filters and sort when paging.",
            ProjectQuery,
            Page[Summary],
            lambda s, d: s.list(d),
            read=True,
        ),
        op(
            "project_get",
            "Read by integer ID or exact name. Check version and affected members before writes.",
            Target,
            ProjectDetail,
            lambda s, d: s.get(d.target),
            read=True,
        ),
        op(
            "project_create",
            "Create a uniquely named project with three editable default folders.",
            ProjectCreate,
            ProjectDetail,
            lambda s, d: s.create(d),
        ),
        op(
            "project_update",
            "Edit project name or notes.",
            UpdateArgs,
            ProjectDetail,
            lambda s, d: s.update(d.project_id, d),
        ),
        op(
            "project_delete",
            "Confirm project deletion after showing affected references. Files remain.",
            DeleteArgs,
            ProjectDeleted,
            lambda s, d: s.delete(d.project_id, d),
        ),
        op(
            "project_folder_create",
            "Create under a folder ID in this project, including its root.",
            FolderCreateArgs,
            FolderChanged,
            lambda s, d: s.folder_create(d.project_id, d),
        ),
        op(
            "project_folder_update",
            "Rename a non-root folder.",
            FolderUpdateArgs,
            FolderChanged,
            lambda s, d: s.folder_update(
                d.project_id,
                d.folder_id,
                d,
            ),
        ),
        op(
            "project_folder_delete",
            "Confirm removal of this subtree and its references. No media is deleted.",
            FolderDeleteArgs,
            FolderChanged,
            lambda s, d: s.folder_delete(
                d.project_id,
                d.folder_id,
                d,
            ),
        ),
        op(
            "project_add_assets",
            "Pass asset_ids to add existing assets. Skip duplicates.",
            AddAssetsArgs,
            AssetsAdded,
            lambda s, d: s.add_assets(d.project_id, d.folder_id, d),
        ),
        op(
            "project_remove_asset",
            "Remove one location only. Keep the asset and other locations.",
            RemoveAssetArgs,
            FolderChanged,
            lambda s, d: s.remove_asset(
                d.project_id,
                d.folder_id,
                d.asset_id,
                d,
            ),
        ),
    ]
