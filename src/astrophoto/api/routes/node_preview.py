"""Serve published node-result pixels, member names, and source selection."""

from collections.abc import Callable
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Literal, cast

from aiohttp import web
from pydantic import Field

from ...core.concurrency import run_blocking_work
from ...core.constants import DEFAULT_JSON_LIMIT_BYTES
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.i18n import translate_public_message
from ...core.resource_budget import ExecutionResourceRequest
from ...host.source_dialog import select_host_source_path
from ...schemas.node_preview import NodeResultRenderRequest, PublishedResultReference
from ...schemas.schema_models import ProtocolInputModel, ProtocolOutputModel
from ...services.media.pixels import PixelFrameBuffer
from ...services.nodes.cache import CanvasResultCache
from ...services.nodes.preview.display import render_preview_pixels
from ...services.nodes.preview.frames import PublishedMatrixFrameRecord, open_display_frame
from ...services.nodes.results import NodeResultStore, PublishedNodeReference, PublishedResultMetadata
from ...services.nodes.worker import run_node_compute_request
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


class MemberNamesOutput(ProtocolOutputModel):
    """Expose the ordered member filenames of one published result."""

    published_member_filenames: list[str] = Field(alias="names")


class SourcePickerInput(ProtocolInputModel):
    """Declare the localized host source-picker request."""

    requested_source_kind: Literal["program"] = Field(alias="kind")
    dialog_language_code: Literal["zh", "en"] = Field(default="en", alias="language")


class SourcePickedOutput(ProtocolOutputModel):
    """Expose the host source-picker outcome and optional selected path."""

    source_pick_status: Literal["selected", "cancelled", "busy", "unavailable"] = Field(alias="status")
    selected_source_path: str | None = Field(alias="path")


def _resolve_source_selection(
    source_picker_input: SourcePickerInput,
) -> dict[str, str | None]:
    """Open the host picker with a localized title for the requested source kind.

    Args:
        source_picker_input: Validated picker kind and localization language.

    Returns:
        Host picker outcome mapping with a safe optional selected path.
    """
    return select_host_source_path(
        "file",
        translate_public_message("dialogs.select_program", source_picker_input.dialog_language_code),
    )


def _build_publication_reference(node_result_reference: PublishedResultReference) -> PublishedNodeReference:
    """Select the same canvas, node, generation and port for pixels and member names."""
    return PublishedNodeReference(
        node_result_reference.target_canvas_identifier,
        node_result_reference.canvas_node_identifier,
        node_result_reference.result_generation_identifier,
        node_result_reference.target_output_port_name,
    )


