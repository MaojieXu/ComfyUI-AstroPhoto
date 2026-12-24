"""Database-backed Asset HTTP operations."""

from functools import partial

from pydantic import field_validator

from ...schemas.assets import (
    AssetDetail,
    AssetPage,
    AssetPatch,
    AssetStatistics,
    FilePage,
    FrameChange,
    FramePatch,
    ReferencePage,
    SourcePage,
)
from ...schemas.common import IdPath, InputModel, ResourceId
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute
from .asset_queries import AssetFilesQuery, AssetListQuery, AssetRelationQuery, AssetSourceQuery, StatisticsQuery, _decimal

assets_route = partial(JsonRoute, policy=AccessPolicy.LIBRARY, target=BrowserTarget.STORAGE, scope=Scope.STORAGE)


class AssetFilePath(InputModel):
    id: ResourceId
    file_id: ResourceId

    @field_validator("id", "file_id", mode="before")
    @classmethod
    def parse_path_id(cls, value: object) -> int:
        return _decimal(value, "path ID")


def statistics_routes() -> list[JsonRoute]:
    return [
        assets_route(
            method="GET",
            path="/assets/statistics",
            body_limit=0,
            query_model=StatisticsQuery,
            response_model=AssetStatistics,
            action=lambda ctx, data: require_services(ctx).asset_record_service.report_asset_statistics(data.query),
        )
    ]


def query_routes() -> list[JsonRoute]:
    base = "/assets"
    item = base + "/{id}"
    return [
        assets_route(
            method="GET",
            path=base,
            body_limit=0,
            query_model=AssetListQuery,
            response_model=AssetPage,
            action=lambda ctx, data: require_services(ctx).asset_record_service.list_asset_summaries(data.query),
        ),
        assets_route(
            method="GET",
            path=item,
            body_limit=0,
            path_model=IdPath,
            response_model=AssetDetail,
            action=lambda ctx, data: require_services(ctx).asset_record_service.read_asset_detail(data.path.id),
        ),
        assets_route(
            method="GET",
            path=item + "/files",
            body_limit=0,
            path_model=IdPath,
            query_model=AssetFilesQuery,
            response_model=FilePage,
            action=lambda ctx, data: require_services(ctx).asset_record_service.read_asset_file_page(data.path.id, data.query),
        ),
    ]


def frame_exclusion_routes() -> list[JsonRoute]:
    return [
        assets_route(
            method="PATCH",
            path="/assets/{id}/files/{file_id}",
            path_model=AssetFilePath,
            body_model=FramePatch,
            body_required=True,
            response_model=FrameChange,
            action=lambda ctx, data: require_services(ctx).asset_record_service.set_frame_excluded(
                data.path.id, data.path.file_id, data.body
            ),
        )
    ]


def edit_routes() -> list[JsonRoute]:
    return [
        assets_route(
            method="PATCH",
            path="/assets/{id}",
            path_model=IdPath,
            body_model=AssetPatch,
            body_required=True,
            response_model=AssetDetail,
            action=lambda ctx, data: require_services(ctx).asset_record_service.update_asset_details(data.path.id, data.body),
        )
    ]


def relation_routes() -> list[JsonRoute]:
    base = "/assets/{id}"
    return [
        assets_route(
            method="GET",
            path=base + "/references",
            body_limit=0,
            path_model=IdPath,
            query_model=AssetRelationQuery,
            response_model=ReferencePage,
            action=lambda ctx, data: require_services(ctx).asset_record_service.read_asset_reference_page(data.path.id, data.query),
        ),
        assets_route(
            method="GET",
            path=base + "/provenance",
            body_limit=0,
            path_model=IdPath,
            query_model=AssetSourceQuery,
            response_model=SourcePage,
            action=lambda ctx, data: require_services(ctx).asset_record_service.read_asset_provenance(data.path.id, data.query),
        ),
    ]


def routes() -> list[JsonRoute]:
    return [*statistics_routes(), *query_routes(), *frame_exclusion_routes(), *edit_routes(), *relation_routes()]
