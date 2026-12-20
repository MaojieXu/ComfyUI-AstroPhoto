"""Organize live asset references in virtual project directories."""

from pydantic import field_validator

from ...schemas.common import IdPath, ResourceId
from ...schemas.equipment_common import Page
from ...schemas.organization import ConfirmDelete, Summary
from ...schemas.projects import (
    AddAssets,
    AssetsAdded,
    FolderChanged,
    FolderCreate,
    FolderUpdate,
    ProjectCreate,
    ProjectDeleted,
    ProjectDetail,
    ProjectUpdate,
    Version,
)
from ..dependencies import require_services
from .asset_queries import _decimal
from .assets import assets_route
from .organization import ProjectListQuery


class FolderPath(IdPath):
    folder_id: ResourceId

    @field_validator("folder_id", mode="before")
    @classmethod
    def parse_folder(cls, value):
        return _decimal(value, "folder ID")


class PositionPath(FolderPath):
    asset_id: ResourceId

    @field_validator("asset_id", mode="before")
    @classmethod
    def parse_asset(cls, value):
        return _decimal(value, "asset ID")


def routes():
    return [
        assets_route(
            method="GET",
            path="/projects",
            query_model=ProjectListQuery,
            body_limit=0,
            response_model=Page[Summary],
            action=lambda ctx, d: require_services(ctx).projects.list(d.query),
        ),
        assets_route(
            method="GET",
            path="/projects/{id}",
            path_model=IdPath,
            body_limit=0,
            response_model=ProjectDetail,
            action=lambda ctx, d: require_services(ctx).projects.get(d.path.id),
        ),
        assets_route(
            method="POST",
            path="/projects",
            body_model=ProjectCreate,
            body_required=True,
            response_model=ProjectDetail,
            action=lambda ctx, d: require_services(ctx).projects.create(d.body),
        ),
        assets_route(
            method="PATCH",
            path="/projects/{id}",
            path_model=IdPath,
            body_model=ProjectUpdate,
            body_required=True,
            response_model=ProjectDetail,
            action=lambda ctx, d: require_services(ctx).projects.update(d.path.id, d.body),
        ),
        assets_route(
            method="DELETE",
            path="/projects/{id}",
            path_model=IdPath,
            body_model=ConfirmDelete,
            body_required=True,
            response_model=ProjectDeleted,
            action=lambda ctx, d: require_services(ctx).projects.delete(d.path.id, d.body),
        ),
        assets_route(
            method="POST",
            path="/projects/{id}/folders",
            path_model=IdPath,
            body_model=FolderCreate,
            body_required=True,
            response_model=FolderChanged,
            action=lambda ctx, d: require_services(ctx).projects.folder_create(d.path.id, d.body),
        ),
        assets_route(
            method="PATCH",
            path="/projects/{id}/folders/{folder_id}",
            path_model=FolderPath,
            body_model=FolderUpdate,
            body_required=True,
            response_model=FolderChanged,
            action=lambda ctx, d: require_services(ctx).projects.folder_update(d.path.id, d.path.folder_id, d.body),
        ),
        assets_route(
            method="DELETE",
            path="/projects/{id}/folders/{folder_id}",
            path_model=FolderPath,
            body_model=ConfirmDelete,
            body_required=True,
            response_model=FolderChanged,
            action=lambda ctx, d: require_services(ctx).projects.folder_delete(d.path.id, d.path.folder_id, d.body),
        ),
        assets_route(
            method="POST",
            path="/projects/{id}/folders/{folder_id}/assets",
            path_model=FolderPath,
            body_model=AddAssets,
            body_required=True,
            response_model=AssetsAdded,
            action=lambda ctx, d: require_services(ctx).projects.add_assets(d.path.id, d.path.folder_id, d.body),
        ),
        assets_route(
            method="DELETE",
            path="/projects/{id}/folders/{folder_id}/assets/{asset_id}",
            path_model=PositionPath,
            body_model=Version,
            body_required=True,
            response_model=FolderChanged,
            action=lambda ctx, d: require_services(ctx).projects.remove_asset(d.path.id, d.path.folder_id, d.path.asset_id, d.body),
        ),
    ]
