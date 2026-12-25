"""Serve published node-result pixels, member names, and source selection."""

from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Literal, cast

from aiohttp import web

from ...core.concurrency import run_blocking_work
from ...core.constants import DEFAULT_JSON_LIMIT_BYTES
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.i18n import translate_public_message
from ...host.source_dialog import select_host_source_path
from ...schemas.schema_models import InputModel, OutputModel
from ...schemas.node_preview import NodeRenderRequest, NodeResultReference
from ...services.media.pixels import PixelFrameBuffer
from ...services.nodes.cache import CanvasResultCache
from ...services.nodes.preview.display import render_preview_pixels
from ...services.nodes.preview.frames import PublishedMatrixFrameRecord
from ...services.nodes.results import NodeResultStore, PublishedNodeReference, PublishedResultMetadata
from ..dependencies import (
    HttpRequestContext,
    RequestStorageScope,
    resolve_library_services,
)
from ..middleware.security import (
    BrowserTargetKind,
    CallerAccessKind,
    RequestAccessPolicy,
)
from ..pixels import write_pixel_response
from ..request import HttpRequestData, read_json_body
from ..router import (
    JsonHttpRouteDefinition,
    NativeHttpResponse,
    NativeHttpRouteDefinition,
)


class MemberNamesOutput(OutputModel):
    """Expose the ordered member filenames of one published result."""

    names: list[str]


class SourcePickerInput(InputModel):
    """Declare the localized host source-picker request."""

    kind: Literal["file", "folder", "program"]
    language: Literal["zh", "en"] = "en"


class SourcePickedOutput(OutputModel):
    """Expose the host source-picker outcome and optional selected path."""

    status: Literal["selected", "cancelled", "busy", "unavailable"]
    path: str | None


def _resolve_source_selection(
    source_picker_input: SourcePickerInput,
) -> dict[str, str | None]:
    """Open the host picker with a localized title for the requested source kind.

    Args:
        source_picker_input: Validated picker kind and localization language.

    Returns:
        Host picker outcome mapping with a safe optional selected path.
    """
    if source_picker_input.kind == "program":
        return select_host_source_path(
            "file",
            translate_public_message("dialogs.select_program", source_picker_input.language),
        )
    return select_host_source_path(
        source_picker_input.kind,
        translate_public_message("dialogs.select_source", source_picker_input.language),
    )


def _acquire_published_image(
    node_result_store: NodeResultStore,
    node_result_reference: NodeResultReference,
    publication_lease_stack: ExitStack,
) -> tuple[Path | PublishedMatrixFrameRecord, PublishedResultMetadata]:
    """Acquire one published image lease through the request-owned exit stack.

    Args:
        node_result_store: Result store owning the requested publication.
        node_result_reference: Wire reference selecting the published output.
        publication_lease_stack: Exit stack that releases every acquired publication lease.

    Returns:
        Published image source and its immutable result metadata.
    """
    published_node_reference = PublishedNodeReference(
        node_result_reference.canvas_id,
        node_result_reference.node_id,
        node_result_reference.generation,
        node_result_reference.port,
    )
    (
        published_image_path,
        _unused_publication_record,
        published_result_metadata,
    ) = publication_lease_stack.enter_context(node_result_store.acquire_published_image(published_node_reference))
    return published_image_path, published_result_metadata


def _render_node_preview(
    canvas_result_cache: CanvasResultCache,
    node_render_request: NodeRenderRequest,
) -> tuple[PixelFrameBuffer, dict[str, str]]:
    """Render one published node result and build its native pixel metadata headers.

    Args:
        canvas_result_cache: Available cache owning node result publications.
        node_render_request: Validated render request selecting source and stretch options.

    Returns:
        Packed pixel frame and native response metadata headers.
    """
    if not canvas_result_cache.is_cache_available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    node_result_store = canvas_result_cache.node_result_store
    with ExitStack() as publication_lease_stack:
        baseline_source_reference = None
        baseline_display_bounds = None
        # Snapshot metadata and pin both publications before releasing the cache lock.
        with node_result_store.state_condition_lock:
            try:
                (
                    published_image_source,
                    published_result_metadata,
                ) = _acquire_published_image(
                    node_result_store,
                    node_render_request.source,
                    publication_lease_stack,
                )
                if node_render_request.baseline is not None:
                    (
                        baseline_source_reference,
                        baseline_result_metadata,
                    ) = _acquire_published_image(
                        node_result_store,
                        node_render_request.baseline,
                        publication_lease_stack,
                    )
                    baseline_display_bounds = baseline_result_metadata.display_value_bounds
            except (FileNotFoundError, KeyError, RuntimeError) as published_metadata_error:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from published_metadata_error
        original_pixel_shape = (
            published_image_source.matrix_pixel_shape[-2:] if isinstance(published_image_source, PublishedMatrixFrameRecord) else None
        )
        raw_sample_values = None
        if node_render_request.viewport and len(node_render_request.viewport) == 4:
            (
                viewport_left_pixels,
                viewport_top_pixels,
                viewport_width_pixels,
                viewport_height_pixels,
            ) = node_render_request.viewport
            pyramid_step_pixels = 1 << node_render_request.level
            if (
                not original_pixel_shape
                or (viewport_left_pixels + viewport_width_pixels - 1) * pyramid_step_pixels >= original_pixel_shape[1]
                or (viewport_top_pixels + viewport_height_pixels - 1) * pyramid_step_pixels >= original_pixel_shape[0]
            ):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            if (
                not node_render_request.level
                and viewport_width_pixels == viewport_height_pixels == 1
                and isinstance(published_image_source, PublishedMatrixFrameRecord)
            ):
                raw_sample_values = ",".join(
                    str(float(sample_channel_value))
                    for sample_channel_value in published_image_source.published_matrix_pixels.reshape(-1, *original_pixel_shape)[
                        :, viewport_top_pixels, viewport_left_pixels
                    ]
                )
        preview_pixel_frame, has_independent_channels = render_preview_pixels(
            published_image_source,
            pyramid_level_index=node_render_request.level,
            viewport_pixel_bounds=node_render_request.viewport,
            requested_stretch_mode=node_render_request.mode,
            is_channel_linked=node_render_request.linked,
            baseline_source_path=baseline_source_reference,
            display_value_bounds=published_result_metadata.display_value_bounds,
            baseline_value_bounds=baseline_display_bounds,
        )
    pixel_metadata_headers = {
        "X-AstroPhoto-Pixel-Format": "uint16le" if isinstance(published_image_source, Path) else "uint8",
        "X-AstroPhoto-Original-Width": str(original_pixel_shape[1] if original_pixel_shape else preview_pixel_frame.image_width_pixels),
        "X-AstroPhoto-Original-Height": str(original_pixel_shape[0] if original_pixel_shape else preview_pixel_frame.image_height_pixels),
        "X-AstroPhoto-Independent": "1" if has_independent_channels else "0",
    }
    if raw_sample_values is not None:
        pixel_metadata_headers["X-AstroPhoto-Sample"] = raw_sample_values
    if published_result_metadata.output_placement_rect is not None:
        pixel_metadata_headers["X-AstroPhoto-Placement"] = ",".join(map(str, published_result_metadata.output_placement_rect))
    return preview_pixel_frame, pixel_metadata_headers