def _acquire_published_image(
    node_result_store: NodeResultStore,
    node_result_reference: PublishedResultReference,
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
    published_node_reference = _build_publication_reference(node_result_reference)
    (
        published_image_source,
        _,
        published_result_metadata,
    ) = publication_lease_stack.enter_context(node_result_store.acquire_published_image(published_node_reference))
    return published_image_source, published_result_metadata


def _render_node_preview(
    canvas_result_cache: CanvasResultCache,
    node_render_request: NodeResultRenderRequest,
    preview_cancellation_callback:Callable[[],None]|None=None,
) -> tuple[PixelFrameBuffer, dict[str, str]]:
    """Render one published node result and build its native pixel metadata headers.

    Args:
        canvas_result_cache: Available cache owning node result publications.
        node_render_request: Validated render request selecting source and stretch options.
        preview_cancellation_callback: Cancel stale viewport admission before accessing pixels.

    Returns:
        Packed pixel frame and native response metadata headers.
    """
    if not canvas_result_cache.is_cache_available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    node_result_store = canvas_result_cache.node_result_store
    with ExitStack() as publication_lease_stack:
        source_node_reference = _build_publication_reference(node_render_request.source_result_reference)
        try:
            display_growth_bytes = node_result_store.estimate_execution_peak_bytes(source_node_reference,is_display_request=True)
            if node_render_request.baseline_result_reference:
                baseline_node_reference = _build_publication_reference(node_render_request.baseline_result_reference)
                if baseline_node_reference!=source_node_reference:
                    display_growth_bytes+=node_result_store.estimate_execution_peak_bytes(baseline_node_reference,is_display_request=True)
            check_preview_admission = publication_lease_stack.enter_context(node_result_store.open_node_computation(
                source_node_reference.target_canvas_identifier,source_node_reference.canvas_node_identifier,
                0,is_preview_execution=True,requested_cpu_slots=0,execution_interrupt_callback=preview_cancellation_callback,
            ))
        except (RuntimeError,KeyError,FileNotFoundError) as source_reference_error:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from source_reference_error
        baseline_image_source = None
        baseline_display_value_bounds = None
        # Snapshot metadata and pin both publications before releasing the cache lock.
        with node_result_store.state_condition_lock:
            try:
                (
                    published_image_source,
                    published_result_metadata,
                ) = _acquire_published_image(
                    node_result_store,
                    node_render_request.source_result_reference,
                    publication_lease_stack,
                )
                if node_render_request.baseline_result_reference is not None:
                    (
                        baseline_image_source,
                        baseline_result_metadata,
                    ) = _acquire_published_image(
                        node_result_store,
                        node_render_request.baseline_result_reference,
                        publication_lease_stack,
                    )
                    baseline_display_value_bounds = baseline_result_metadata.display_value_bounds
            except (FileNotFoundError, KeyError, RuntimeError) as published_metadata_error:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from published_metadata_error
        display_source_path = published_image_source if isinstance(published_image_source,Path) else None
        runtime_resource_manager = node_result_store.runtime_resource_manager
        output_bounds_pixels = node_render_request.viewport_bounds_pixels or published_result_metadata.original_pixel_dimensions
        output_area_pixels = output_bounds_pixels[-2] * output_bounds_pixels[-1] if output_bounds_pixels else 0
        should_dispatch_display = (
            runtime_resource_manager is not None and display_source_path is not None and display_source_path.suffix == ".npy"
            and display_growth_bytes >= 32 * 1024**2 and 0 < output_area_pixels <= 8192**2
        )
        if not should_dispatch_display:
            display_growth_bytes = max(display_growth_bytes, output_area_pixels * published_result_metadata.image_channel_count)
        display_resource_request = ExecutionResourceRequest(
            f"node:{source_node_reference.target_canvas_identifier}:{source_node_reference.canvas_node_identifier}",
            "inspector" if node_render_request.viewport_bounds_pixels else "preview",display_growth_bytes)
        if runtime_resource_manager and not should_dispatch_display:
            publication_lease_stack.enter_context(runtime_resource_manager.open_execution_scope(display_resource_request, check_preview_admission))
        published_image_source = publication_lease_stack.enter_context(
            open_display_frame(
                published_image_source,
                node_result_store.preview_display_cache,
                node_render_request.source_result_reference.result_generation_identifier,
                node_render_request.source_result_reference.target_output_port_name,
            )
        )
        if baseline_image_source is not None and node_render_request.baseline_result_reference is not None:
            baseline_image_source = publication_lease_stack.enter_context(
                open_display_frame(
                    baseline_image_source,
                    node_result_store.preview_display_cache,
                    node_render_request.baseline_result_reference.result_generation_identifier,
                    node_render_request.baseline_result_reference.target_output_port_name,
                )
            )
        original_pixel_shape = published_image_source.matrix_pixel_shape[-2:]
        if node_render_request.viewport_bounds_pixels and len(node_render_request.viewport_bounds_pixels) == 4:
            viewport_left_pixels, viewport_top_pixels, viewport_width_pixels, viewport_height_pixels = (
                node_render_request.viewport_bounds_pixels
            )
            pyramid_step_pixels = 1 << node_render_request.pyramid_level_index
            if (viewport_left_pixels + viewport_width_pixels - 1) * pyramid_step_pixels >= original_pixel_shape[1] or (
                viewport_top_pixels + viewport_height_pixels - 1
            ) * pyramid_step_pixels >= original_pixel_shape[0]:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        if should_dispatch_display:
            published_image_source.render_region_callback = partial(run_node_compute_request,runtime_resource_manager,display_resource_request,
                cancellation_check_callback=check_preview_admission)
            published_image_source.render_source_path = display_source_path
        preview_pixel_frame, has_independent_channels = render_preview_pixels(
            published_image_source,
            pyramid_level_index=node_render_request.pyramid_level_index,
            viewport_pixel_bounds=node_render_request.viewport_bounds_pixels,
            requested_stretch_mode=node_render_request.stretch_correction_mode,
            is_channel_linked=node_render_request.is_display_pair_linked,
            baseline_frame_or_path=baseline_image_source,
            display_value_bounds=published_result_metadata.display_value_bounds,
            baseline_value_bounds=baseline_display_value_bounds,
        )
    pixel_metadata_headers = {
        "X-AstroPhoto-Pixel-Format": "uint8",
        "X-AstroPhoto-Original-Width": str(original_pixel_shape[1]),
        "X-AstroPhoto-Original-Height": str(original_pixel_shape[0]),
        "X-AstroPhoto-Independent": "1" if has_independent_channels else "0",
    }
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
        body_input_model=NodeResultRenderRequest,
        is_body_required=True,
    )
    def check_preview_request()->None:
        """Abandon superseded HTTP readers before decoding or acquiring another grant."""
        request_transport_handle=incoming_http_request.transport
        if request_transport_handle is None or request_transport_handle.is_closing():
            raise InterruptedError("Preview client disconnected")
    preview_pixel_frame, pixel_metadata_headers = await run_blocking_work(
        partial(
            _render_node_preview,
            resolve_library_services(http_request_context).canvas_result_cache,
            cast(
                NodeResultRenderRequest,
                validated_http_input.validated_body_input,
            ),
            check_preview_request,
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
    node_result_reference: PublishedResultReference,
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
            published_member_filenames=canvas_result_cache.node_result_store.list_member_filenames(
                _build_publication_reference(node_result_reference)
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
            body_input_model=NodeResultRenderRequest,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/nodes/members",
            body_input_model=PublishedResultReference,
            is_body_required=True,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            response_output_model=MemberNamesOutput,
            caller_access_kind=CallerAccessKind.BROWSER,
            route_action_callback=lambda http_request_context, validated_http_input: _read_member_names(
                resolve_library_services(http_request_context).canvas_result_cache,
                cast(
                    PublishedResultReference,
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
