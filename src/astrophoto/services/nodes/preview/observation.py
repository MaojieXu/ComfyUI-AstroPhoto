"""Render display-only views of already published FITS results."""

from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

import imagecodecs
import numpy
from numpy.typing import NDArray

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
from .display import (
    PREVIEW_STRETCH_TARGETS,
    _read_fits_header,
    _read_image_shape,
    _read_pixel_planes,
    _render_box_overview,
    _render_matrix_display_view,
    _resolve_channel_curves,
    _resolve_display_sample_scale,
)
from .frames import (
    FitsImageHduAlias,
    PublishedMatrixFrameRecord,
    open_fits_image,
    resolve_default_display_bounds,
)
from .stretch import ChannelStretchParameters, render_preview_panel

type ImagePixelPair = tuple[int, int]
type PixelRectangleFields = tuple[int, int, int, int]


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
) -> PixelRectangleFields:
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
    opened_fits_image_hdu: FitsImageHduAlias

    @property
    def image_pixel_dimensions(self) -> ImagePixelPair:
        """Return the source image width and height in pixels."""
        opened_image_shape = _read_image_shape(self.opened_fits_image_hdu)
        return opened_image_shape[-1], opened_image_shape[-2]

    @property
    def is_top_down_display(self) -> bool:
        """Return whether the opened image stores rows in top-down order."""
        return (
            isinstance(self.opened_fits_image_hdu, PublishedMatrixFrameRecord)
            or str(_read_fits_header(self.opened_fits_image_hdu).get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        )

    def resolve_display_value_bounds(self) -> tuple[float, float]:
        """Resolve explicit metadata bounds or the FITS header default."""
        return self.published_result_metadata.display_value_bounds or resolve_default_display_bounds(
            _read_fits_header(self.opened_fits_image_hdu)
        )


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
        rendered_panel_image, preview_panel_metadata = _render_observed_preview(observed_preview_frames, preview_comparison_request)
    return encode_preview_png(rendered_panel_image), preview_panel_metadata


def encode_preview_png(rendered_image_pixels: NDArray[numpy.uint16] | NDArray[numpy.uint8]) -> bytes:
    """Encode preview pixels as a level-one unfiltered PNG."""
    return imagecodecs.png_encode(rendered_image_pixels, level=1, filter=imagecodecs.PNG.FILTER.NONE)


def _render_observed_preview(
    observed_preview_frames: list[ObservedPreviewFrameRecord],
    preview_comparison_request: FullPreviewRequest | ComparisonPreviewRequest,
) -> tuple[NDArray[numpy.uint16] | NDArray[numpy.uint8], list[RenderedPreviewImageRecord]]:
    """Compose panel tiles and metadata for one observed preview request.

    Args:
        observed_preview_frames: Ordered leased frames available for rendering.
        preview_comparison_request: Full or comparison preview request.

    Returns:
        Composite preview image and ordered panel metadata.
    """
    first_observed_frame = observed_preview_frames[0]
    target_midtone_level = PREVIEW_STRETCH_TARGETS.get(preview_comparison_request.stretch_correction_mode)
    has_shared_curves = preview_comparison_request.stretch_pairing_scope == "shared"
    requested_scale_mode = (
        preview_comparison_request.pixel_scale_mode
        if isinstance(preview_comparison_request, (ComparisonPreviewRequest, CroppedPreviewRequest))
        else None
    )
    # Each region carries its origin in display-oriented cache coordinates.
    preview_panel_specifications: list[tuple[ObservedPreviewFrameRecord, PixelRectangleFields, ImagePixelPair, str, ImagePixelPair]] = []
    if isinstance(preview_comparison_request, ComparisonPreviewRequest):
        second_observed_frame = observed_preview_frames[1]
        if requested_scale_mode == "matched":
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
            panel_pixel_dimensions = fitted_pixel_dimensions, fitted_pixel_dimensions
        else:
            left_crop_rectangle, right_crop_rectangle = (
                calculate_crop_rectangle(
                    observed_preview_frame.image_pixel_dimensions,
                    preview_comparison_request.normalized_region_center,
                    preview_comparison_request.region_size_pixels,
                )
                for observed_preview_frame in observed_preview_frames
            )
            panel_pixel_dimensions = (
                left_crop_rectangle[2:],
                right_crop_rectangle[2:],
            )
        preview_panel_specifications = [
            (first_observed_frame, left_crop_rectangle, panel_pixel_dimensions[0], "before", (0, 0)),
            (
                second_observed_frame,
                right_crop_rectangle,
                panel_pixel_dimensions[1],
                "after",
                (panel_pixel_dimensions[0][0], 0),
            ),
        ]
    elif isinstance(preview_comparison_request, TiledPreviewRequest):
        corner_relative_points = [
            (horizontal_normalized_value, vertical_normalized_value)
            for vertical_normalized_value in (0.0, 0.5, 1.0)
            for horizontal_normalized_value in (0.0, 0.5, 1.0)
        ]
        corner_panel_labels = [
            "top_left",
            "top",
            "top_right",
            "left",
            "center",
            "right",
            "bottom_left",
            "bottom",
            "bottom_right",
        ]
        selected_point_indexes = (
            (0, 2, 4, 6, 8) if preview_comparison_request.inspection_grid_layout == "corners_center" else range(9)
        )
        for panel_ordinal_index, corner_point_index in enumerate(selected_point_indexes):
            tile_crop_rectangle = calculate_crop_rectangle(
                first_observed_frame.image_pixel_dimensions,
                list(corner_relative_points[corner_point_index]),
                [preview_comparison_request.inspection_tile_edge_pixels] * 2,
            )
            tile_pixel_dimensions = tile_crop_rectangle[2:]
            preview_panel_specifications.append(
                (
                    first_observed_frame,
                    tile_crop_rectangle,
                    tile_pixel_dimensions,
                    corner_panel_labels[corner_point_index],
                    (
                        panel_ordinal_index % 3 * tile_pixel_dimensions[0],
                        panel_ordinal_index // 3 * tile_pixel_dimensions[1],
                    ),
                )
            )
        if preview_comparison_request.inspection_grid_layout == "corners_center":
            overview_crop_rectangle = (0, 0, *first_observed_frame.image_pixel_dimensions)
            overview_pixel_dimensions = compute_fitted_pixel_size(
                first_observed_frame.image_pixel_dimensions,
                preview_comparison_request.inspection_tile_edge_pixels,
            )
            preview_panel_specifications.append(
                (
                    first_observed_frame,
                    overview_crop_rectangle,
                    overview_pixel_dimensions,
                    "overview",
                    (
                        2 * preview_panel_specifications[0][2][0],
                        preview_panel_specifications[0][2][1],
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
            if requested_scale_mode == "matched"
            else preview_crop_rectangle[2:]
        )
        preview_panel_specifications = [(first_observed_frame, preview_crop_rectangle, crop_pixel_dimensions, "image", (0, 0))]
    else:
        full_pixel_dimensions = compute_fitted_pixel_size(
            first_observed_frame.image_pixel_dimensions,
            preview_comparison_request.preview_maximum_edge_pixels,
        )
        preview_panel_specifications = [
            (
                first_observed_frame,
                (0, 0, *first_observed_frame.image_pixel_dimensions),
                full_pixel_dimensions,
                "image",
                (0, 0),
            )
        ]

    shared_channel_curves: tuple[ChannelStretchParameters, ...] | None = None
    if has_shared_curves and target_midtone_level is not None:
        shared_channel_curves = _resolve_channel_curves(
            first_observed_frame.opened_fits_image_hdu,
            _resolve_display_sample_scale(
                _read_fits_header(first_observed_frame.opened_fits_image_hdu),
                first_observed_frame.resolve_display_value_bounds(),
            ),
            preview_comparison_request.is_display_pair_linked,
            target_midtone_level,
        )
        if not preview_comparison_request.is_display_pair_linked and any(
            len(_read_image_shape(observed_preview_frame.opened_fits_image_hdu))
            != len(_read_image_shape(first_observed_frame.opened_fits_image_hdu))
            for observed_preview_frame in observed_preview_frames
        ):
            raise ValueError("PREVIEW_CHANNEL_MISMATCH")
    has_rgb_channels = any(
        len(_read_image_shape(observed_preview_frame.opened_fits_image_hdu)) == 3 for observed_preview_frame in observed_preview_frames
    )
    canvas_width_pixels = max(
        panel_offset_position[0] + panel_pixel_dimensions[0]
        for _, _, panel_pixel_dimensions, _, panel_offset_position in preview_panel_specifications
    )
    canvas_height_pixels = max(
        panel_offset_position[1] + panel_pixel_dimensions[1]
        for _, _, panel_pixel_dimensions, _, panel_offset_position in preview_panel_specifications
    )
    is_matrix_output = isinstance(first_observed_frame.opened_fits_image_hdu, PublishedMatrixFrameRecord)
    rendered_panel_image = numpy.zeros(
        (canvas_height_pixels, canvas_width_pixels, 3) if has_rgb_channels else (canvas_height_pixels, canvas_width_pixels),
        dtype=numpy.uint8 if is_matrix_output else numpy.uint16,
    )
    preview_image_metadata: list[RenderedPreviewImageRecord] = []
    local_channel_curves_by_frame_id: dict[int, tuple[ChannelStretchParameters, ...]] = {}
    for (
        observed_preview_frame,
        panel_crop_rectangle,
        panel_pixel_dimensions,
        panel_display_label,
        panel_offset_position,
    ) in preview_panel_specifications:
        (
            crop_left_pixels,
            crop_top_pixels,
            crop_width_pixels,
            crop_height_pixels,
        ) = panel_crop_rectangle
        oriented_top_pixels = (
            crop_top_pixels
            if observed_preview_frame.is_top_down_display
            else observed_preview_frame.image_pixel_dimensions[1] - crop_top_pixels - crop_height_pixels
        )
        cropped_pixel_planes = _read_pixel_planes(observed_preview_frame.opened_fits_image_hdu)[
            :,
            oriented_top_pixels : oriented_top_pixels + crop_height_pixels,
            crop_left_pixels : crop_left_pixels + crop_width_pixels,
        ]
        sample_scale_value = _resolve_display_sample_scale(
            _read_fits_header(observed_preview_frame.opened_fits_image_hdu),
            observed_preview_frame.resolve_display_value_bounds(),
        )
        if not shared_channel_curves and id(observed_preview_frame) not in local_channel_curves_by_frame_id:
            local_channel_curves_by_frame_id[id(observed_preview_frame)] = _resolve_channel_curves(
                observed_preview_frame.opened_fits_image_hdu,
                sample_scale_value,
                preview_comparison_request.is_display_pair_linked,
                target_midtone_level,
            )
        computed_channel_curves = shared_channel_curves or local_channel_curves_by_frame_id[id(observed_preview_frame)]
        if is_matrix_output and isinstance(observed_preview_frame.opened_fits_image_hdu, PublishedMatrixFrameRecord):
            matrix_viewport_bounds = (
                None
                if (crop_width_pixels, crop_height_pixels) == observed_preview_frame.image_pixel_dimensions
                else list(panel_crop_rectangle)
            )
            rendered_preview_panel = _render_matrix_display_view(
                observed_preview_frame.opened_fits_image_hdu,
                _read_pixel_planes(observed_preview_frame.opened_fits_image_hdu),
                computed_channel_curves,
                sample_scale_value,
                matrix_viewport_bounds,
                0,
            )
            if panel_pixel_dimensions != (crop_width_pixels, crop_height_pixels):
                rendered_preview_panel = _render_box_overview(rendered_preview_panel, *panel_pixel_dimensions)
        else:
            rendered_preview_panel = render_preview_panel(
                cropped_pixel_planes,
                computed_channel_curves,
                observed_preview_frame.is_top_down_display,
                sample_scale_value,
                panel_pixel_dimensions,
                is_byte_output=is_matrix_output,
            )
        panel_left_pixels, panel_top_pixels = panel_offset_position
        rendered_panel_image[
            panel_top_pixels : panel_top_pixels + panel_pixel_dimensions[1],
            panel_left_pixels : panel_left_pixels + panel_pixel_dimensions[0],
        ] = rendered_preview_panel[..., None] if has_rgb_channels and rendered_preview_panel.ndim == 2 else rendered_preview_panel
        port_stem_text, sequence_separator_text, frame_index_text = (
            observed_preview_frame.node_result_reference.output_port_identifier.rpartition(".")
        )
        preview_image_metadata.append(
            RenderedPreviewImageRecord(
                canvas_node_identifier=int(observed_preview_frame.node_result_reference.canvas_node_identifier),
                output_port_name=(
                    port_stem_text
                    if sequence_separator_text
                    else observed_preview_frame.node_result_reference.output_port_identifier
                ),
                output_frame_index=int(frame_index_text) if sequence_separator_text else 0,
                result_generation_identifier=observed_preview_frame.node_result_reference.result_publication_generation,
                image_publication_kind=observed_preview_frame.cached_publication_kind,
                original_pixel_dimensions=observed_preview_frame.image_pixel_dimensions,
                source_pixel_dimensions=observed_preview_frame.image_pixel_dimensions,
                render_region_bounds=panel_crop_rectangle,
                rendered_image_dimensions=panel_pixel_dimensions,
                comparison_panel_name=panel_display_label,
                rendered_image_position=panel_offset_position,
            )
        )
    return rendered_panel_image, preview_image_metadata
