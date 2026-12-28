"""Compose MCP preview panels from leased FITS images and native matrix frames."""

from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import imagecodecs
import numpy
from numpy.typing import NDArray

from ....core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS
from ....nodes import RectangleGeometryValue
from ....schemas.node_preview import (
    ComparisonPreviewRequest,
    CroppedPreviewRequest,
    FullPreviewRequest,
    RenderedPreviewImageRecord,
    TiledPreviewRequest,
)
from ..results import (
    NodePublicationKind,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)
from ..working_fits import FitsSampleScaleProcessor, has_top_down_rows, translate_display_rectangle
from .display import (
    PREVIEW_STRETCH_TARGETS,
    _read_fits_header,
    _read_image_shape,
    _read_pixel_planes,
    _render_box_overview,
    _render_matrix_display_view,
    _resolve_channel_curves,
    _resolve_display_sample_scale,
    _resolve_image_channel_count,
)
from .frames import OpenedPreviewImageAlias, PublishedMatrixFrameRecord, open_fits_image
from .stretch import ChannelStretchParameters, PixelArrayAlias, render_preview_panel

type ImagePixelPair = tuple[int, int]


def compute_fitted_pixel_size(source_pixel_dimensions: ImagePixelPair, max_edge_pixels: int) -> ImagePixelPair:
    """Scale an image down to fit within a maximum edge while preserving aspect ratio.

    Args:
        source_pixel_dimensions: Source width and height in pixels.
        max_edge_pixels: Maximum allowed width or height in pixels.

    Returns:
        Fitted width and height in pixels.
    """
    scale_factor_value = min(1, max_edge_pixels / max(source_pixel_dimensions))
    return (
        max(1, round(source_pixel_dimensions[0] * scale_factor_value)),
        max(1, round(source_pixel_dimensions[1] * scale_factor_value)),
    )


def calculate_crop_rectangle(
    source_pixel_dimensions: ImagePixelPair,
    normalized_center_values: list[float],
    crop_extent_pixels: list[int],
) -> RectangleGeometryValue:
    """Center one crop rectangle inside the source pixel grid.

    Args:
        source_pixel_dimensions: Source width and height in pixels.
        normalized_center_values: Fractional horizontal and vertical center coordinates.
        crop_extent_pixels: Requested width and height in pixels.

    Returns:
        Clamped left, top, width, and height rectangle fields in pixels.
    """
    crop_width_pixels = min(source_pixel_dimensions[0], crop_extent_pixels[0])
    crop_height_pixels = min(source_pixel_dimensions[1], crop_extent_pixels[1])
    left_offset_pixels = min(
        source_pixel_dimensions[0] - crop_width_pixels,
        max(
            0,
            round(source_pixel_dimensions[0] * normalized_center_values[0] - crop_width_pixels / 2),
        ),
    )
    top_offset_pixels = min(
        source_pixel_dimensions[1] - crop_height_pixels,
        max(
            0,
            round(source_pixel_dimensions[1] * normalized_center_values[1] - crop_height_pixels / 2),
        ),
    )
    return left_offset_pixels, top_offset_pixels, crop_width_pixels, crop_height_pixels


@dataclass(frozen=True)
class ObservedPreviewFrameRecord:
    """One leased publication together with its opened image source."""

    node_result_reference: PublishedNodeReference
    cached_publication_kind: NodePublicationKind
    published_result_metadata: PublishedResultMetadata
    opened_preview_image: OpenedPreviewImageAlias

    @property
    def image_pixel_dimensions(self) -> ImagePixelPair:
        """Return the source image width and height in pixels."""
        opened_image_shape = _read_image_shape(self.opened_preview_image)
        return opened_image_shape[-1], opened_image_shape[-2]

    @property
    def is_top_down_display(self) -> bool:
        """Return whether the opened image stores rows in top-down order."""
        return isinstance(self.opened_preview_image, PublishedMatrixFrameRecord) or has_top_down_rows(
            _read_fits_header(self.opened_preview_image)
        )

    def resolve_display_sample_scale(self) -> FitsSampleScaleProcessor:
        """Scale stored samples using this frame's display bounds or the header default."""
        return _resolve_display_sample_scale(
            _read_fits_header(self.opened_preview_image), self.published_result_metadata.display_value_bounds
        )


