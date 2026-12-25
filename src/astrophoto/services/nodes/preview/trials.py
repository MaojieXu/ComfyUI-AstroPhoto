"""Compare transient IMAGE computations against the exact published input and output."""

from collections.abc import Callable
from math import ceil, sqrt

import numpy
from PIL import Image, ImageDraw, ImageFont

from ....schemas.node_preview import ParameterComparisonRequest
from ...software import SoftwareRegistryService
from ..results import ImageParameterTrialRecord, NodeResultStore, PublishedNodeReference
from .display import (
    PREVIEW_STRETCH_TARGETS,
    _read_fits_header,
    _read_pixel_planes,
    _render_box_overview,
    _resolve_display_sample_scale,
)
from .frames import PublishedMatrixFrameRecord
from .observation import compute_fitted_pixel_size, encode_preview_png
from .search import generate_parameter_candidates
from .stretch import LINEAR_CHANNEL_STRETCH, calculate_channel_statistics, render_preview_panel

type ParameterValueFields = dict[str, float | int | bool]


class InvalidVariantParameterError(ValueError):
    """Reject one invalid or out-of-range parameter variant."""

    def __init__(self, variant_ordinal_index: int, invalid_parameter_identifier: str):
        """Record the rejected variant position and parameter name.

        Args:
            variant_ordinal_index: One-based index of the invalid variant.
            invalid_parameter_identifier: Parameter name that failed validation.
        """
        self.variant_ordinal_index = variant_ordinal_index
        self.invalid_parameter_identifier = invalid_parameter_identifier
        super().__init__("INVALID_PARAMETER")


def _validate_parameter_variants(
    image_trial_record: ImageParameterTrialRecord,
    requested_parameter_changes: list[ParameterValueFields],
) -> list[ParameterValueFields]:
    """Validate variant parameter names, value types, and bounds.

    Args:
        image_trial_record: Current published trial whose parameters form the baseline.
        requested_parameter_changes: Requested partial parameter patches.

    Returns:
        Complete validated parameter maps in requested order.
    """
    registered_parameters_by_identifier = {
        registered_node_parameter.declared_parameter_identifier: registered_node_parameter
        for registered_node_parameter in image_trial_record.node_entry_registration.declared_node_definition.declared_parameter_descriptors
    }
    validated_parameter_variants = []
    for variant_ordinal_index, requested_parameter_patch in enumerate(requested_parameter_changes, 1):
        for requested_parameter_identifier, requested_parameter_value in requested_parameter_patch.items():
            declared_node_parameter = registered_parameters_by_identifier.get(requested_parameter_identifier)
            if declared_node_parameter is None or not (
                type(requested_parameter_value) is type(declared_node_parameter.default_parameter_value)
                or (
                    type(declared_node_parameter.default_parameter_value) is float
                    and type(requested_parameter_value) is int
                )
            ):
                raise InvalidVariantParameterError(variant_ordinal_index, requested_parameter_identifier)
            if (
                declared_node_parameter.minimum_allowed_value is not None
                and requested_parameter_value < declared_node_parameter.minimum_allowed_value
            ) or (
                declared_node_parameter.maximum_allowed_value is not None
                and requested_parameter_value > declared_node_parameter.maximum_allowed_value
            ):
                raise InvalidVariantParameterError(variant_ordinal_index, requested_parameter_identifier)
        validated_parameter_variants.append(image_trial_record.selected_parameter_values | requested_parameter_patch)
    return validated_parameter_variants


