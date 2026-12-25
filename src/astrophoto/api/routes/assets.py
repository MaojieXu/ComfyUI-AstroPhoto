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
from ...schemas.schema_models import IdPath, InputModel, ResourceId
from ..dependencies import RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition
from .asset_queries import (
    AssetFilesQueryModel,
    AssetListQueryModel,
    AssetRelationQueryModel,
    AssetSourceQueryModel,
    StatisticsQueryModel,
    parse_decimal_query_value,
)

assets_route_factory = partial(
    JsonHttpRouteDefinition,
    request_access_policy=RequestAccessPolicy.LIBRARY,
    browser_target_kind=BrowserTargetKind.STORAGE,
    storage_request_scope=RequestStorageScope.STORAGE,
)


class AssetFilePathInput(InputModel):
    """Validate Asset and managed-file identifiers from request paths."""

    id: ResourceId
    file_id: ResourceId

    @field_validator("id", "file_id", mode="before")
    @classmethod
    def parse_path_identifier(cls, encoded_path_identifier: object) -> int:
        """Parse one canonical decimal path identifier."""
        return parse_decimal_query_value(encoded_path_identifier, "path ID")


def build_statistics_routes() -> list[JsonHttpRouteDefinition]:
    """Build the HTTP route serving Asset library statistics."""
    return [
        assets_route_factory(
            http_method_name="GET",
            route_path_template="/assets/statistics",
            maximum_body_byte_count=0,
            query_input_model=StatisticsQueryModel,
            response_output_model=AssetStatistics,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.report_asset_statistics(validated_http_input.validated_query_input),
        )
    ]


def build_query_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP routes for Asset listing and reads."""
    assets_collection_path = "/assets"
    asset_item_path = assets_collection_path + "/{id}"
    return [
        assets_route_factory(
            http_method_name="GET",
            route_path_template=assets_collection_path,
            maximum_body_byte_count=0,
            query_input_model=AssetListQueryModel,
            response_output_model=AssetPage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.list_asset_summaries(validated_http_input.validated_query_input),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path,
            maximum_body_byte_count=0,
            path_input_model=IdPath,
            response_output_model=AssetDetail,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_detail(validated_http_input.validated_path_input.id),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path + "/files",
            maximum_body_byte_count=0,
            path_input_model=IdPath,
            query_input_model=AssetFilesQueryModel,
            response_output_model=FilePage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_file_page(
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_query_input,
            ),
        ),
    ]


def build_frame_exclusion_routes() -> list[JsonHttpRouteDefinition]:
    """Build the HTTP route updating one frame-exclusion flag."""
    return [
        assets_route_factory(
            http_method_name="PATCH",
            route_path_template="/assets/{id}/files/{file_id}",
            path_input_model=AssetFilePathInput,
            body_input_model=FramePatch,
            is_body_required=True,
            response_output_model=FrameChange,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.set_frame_excluded(
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_path_input.file_id,
                validated_http_input.validated_body_input,
            ),
        )
    ]


def build_edit_routes() -> list[JsonHttpRouteDefinition]:
    """Build the HTTP route updating editable Asset metadata."""
    return [
        assets_route_factory(
            http_method_name="PATCH",
            route_path_template="/assets/{id}",
            path_input_model=IdPath,
            body_input_model=AssetPatch,
            is_body_required=True,
            response_output_model=AssetDetail,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.update_asset_details(
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_body_input,
            ),
        )
    ]


def build_relation_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP routes for Asset reference and provenance pages."""
    asset_item_path = "/assets/{id}"
    return [
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path + "/references",
            maximum_body_byte_count=0,
            path_input_model=IdPath,
            query_input_model=AssetRelationQueryModel,
            response_output_model=ReferencePage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_reference_page(
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_query_input,
            ),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path + "/provenance",
            maximum_body_byte_count=0,
            path_input_model=IdPath,
            query_input_model=AssetSourceQueryModel,
            response_output_model=SourcePage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_provenance(
                validated_http_input.validated_path_input.id,
                validated_http_input.validated_query_input,
            ),
        ),
    ]


def build_asset_routes() -> list[JsonHttpRouteDefinition]:
    """Build every Asset query, relation, and edit HTTP route."""
    return [
        *build_statistics_routes(),
        *build_query_routes(),
        *build_frame_exclusion_routes(),
        *build_edit_routes(),
        *build_relation_routes(),
    ]