class _PreviewPanelRecord(NamedTuple):
    """Place one display-oriented source region in the composite preview."""

    observed_preview_frame: ObservedPreviewFrameRecord
    source_pixel_bounds: RectangleGeometryValue
    target_pixel_dimensions: ImagePixelPair
    panel_display_label: str
    panel_offset_pixels: ImagePixelPair


def render_published_preview(
    node_result_store: NodeResultStore,
    published_result_references: list[PublishedNodeReference],
    preview_comparison_request: FullPreviewRequest | ComparisonPreviewRequest,
) -> tuple[bytes, list[RenderedPreviewImageRecord]]:
    """Render one display-only PNG view and panel metadata for published results.

    Args:
        node_result_store: Result store holding the publication leases.
        published_result_references: Ordered references to observe under lease.
        preview_comparison_request: Full or comparison preview request.

    Returns:
        Encoded PNG bytes and ordered panel metadata.
    """
    with ExitStack() as resource_lease_stack:
        first_preview_reference=published_result_references[0]
        resource_lease_stack.enter_context(node_result_store.open_node_computation(
            first_preview_reference.target_canvas_identifier,first_preview_reference.canvas_node_identifier,
            sum(node_result_store.estimate_execution_peak_bytes(preview_source_reference,is_display_request=True)
                for preview_source_reference in set(published_result_references)),is_preview_execution=True,
        ))
        acquired_result_views: list[tuple[Path | PublishedMatrixFrameRecord, NodePublicationKind, PublishedResultMetadata]] = []
        with node_result_store.state_condition_lock:
            for node_result_reference in published_result_references:
                acquired_result_views.append(
                    resource_lease_stack.enter_context(node_result_store.acquire_published_image(node_result_reference))
                )
        observed_preview_frames = [
            ObservedPreviewFrameRecord(
                node_result_reference,
                acquired_publication_kind,
                acquired_result_metadata,
                resource_lease_stack.enter_context(open_fits_image(acquired_image_source)),
            )
            for node_result_reference, (acquired_image_source, acquired_publication_kind, acquired_result_metadata) in zip(
                published_result_references, acquired_result_views, strict=True
            )
        ]
        rendered_panel_image, preview_panel_metadata = _render_observed_preview(
            observed_preview_frames, preview_comparison_request, resize_worker_count=node_result_store.resize_worker_count
        )
    return encode_preview_png(rendered_panel_image), preview_panel_metadata


def encode_preview_png(rendered_image_pixels: NDArray[numpy.uint16] | NDArray[numpy.uint8]) -> bytes:
    """Encode preview pixels as a level-one unfiltered PNG."""
    return imagecodecs.png_encode(rendered_image_pixels, level=1, filter=imagecodecs.PNG.FILTER.NONE)