def compare_node_parameters(
    node_result_store: NodeResultStore,
    software_control_service: SoftwareRegistryService,
    published_image_reference: PublishedNodeReference,
    preview_comparison_request: ParameterComparisonRequest,
    application_stopping_predicate: Callable[[], bool],
) -> tuple[bytes, dict]:
    """Compute transient parameter variants and render one comparison sheet.

    Args:
        node_result_store: Result store holding the current trial publication.
        software_control_service: Software service controlling the node backend program.
        published_image_reference: Published trial reference being compared.
        preview_comparison_request: Requested variants or visual search choices.
        application_stopping_predicate: Callback returning whether application shutdown was requested.

    Returns:
        Encoded comparison PNG and the public comparison metadata.
    """
    image_trial_record = node_result_store.resolve_image_trial_record(published_image_reference)
    parameter_offset_count = 0
    baseline_parameter_values = image_trial_record.selected_parameter_values
    winning_variant_index = None
    requested_parameter_changes = preview_comparison_request.parameter_variant_changes
    if preview_comparison_request.parameter_search_options is not None:
        if not {"shadowsclip", "targetbg"} <= image_trial_record.selected_parameter_values.keys():
            raise ValueError("PREVIEW_UNSUPPORTED")
        candidate_history_points = generate_parameter_candidates(
            preview_comparison_request.parameter_search_options,
            image_trial_record.selected_parameter_values["shadowsclip"],
            image_trial_record.selected_parameter_values["targetbg"],
        )
        parameter_offset_count = len(candidate_history_points) - 10
        requested_parameter_changes = candidate_history_points[-10:]
        ranking_variant_indexes = (
            preview_comparison_request.parameter_search_options.finalist_candidate_indices
            or preview_comparison_request.parameter_search_options.leader_candidate_indices
        )
        if ranking_variant_indexes:
            winning_variant_index = ranking_variant_indexes[0]
            baseline_parameter_values = _validate_parameter_variants(
                image_trial_record, [candidate_history_points[winning_variant_index - 1]]
            )[0]
    assert requested_parameter_changes is not None
    validated_parameter_variants = _validate_parameter_variants(image_trial_record, requested_parameter_changes)
    image_registered_bundle = image_trial_record.node_entry_registration.software_bundle_definition
    image_backend_callback = (
        image_trial_record.node_entry_registration.declared_node_definition.image_backend_callback
    )
    if image_backend_callback is None or not software_control_service.is_software_enabled(image_registered_bundle):
        raise ValueError("PREVIEW_UNSUPPORTED")
    configured_external_program = software_control_service.get_software_program(image_registered_bundle)
    if configured_external_program is None:
        raise ValueError("PREVIEW_UNSUPPORTED")

    def validate_preview_comparison_state() -> None:
        """Abort when stopping was requested or the trial publication changed."""
        if (
            application_stopping_predicate()
            or node_result_store.resolve_image_trial_record(published_image_reference) is not image_trial_record
        ):
            raise RuntimeError("Preview changed")

    with (
        node_result_store.acquire_published_image(image_trial_record.source_node_reference) as (
            original_matrix_frame,
            _,
            source_published_metadata,
        ),
        node_result_store.acquire_published_image(published_image_reference) as (current_matrix_frame, _, current_published_metadata),
    ):
        if not isinstance(original_matrix_frame, PublishedMatrixFrameRecord) or not isinstance(
            current_matrix_frame, PublishedMatrixFrameRecord
        ):
            raise ValueError("PREVIEW_UNSUPPORTED")
        source_pixel_planes = _read_pixel_planes(original_matrix_frame)
        source_pixel_values = source_pixel_planes.transpose(1, 2, 0)[None]
        source_height_pixels, source_width_pixels = source_pixel_values.shape[1:3]
        panel_pixel_dimensions = compute_fitted_pixel_size(
            (source_width_pixels, source_height_pixels),
            preview_comparison_request.preview_maximum_edge_pixels,
        )
        target_midtone_level = PREVIEW_STRETCH_TARGETS.get(preview_comparison_request.stretch_correction_mode)
        shared_channel_curves = None

        def render_trial_panel(variant_pixel_planes, display_value_bounds) -> Image.Image:
            """Render one transient output panel with the requested preview curve.

            Args:
                variant_pixel_planes: Channel-first floating-point pixels to display.
                display_value_bounds: Optional explicit black and white display values.

            Returns:
                RGB Pillow image for one comparison tile.
            """
            nonlocal shared_channel_curves
            sample_scale_value = _resolve_display_sample_scale(_read_fits_header(original_matrix_frame), display_value_bounds)
            display_channel_stretches = shared_channel_curves or (
                (LINEAR_CHANNEL_STRETCH,)
                if target_midtone_level is None
                else calculate_channel_statistics(
                    variant_pixel_planes,
                    sample_scale_value,
                    preview_comparison_request.is_display_pair_linked,
                    target_midtone_level,
                )
            )
            if preview_comparison_request.stretch_pairing_scope == "shared":
                shared_channel_curves = display_channel_stretches
            rendered_panel_pixels = render_preview_panel(
                variant_pixel_planes,
                display_channel_stretches,
                True,
                sample_scale_value,
                (source_width_pixels, source_height_pixels),
                is_byte_output=True,
            )
            if panel_pixel_dimensions != (source_width_pixels, source_height_pixels):
                rendered_panel_pixels = _render_box_overview(rendered_panel_pixels, *panel_pixel_dimensions)
            return Image.fromarray(rendered_panel_pixels).convert("RGB")

        def compute_variant_preview(
            variant_parameter_values: ParameterValueFields,
        ) -> Image.Image:
            """Run one validated variant after rechecking software and program state.

            Args:
                variant_parameter_values: Complete parameter values for this variant.

            Returns:
                Rendered RGB tile from the transient backend output.
            """
            validate_preview_comparison_state()
            if (
                not software_control_service.is_software_enabled(image_registered_bundle)
                or software_control_service.get_software_program(image_registered_bundle) != configured_external_program
            ):
                raise RuntimeError("Software changed")
            variant_output_pixels = image_backend_callback(
                configured_external_program.executable_file_path,
                source_pixel_values,
                source_key=image_trial_record.source_node_reference,
                cancel=validate_preview_comparison_state,
                **variant_parameter_values,
            )
            if (
                not configured_external_program.is_program_current()
                or variant_output_pixels.shape != source_pixel_values.shape
                or variant_output_pixels.dtype != numpy.float32
            ):
                raise RuntimeError("Program or output changed")
            return render_trial_panel(
                variant_output_pixels[0].transpose(2, 0, 1),
                current_published_metadata.display_value_bounds,
            )

        # Keep only display tiles. A mapped full-size result can be released before the next run.
        displayed_panel_tiles = [render_trial_panel(source_pixel_planes, source_published_metadata.display_value_bounds)]
        # Replay the selected reference from the same upstream pixels, never from the last output.
        displayed_panel_tiles.append(
            compute_variant_preview(baseline_parameter_values)
            if winning_variant_index
            else render_trial_panel(
                _read_pixel_planes(current_matrix_frame),
                current_published_metadata.display_value_bounds,
            )
        )
        rendered_panels_by_parameter_key = {tuple(sorted(baseline_parameter_values.items())): displayed_panel_tiles[1]}
        for variant_parameter_values in validated_parameter_variants:
            variant_parameter_key = tuple(sorted(variant_parameter_values.items()))
            if variant_parameter_key not in rendered_panels_by_parameter_key:
                rendered_panels_by_parameter_key[variant_parameter_key] = compute_variant_preview(variant_parameter_values)
            displayed_panel_tiles.append(rendered_panels_by_parameter_key[variant_parameter_key])
        validate_preview_comparison_state()

    changed_parameter_names = [
        changed_parameter_name
        for changed_parameter_name in image_trial_record.selected_parameter_values
        if any(changed_parameter_name in requested_parameter_patch for requested_parameter_patch in requested_parameter_changes)
    ]
    current_panel_label = f"Current (#{winning_variant_index})" if winning_variant_index else "Current"
    rendered_panel_labels = [
        "Original",
        current_panel_label,
        *(f"#{parameter_offset_count + panel_ordinal_index}" for panel_ordinal_index in range(1, len(validated_parameter_variants) + 1)),
    ]
    panel_column_count = ceil(sqrt(len(displayed_panel_tiles)))
    panel_gap_pixels = 6
    rendered_panel_font = ImageFont.load_default(size=14)
    panel_cell_width_pixels = max(
        panel_pixel_dimensions[0],
        110,
        *(
            ceil(rendered_panel_font.getlength(f"{changed_parameter_name} = {displayed_parameter_values[changed_parameter_name]}")) + 10
            for displayed_parameter_values in [
                baseline_parameter_values,
                *validated_parameter_variants,
            ]
            for changed_parameter_name in changed_parameter_names
        ),
    )
    panel_title_height_pixels = 25 + len(changed_parameter_names) * 17
    panel_stride_pixels = panel_pixel_dimensions[1] + panel_title_height_pixels + panel_gap_pixels
    rendered_comparison_sheet = Image.new(
        "RGB",
        (
            panel_column_count * (panel_cell_width_pixels + panel_gap_pixels) + panel_gap_pixels,
            ceil(len(displayed_panel_tiles) / panel_column_count) * panel_stride_pixels + panel_gap_pixels,
        ),
        "#10151c",
    )
    sheet_draw_context = ImageDraw.Draw(rendered_comparison_sheet)
    rendered_panel_metadata = []
    for panel_ordinal_index, (
        rendered_panel_label,
        rendered_panel_tile,
        displayed_parameter_values,
    ) in enumerate(
        zip(
            rendered_panel_labels,
            displayed_panel_tiles,
            [None, baseline_parameter_values, *validated_parameter_variants],
            strict=True,
        )
    ):
        panel_left_pixels = panel_gap_pixels + panel_ordinal_index % panel_column_count * (panel_cell_width_pixels + panel_gap_pixels)
        panel_top_pixels = panel_gap_pixels + panel_ordinal_index // panel_column_count * panel_stride_pixels
        sheet_draw_context.text(
            (panel_left_pixels + 4, panel_top_pixels + 2),
            rendered_panel_label,
            font=rendered_panel_font,
            fill="#76d5ff",
        )
        if displayed_parameter_values:
            for label_row_index, changed_parameter_name in enumerate(changed_parameter_names):
                sheet_draw_context.text(
                    (
                        panel_left_pixels + 4,
                        panel_top_pixels + 22 + 17 * label_row_index,
                    ),
                    f"{changed_parameter_name} = {displayed_parameter_values[changed_parameter_name]}",
                    font=rendered_panel_font,
                    fill="white",
                )
        panel_offset_values = [
            panel_left_pixels + (panel_cell_width_pixels - panel_pixel_dimensions[0]) // 2,
            panel_top_pixels + panel_title_height_pixels,
        ]
        rendered_comparison_sheet.paste(rendered_panel_tile, tuple(panel_offset_values))
        rendered_panel_metadata.append(
            dict(
                label=rendered_panel_label,
                parameters=displayed_parameter_values,
                position=panel_offset_values,
            )
        )
    return encode_preview_png(numpy.asarray(rendered_comparison_sheet)), dict(
        generation=published_image_reference.result_publication_generation,
        source_generation=image_trial_record.source_node_reference.result_publication_generation,
        original_size=[source_width_pixels, source_height_pixels],
        panel_size=list(panel_pixel_dimensions),
        panels=rendered_panel_metadata,
        computations=len(rendered_panels_by_parameter_key) - 1 + int(winning_variant_index is not None),
    )