async def render_node_preview_pixels(
    incoming_http_request: web.Request,
    http_request_context: HttpRequestContext,
    native_http_response: NativeHttpResponse,
) -> web.StreamResponse:
    """Render and stream one published node result as browser pixel bytes.

    Args:
        incoming_http_request: Incoming aiohttp request carrying the render JSON.
        http_request_context: Authorized request context with active library services.
        native_http_response: Native response context applying correlation headers.

    Returns:
        Prepared stream response containing the complete rendered pixel body.
    """
    validated_http_input = HttpRequestData(
        dict(incoming_http_request.match_info),
        tuple(incoming_http_request.query.items()),
        await read_json_body(incoming_http_request, DEFAULT_JSON_LIMIT_BYTES),
    ).parse_request_input(
        path_input_model=None,
        query_input_model=None,
        body_input_model=NodeRenderRequest,
        is_body_required=True,
    )
    preview_pixel_frame, pixel_metadata_headers = await run_blocking_work(
        partial(
            _render_node_preview,
            resolve_library_services(http_request_context).canvas_result_cache,
            cast(
                NodeRenderRequest,
                validated_http_input.validated_body_input,
            ),
        ),
        worker_event_source="http",
    )
    return await write_pixel_response(
        incoming_http_request,
        native_http_response,
        preview_pixel_frame,
        pixel_metadata_headers,
    )


def _read_member_names(
    canvas_result_cache: CanvasResultCache,
    node_result_reference: NodeResultReference,
) -> MemberNamesOutput:
    """Read ordered member filenames for one borrowed published result.

    Args:
        canvas_result_cache: Available cache owning node result publications.
        node_result_reference: Wire reference selecting the published output.

    Returns:
        Output model containing the published member filenames.
    """
    if not canvas_result_cache.is_cache_available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    try:
        return MemberNamesOutput(
            names=canvas_result_cache.node_result_store.list_member_filenames(
                PublishedNodeReference(
                    node_result_reference.canvas_id,
                    node_result_reference.node_id,
                    node_result_reference.generation,
                    node_result_reference.port,
                )
            )
        )
    except (KeyError, RuntimeError) as published_metadata_error:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from published_metadata_error


def build_node_preview_routes() -> list[NativeHttpRouteDefinition | JsonHttpRouteDefinition]:
    """Build HTTP route definitions for published node result previews."""
    return [
        NativeHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/nodes/render",
            route_action_callback=render_node_preview_pixels,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            body_input_model=NodeRenderRequest,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/nodes/members",
            body_input_model=NodeResultReference,
            is_body_required=True,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            response_output_model=MemberNamesOutput,
            caller_access_kind=CallerAccessKind.BROWSER,
            route_action_callback=lambda http_request_context, validated_http_input: _read_member_names(
                resolve_library_services(http_request_context).canvas_result_cache,
                cast(
                    NodeResultReference,
                    validated_http_input.validated_body_input,
                ),
            ),
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/nodes/pick-source",
            body_input_model=SourcePickerInput,
            is_body_required=True,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            response_output_model=SourcePickedOutput,
            caller_access_kind=CallerAccessKind.BROWSER,
            route_action_callback=lambda _http_request_context, validated_http_input: _resolve_source_selection(
                cast(
                    SourcePickerInput,
                    validated_http_input.validated_body_input,
                )
            ),
        ),
    ]