def _render_observed_preview(
    observed_preview_frames: list[ObservedPreviewFrameRecord],
    preview_comparison_request: FullPreviewRequest | ComparisonPreviewRequest,
    *,
    resize_worker_count: int = RUNTIME_DEFAULT_PREVIEW_LIMITS.resize_worker_count,
) -> tuple[NDArray[numpy.uint16] | NDArray[numpy.uint8], list[RenderedPreviewImageRecord]]:
    """Compose panel tiles and metadata for one observed preview request.

    Args:
        observed_preview_frames: Ordered leased frames available for rendering.
        resize_worker_count: Maximum parallel workers for a large overview.
        preview_comparison_request: Full or comparison preview request.

    Returns:
        Composite preview image and ordered panel metadata.
    """
    first_observed_frame = observed_preview_frames[0]
    target_midtone_level = PREVIEW_STRETCH_TARGETS.get(preview_comparison_request.stretch_correction_mode)
    has_shared_curves = preview_comparison_request.stretch_pairing_scope == "shared"
    preview_panel_records: list[_PreviewPanelRecord] = []
    if isinstance(preview_comparison_request, (TiledPreviewRequest, ComparisonPreviewRequest)) and preview_comparison_request.selected_preview_regions:
        if any(
            observed_preview_frame.image_pixel_dimensions != first_observed_frame.image_pixel_dimensions
            or observed_preview_frame.published_result_metadata.output_placement_rect != first_observed_frame.published_result_metadata.output_placement_rect
            for observed_preview_frame in observed_preview_frames
        ):
            raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
        row_offset_pixels = 0
        for preview_region_index, selected_preview_region in enumerate(preview_comparison_request.selected_preview_regions, 1):
            region_pixel_bounds = calculate_crop_rectangle(
                first_observed_frame.image_pixel_dimensions, selected_preview_region.normalized_region_center, selected_preview_region.region_size_pixels
            )
            region_pixel_dimensions = region_pixel_bounds[2:]
            if isinstance(preview_comparison_request, ComparisonPreviewRequest) and preview_comparison_request.pixel_scale_mode == "matched":
                region_pixel_dimensions = compute_fitted_pixel_size(region_pixel_dimensions, preview_comparison_request.preview_maximum_edge_pixels)
            for panel_column_index, observed_preview_frame in enumerate(observed_preview_frames):
                preview_panel_role = ("before", "after")[panel_column_index] if len(observed_preview_frames) == 2 else "region"
                preview_panel_records.append(_PreviewPanelRecord(
                    observed_preview_frame, region_pixel_bounds, region_pixel_dimensions, f"{preview_panel_role}_{preview_region_index}",
                    (panel_column_index * region_pixel_dimensions[0], row_offset_pixels)
                ))
            row_offset_pixels += region_pixel_dimensions[1]
    elif isinstance(preview_comparison_request, ComparisonPreviewRequest):
        second_observed_frame = observed_preview_frames[1]
        if preview_comparison_request.pixel_scale_mode == "matched":
            if (
                first_observed_frame.image_pixel_dimensions != second_observed_frame.image_pixel_dimensions
                or first_observed_frame.published_result_metadata.output_placement_rect
                != second_observed_frame.published_result_metadata.output_placement_rect
            ):
                raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
            left_crop_rectangle = right_crop_rectangle = calculate_crop_rectangle(
                first_observed_frame.image_pixel_dimensions,
                preview_comparison_request.normalized_region_center,
                preview_comparison_request.region_size_pixels,
            )
            fitted_pixel_dimensions = compute_fitted_pixel_size(
                left_crop_rectangle[2:],
                preview_comparison_request.preview_maximum_edge_pixels,
            )
            comparison_panel_sizes = fitted_pixel_dimensions, fitted_pixel_dimensions
        else:
            left_crop_rectangle, right_crop_rectangle = (
                calculate_crop_rectangle(
                    observed_preview_frame.image_pixel_dimensions,
                    preview_comparison_request.normalized_region_center,
                    preview_comparison_request.region_size_pixels,
                )
                for observed_preview_frame in observed_preview_frames
            )
            comparison_panel_sizes = (
                left_crop_rectangle[2:],
                right_crop_rectangle[2:],
            )
        preview_panel_records = [
            _PreviewPanelRecord(first_observed_frame, left_crop_rectangle, comparison_panel_sizes[0], "before", (0, 0)),
            _PreviewPanelRecord(
                second_observed_frame,
                right_crop_rectangle,
                comparison_panel_sizes[1],
                "after",
                (comparison_panel_sizes[0][0], 0),
            ),
        ]
    elif isinstance(preview_comparison_request, TiledPreviewRequest):
        grid_panel_labels = (
            ("top_left", "top", "top_right"),
            ("left", "center", "right"),
            ("bottom_left", "bottom", "bottom_right"),
        )
        normalized_grid_positions = (0.0, 0.5, 1.0)
        grid_column_count = len(normalized_grid_positions)
        has_overview_panel = preview_comparison_request.inspection_grid_layout == "corners_center"
        selected_grid_indices = (0, 2, 4, 6, 8) if has_overview_panel else range(grid_column_count**2)
        inspection_tile_size_pixels = [preview_comparison_request.inspection_tile_edge_pixels] * 2
        for panel_ordinal_index, grid_point_index in enumerate(selected_grid_indices):
            source_grid_row, source_grid_column = divmod(grid_point_index, grid_column_count)
            panel_grid_row, panel_grid_column = divmod(panel_ordinal_index, grid_column_count)
            tile_crop_rectangle = calculate_crop_rectangle(
                first_observed_frame.image_pixel_dimensions,
                [normalized_grid_positions[source_grid_column], normalized_grid_positions[source_grid_row]],
                inspection_tile_size_pixels,
            )
            tile_pixel_dimensions = tile_crop_rectangle[2:]
            preview_panel_records.append(
                _PreviewPanelRecord(
                    first_observed_frame,
                    tile_crop_rectangle,
                    tile_pixel_dimensions,
                    grid_panel_labels[source_grid_row][source_grid_column],
                    (panel_grid_column * tile_pixel_dimensions[0], panel_grid_row * tile_pixel_dimensions[1]),
                )
            )
        if has_overview_panel:
            overview_crop_rectangle = (0, 0, *first_observed_frame.image_pixel_dimensions)
            overview_pixel_dimensions = compute_fitted_pixel_size(
                first_observed_frame.image_pixel_dimensions,
                preview_comparison_request.inspection_tile_edge_pixels,
            )
            preview_panel_records.append(
                _PreviewPanelRecord(
                    first_observed_frame,
                    overview_crop_rectangle,
                    overview_pixel_dimensions,
                    "overview",
                    (
                        2 * preview_panel_records[0].target_pixel_dimensions[0],
                        preview_panel_records[0].target_pixel_dimensions[1],
                    ),
                )
            )
    elif isinstance(preview_comparison_request, CroppedPreviewRequest):
        preview_crop_rectangle = calculate_crop_rectangle(
            first_observed_frame.image_pixel_dimensions,
            preview_comparison_request.normalized_region_center,
            preview_comparison_request.region_size_pixels,
        )
        crop_pixel_dimensions = (
            compute_fitted_pixel_size(
                preview_crop_rectangle[2:],
                preview_comparison_request.preview_maximum_edge_pixels,
            )
            if preview_comparison_request.pixel_scale_mode == "matched"
            else preview_crop_rectangle[2:]
        )
        preview_panel_records = [_PreviewPanelRecord(first_observed_frame, preview_crop_rectangle, crop_pixel_dimensions, "image", (0, 0))]
    else:
        full_pixel_dimensions = compute_fitted_pixel_size(
            first_observed_frame.image_pixel_dimensions,
            preview_comparison_request.preview_maximum_edge_pixels,
        )
        preview_panel_records = [
            _PreviewPanelRecord(
                first_observed_frame,
                (0, 0, *first_observed_frame.image_pixel_dimensions),
                full_pixel_dimensions,
                "image",
                (0, 0),
            )
        ]

    # Sharing a curve across frames must not replace each frame's own physical sample scale.
    display_inputs_by_frame_id: dict[int, tuple[PixelArrayAlias, FitsSampleScaleProcessor, tuple[ChannelStretchParameters, ...]]] = {}
    shared_channel_curves: tuple[ChannelStretchParameters, ...] | None = None
    if has_shared_curves and target_midtone_level is not None:
        first_display_scale = first_observed_frame.resolve_display_sample_scale()
        first_pixel_planes = _read_pixel_planes(first_observed_frame.opened_preview_image)
        shared_channel_curves = _resolve_channel_curves(
            first_observed_frame.opened_preview_image,
            first_display_scale,
            preview_comparison_request.is_display_pair_linked,
            target_midtone_level,
            source_pixel_planes=first_pixel_planes,
        )
        display_inputs_by_frame_id[id(first_observed_frame)] = first_pixel_planes, first_display_scale, shared_channel_curves
    observed_channel_counts = {
        _resolve_image_channel_count(_read_image_shape(observed_preview_frame.opened_preview_image))
        for observed_preview_frame in observed_preview_frames
    }
    if shared_channel_curves and not preview_comparison_request.is_display_pair_linked and len(observed_channel_counts) > 1:
        raise ValueError("PREVIEW_CHANNEL_MISMATCH")
    has_rgb_channels = 3 in observed_channel_counts
    canvas_width_pixels = max(
        preview_panel_record.panel_offset_pixels[0] + preview_panel_record.target_pixel_dimensions[0]
        for preview_panel_record in preview_panel_records
    )
    canvas_height_pixels = max(
        preview_panel_record.panel_offset_pixels[1] + preview_panel_record.target_pixel_dimensions[1]
        for preview_panel_record in preview_panel_records
    )
    is_matrix_output = isinstance(first_observed_frame.opened_preview_image, PublishedMatrixFrameRecord)
    rendered_panel_image = numpy.zeros(
        (canvas_height_pixels, canvas_width_pixels, 3) if has_rgb_channels else (canvas_height_pixels, canvas_width_pixels),
        dtype=numpy.uint8 if is_matrix_output else numpy.uint16,
    )
    preview_image_metadata: list[RenderedPreviewImageRecord] = []
    for (
        observed_preview_frame,
        panel_crop_rectangle,
        panel_pixel_dimensions,
        panel_display_label,
        panel_offset_pixels,
    ) in preview_panel_records:
        observed_frame_id = id(observed_preview_frame)
        prepared_display_inputs = display_inputs_by_frame_id.get(observed_frame_id)
        if prepared_display_inputs is None:
            source_pixel_planes = _read_pixel_planes(observed_preview_frame.opened_preview_image)
            display_sample_scale = observed_preview_frame.resolve_display_sample_scale()
            computed_channel_curves = shared_channel_curves or _resolve_channel_curves(
                observed_preview_frame.opened_preview_image,
                display_sample_scale,
                preview_comparison_request.is_display_pair_linked,
                target_midtone_level,
                source_pixel_planes=source_pixel_planes,
            )
            display_inputs_by_frame_id[observed_frame_id] = source_pixel_planes, display_sample_scale, computed_channel_curves
        else:
            source_pixel_planes, display_sample_scale, computed_channel_curves = prepared_display_inputs
        source_pixel_dimensions = observed_preview_frame.image_pixel_dimensions
        if is_matrix_output and isinstance(observed_preview_frame.opened_preview_image, PublishedMatrixFrameRecord):
            matrix_crop_dimensions = panel_crop_rectangle[2:]
            matrix_viewport_bounds = None if matrix_crop_dimensions == source_pixel_dimensions else list(panel_crop_rectangle)
            rendered_preview_panel = _render_matrix_display_view(
                observed_preview_frame.opened_preview_image,
                source_pixel_planes,
                computed_channel_curves,
                display_sample_scale,
                matrix_viewport_bounds,
                0,
            )
            if panel_pixel_dimensions != matrix_crop_dimensions:
                rendered_preview_panel = _render_box_overview(
                    rendered_preview_panel, *panel_pixel_dimensions, resize_worker_count=resize_worker_count
                )
        else:
            is_top_down_display = observed_preview_frame.is_top_down_display
            crop_left_pixels, storage_top_pixels, crop_width_pixels, crop_height_pixels = translate_display_rectangle(
                panel_crop_rectangle, source_pixel_dimensions[1], is_top_down=is_top_down_display
            )
            cropped_pixel_planes = source_pixel_planes[
                :,
                storage_top_pixels : storage_top_pixels + crop_height_pixels,
                crop_left_pixels : crop_left_pixels + crop_width_pixels,
            ]
            rendered_preview_panel = render_preview_panel(
                cropped_pixel_planes,
                computed_channel_curves,
                is_top_down_display,
                display_sample_scale,
                panel_pixel_dimensions,
                is_byte_output=is_matrix_output,
            )
        panel_left_pixels, panel_top_pixels = panel_offset_pixels
        rendered_panel_image[
            panel_top_pixels : panel_top_pixels + panel_pixel_dimensions[1],
            panel_left_pixels : panel_left_pixels + panel_pixel_dimensions[0],
        ] = rendered_preview_panel[..., None] if has_rgb_channels and rendered_preview_panel.ndim == 2 else rendered_preview_panel
        observed_node_reference = observed_preview_frame.node_result_reference
        port_stem_text, sequence_separator_text, frame_index_text = observed_node_reference.output_port_identifier.rpartition(".")
        preview_image_metadata.append(
            RenderedPreviewImageRecord(
                canvas_node_identifier=int(observed_node_reference.canvas_node_identifier),
                output_port_name=port_stem_text if sequence_separator_text else observed_node_reference.output_port_identifier,
                output_frame_index=int(frame_index_text) if sequence_separator_text else 0,
                result_generation_identifier=observed_node_reference.result_publication_generation,
                image_publication_kind=observed_preview_frame.cached_publication_kind,
                original_pixel_dimensions=source_pixel_dimensions,
                source_pixel_dimensions=source_pixel_dimensions,
                render_region_bounds=panel_crop_rectangle,
                rendered_image_dimensions=panel_pixel_dimensions,
                comparison_panel_name=panel_display_label,
                rendered_image_position=panel_offset_pixels,
            )
        )
    return rendered_panel_image, preview_image_metadata
