"""Stream one eight-bit display preview of a registered Asset."""

from aiohttp import web
from pydantic import Field, field_validator

from ...schemas.schema_models import IdentifierPathInput, ProtocolQueryModel, ResourceIdentifierValue, parse_positive_decimal
from ..dependencies import (
    HttpRequestContext,
    RequestStorageScope,
    resolve_library_services,
)
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..pixels import write_pixel_response
from ..request import HttpRequestData, build_invalid_request_error
from ..router import NativeHttpResponse, NativeHttpRouteDefinition


class PreviewQueryModel(ProtocolQueryModel):
    """Parse version and optional file selectors for Asset previews."""

    expected_asset_version: ResourceIdentifierValue = Field(alias="expected_version")
    target_file_identifier: ResourceIdentifierValue | None = Field(default=None, alias="file_id")

    @field_validator("expected_asset_version", "target_file_identifier", mode="before")
    @classmethod
    def parse_identifier_value(cls, encoded_identifier_value: object, validation_field_info) -> int:
        """Parse one canonical decimal preview selector.

        Args:
            encoded_identifier_value: Raw query-string selector to parse.
            validation_field_info: Pydantic context naming the active field.

        Returns:
            Parsed resource identifier accepted by the declared field.
        """
        return parse_positive_decimal(encoded_identifier_value, f"a decimal {validation_field_info.field_name}")


async def stream_asset_preview(
    incoming_http_request: web.Request,
    http_request_context: HttpRequestContext,
    native_http_response: NativeHttpResponse,
) -> web.StreamResponse:
    """Render and completely stream one Asset display preview.

    Args:
        incoming_http_request: Incoming aiohttp request carrying validated selectors.
        http_request_context: Authorized request context with active library services.
        native_http_response: Native response context applying correlation headers.

    Returns:
        Prepared stream response containing the complete eight-bit preview body.
    """
    if incoming_http_request.can_read_body:
        raise build_invalid_request_error("body", "unexpected")
    validated_http_input = HttpRequestData(
        dict(incoming_http_request.match_info),
        tuple(incoming_http_request.query.items()),
        b"",
    ).parse_request_input(
        path_input_model=IdentifierPathInput,
        query_input_model=PreviewQueryModel,
        body_input_model=None,
        is_body_required=False,
    )
    asset_preview_frame = await resolve_library_services(http_request_context).asset_preview_service.load_asset_preview(
        validated_http_input.validated_path_input.path_resource_identifier,
        validated_http_input.validated_query_input.expected_asset_version,
        validated_http_input.validated_query_input.target_file_identifier,
        request_connection_predicate=lambda: (
            incoming_http_request.transport is not None and not incoming_http_request.transport.is_closing()
        ),
    )
    return await write_pixel_response(incoming_http_request, native_http_response, asset_preview_frame)


def build_asset_preview_routes() -> list[NativeHttpRouteDefinition]:
    """Build the native HTTP route for streaming Asset previews."""
    return [
        NativeHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/assets/{id}/preview",
            route_action_callback=stream_asset_preview,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            path_input_model=IdentifierPathInput,
            query_input_model=PreviewQueryModel,
        )
    ]
