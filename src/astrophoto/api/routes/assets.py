"""Database-backed Asset HTTP operations."""

from functools import partial

from pydantic import Field, field_validator

from ...schemas.assets import (
    AssetDetailRecord,
    AssetFramePatchInput,
    AssetMetadataPatchInput,
    AssetPageResponse,
    AssetReferencePageResponse,
    AssetSourcePageResponse,
    AssetStatisticsResponse,
    FrameExclusionChangeRecord,
    ManagedFilePageResponse,
)
from ...schemas.schema_models import IdentifierPathInput, ProtocolInputModel, ResourceIdentifierValue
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


class AssetFilePathInput(ProtocolInputModel):
    """Validate Asset and managed-file identifiers from request paths."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")

    @field_validator("target_asset_identifier", "managed_file_identifier", mode="before")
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
            response_output_model=AssetStatisticsResponse,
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
            response_output_model=AssetPageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.list_asset_summaries(validated_http_input.validated_query_input),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path,
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=AssetDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_detail(validated_http_input.validated_path_input.path_resource_identifier),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path + "/files",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            query_input_model=AssetFilesQueryModel,
            response_output_model=ManagedFilePageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_file_page(
                validated_http_input.validated_path_input.path_resource_identifier,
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
            body_input_model=AssetFramePatchInput,
            is_body_required=True,
            response_output_model=FrameExclusionChangeRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.set_frame_excluded(
                validated_http_input.validated_path_input.target_asset_identifier,
                validated_http_input.validated_path_input.managed_file_identifier,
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
            path_input_model=IdentifierPathInput,
            body_input_model=AssetMetadataPatchInput,
            is_body_required=True,
            response_output_model=AssetDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.update_asset_details(
                validated_http_input.validated_path_input.path_resource_identifier,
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
            path_input_model=IdentifierPathInput,
            query_input_model=AssetRelationQueryModel,
            response_output_model=AssetReferencePageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_reference_page(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_query_input,
            ),
        ),
        assets_route_factory(
            http_method_name="GET",
            route_path_template=asset_item_path + "/provenance",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            query_input_model=AssetSourceQueryModel,
            response_output_model=AssetSourcePageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).asset_record_service.read_asset_provenance(
                validated_http_input.validated_path_input.path_resource_identifier,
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
