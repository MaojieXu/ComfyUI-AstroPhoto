"""Compare transient IMAGE computations against the exact published input and output."""

from collections.abc import Callable
from contextlib import ExitStack, contextmanager, nullcontext
from math import ceil, sqrt
from pathlib import Path

import numpy
from PIL import Image, ImageDraw, ImageFont

from ....nodes import NodeExecutionContext
from ....schemas.node_preview import SEARCH_ROUND_CANDIDATE_COUNT, ParameterComparisonRequest
from ....storage.nodes.matrices import NODE_IMAGE_SUFFIX
from ...software import SoftwareRegistryService
from ..results import ImageParameterTrialRecord, NodeResultStore, PublishedNodeReference
from ..working_fits import FitsSampleScaleProcessor
from .display import (
    PREVIEW_STRETCH_TARGETS,
    _read_fits_header,
    _read_pixel_planes,
    _render_box_overview,
    _resolve_display_sample_scale,
)
from .frames import PublishedMatrixFrameRecord, open_working_image_pixels
from .observation import calculate_crop_rectangle, compute_fitted_pixel_size, encode_preview_png
from .search import generate_parameter_candidates
from .stretch import LINEAR_CHANNEL_STRETCH, ChannelStretchParameters, PixelArrayAlias, calculate_channel_statistics, render_preview_panel

type ParameterValueFields = dict[str, float | int | bool]

_PANEL_GAP_PIXELS = 6
_PANEL_FONT_PIXELS = 14
_PANEL_MIN_WIDTH_PIXELS = 110
_PANEL_LABEL_PADDING_PIXELS = 10
_PANEL_TITLE_HEIGHT_PIXELS = 25
_PARAMETER_LINE_HEIGHT_PIXELS = 17
_PANEL_TEXT_LEFT_PIXELS = 4
_TITLE_TOP_OFFSET_PIXELS = 2
_PARAMETERS_TOP_OFFSET_PIXELS = 22


def _measure_region_channels(region_pixel_planes: PixelArrayAlias, display_value_bounds: tuple[float, float]) -> list[dict]:
    """Measure normalized samples before stretch, independently by channel.

    Args:
        region_pixel_planes: Bounded channel-first observation region.
        display_value_bounds: Inclusive low and high thresholds.
    """
    channel_measurement_records = []
    for channel_pixel_values in region_pixel_planes:
        valid_pixel_samples = channel_pixel_values[numpy.isfinite(channel_pixel_values)]
        median_sample_value = float(numpy.median(valid_pixel_samples)) if valid_pixel_samples.size else None
        channel_measurement_records.append({
            "valid": int(valid_pixel_samples.size), "invalid": int(channel_pixel_values.size - valid_pixel_samples.size),
            "median": median_sample_value,
            "mad": float(numpy.median(numpy.abs(valid_pixel_samples - median_sample_value))) if median_sample_value is not None else None,
            "thresholds": list(display_value_bounds),
            "low_fraction": float(numpy.mean(valid_pixel_samples <= display_value_bounds[0])) if valid_pixel_samples.size else None,
            "high_fraction": float(numpy.mean(valid_pixel_samples >= display_value_bounds[1])) if valid_pixel_samples.size else None,
        })
    return channel_measurement_records


class InvalidVariantParameterError(ValueError):
    """Reject one invalid or out-of-range parameter variant."""

    def __init__(self, variant_ordinal_index: int, invalid_parameter_identifier: str) -> None:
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
    ranked_baseline_patch: ParameterValueFields | None,
) -> tuple[ParameterValueFields, list[ParameterValueFields]]:
    """Validate variant parameter names, value types, and bounds.

    Args:
        image_trial_record: Current published trial whose parameters form the baseline.
        requested_parameter_changes: Requested partial parameter patches.
        ranked_baseline_patch: Previous winner to validate before this round, if any.

    Returns:
        Comparison baseline and complete parameter maps in requested order.
    """
    registered_parameters_by_identifier = {
        registered_node_parameter.declared_parameter_identifier: registered_node_parameter
        for registered_node_parameter in image_trial_record.node_entry_registration.declared_node_definition.declared_parameter_descriptors
    }

    def validate_parameter_patch(requested_parameter_patch: ParameterValueFields, variant_ordinal_index: int) -> ParameterValueFields:
        """Apply a valid patch to the original values, never to a previous winner.

        Args:
            requested_parameter_patch: Candidate changes relative to the published parameters.
            variant_ordinal_index: One-based position within the selection being validated.
        """
        normalized_parameter_values = image_trial_record.selected_parameter_values.copy()
        for requested_parameter_identifier, requested_parameter_value in requested_parameter_patch.items():
            declared_node_parameter = registered_parameters_by_identifier.get(requested_parameter_identifier)
            if declared_node_parameter is None:
                raise InvalidVariantParameterError(variant_ordinal_index, requested_parameter_identifier)
            try:
                normalized_parameter_values[requested_parameter_identifier] = declared_node_parameter.resolve_frame_value(requested_parameter_value)
            except ValueError as parameter_validation_error:
                raise InvalidVariantParameterError(variant_ordinal_index, requested_parameter_identifier) from parameter_validation_error
        return normalized_parameter_values

    baseline_parameter_values = (
        image_trial_record.selected_parameter_values
        if ranked_baseline_patch is None
        else validate_parameter_patch(ranked_baseline_patch, 1)
    )
    return baseline_parameter_values, [
        validate_parameter_patch(requested_parameter_patch, variant_ordinal_index)
        for variant_ordinal_index, requested_parameter_patch in enumerate(requested_parameter_changes, 1)
    ]


@contextmanager
def _open_frame_variant(
    node_result_store: NodeResultStore,
    published_image_reference: PublishedNodeReference,
    image_trial_record: ImageParameterTrialRecord,
    frame_paths_by_port: dict[str, Path],
    input_pixels_by_path: dict[Path, numpy.ndarray],
    variant_parameter_values: ParameterValueFields,
    execution_checkpoint_callback: Callable[[], None],
    trial_pixel_bounds: tuple[int, int, int, int] | None = None,
):
    """Lease a transient adapter result, including adapters writing NPY directly.

    Args:
        node_result_store: Cache holding the leased result.
        published_image_reference: Baseline frame on the bound cache volume.
        image_trial_record: Recipe retained by the selected frame.
        frame_paths_by_port: Leased input bindings.
        input_pixels_by_path: Borrowed HWC samples.
        trial_pixel_bounds: Optional expanded input rectangle in source pixels.
        variant_parameter_values: Complete validated control values.
        execution_checkpoint_callback: Cancellation and freshness check.

    Yields:
        One BHWC result valid only while rendering.
    """
    registered_node_entry = image_trial_record.node_entry_registration
    declared_node_definition = registered_node_entry.declared_node_definition
    external_program_definition = registered_node_entry.software_bundle_definition.external_program_definition
    configured_external_program = image_trial_record.source_program_snapshot
    frame_execution_callback = declared_node_definition.execution_backend_callback
    if not external_program_definition or not configured_external_program or not frame_execution_callback:
        raise ValueError("PREVIEW_UNSUPPORTED")
    declared_input_ports = declared_node_definition.declared_input_ports
    (target_image_port,) = declared_node_definition.declared_output_ports
    frame_execution_environment = external_program_definition.program_creation_callback(configured_external_program.executable_file_path)
    frame_output_arrays: list[numpy.ndarray] = []
    source_height_pixels, source_width_pixels = next(iter(input_pixels_by_path.values())).shape[:2]
    if trial_pixel_bounds:
        crop_left_pixels, crop_top_pixels, source_width_pixels, source_height_pixels = trial_pixel_bounds
    output_channel_count, exchange_storage_bytes = frame_execution_environment.estimate_frame_storage(
        [(source_width_pixels, source_height_pixels, input_pixels_by_path[input_frame_path].shape[-1], False)
         for input_frame_path in frame_paths_by_port.values()]
    )
    exchange_storage_bytes += source_width_pixels * source_height_pixels * output_channel_count * 4 + 512
    if trial_pixel_bounds:
        exchange_storage_bytes += sum(source_width_pixels * source_height_pixels * input_image_pixels.shape[-1] * 4 + 512
                                      for input_image_pixels in input_pixels_by_path.values())
    with node_result_store.open_trial_workspace(published_image_reference, exchange_storage_bytes) as trial_directory_path:
        trial_output_path = trial_directory_path / ("candidate" + NODE_IMAGE_SUFFIX)
        if trial_pixel_bounds:
            cropped_paths_by_source = {}
            for input_frame_index, (input_frame_path, input_image_pixels) in enumerate(input_pixels_by_path.items()):
                cropped_frame_path = trial_directory_path / (f"input-{input_frame_index}" + NODE_IMAGE_SUFFIX)
                numpy.save(cropped_frame_path, input_image_pixels[
                    crop_top_pixels:crop_top_pixels + source_height_pixels, crop_left_pixels:crop_left_pixels + source_width_pixels
                ], allow_pickle=False)
                cropped_paths_by_source[input_frame_path] = cropped_frame_path
            frame_paths_by_port = {
                input_port_name: cropped_paths_by_source[input_frame_path] for input_port_name, input_frame_path in frame_paths_by_port.items()
            }
        with frame_execution_environment.open_image_frame(
            frame_paths_by_port,
            trial_output_path,
            execution_checkpoint_callback,
            (tuple(frame_paths_by_port.values()), tuple(image_trial_record.input_references_by_port.items())),
            lambda input_frame_path: nullcontext(input_pixels_by_path[input_frame_path])
            if input_frame_path in input_pixels_by_path else open_working_image_pixels(input_frame_path),
            lambda _, output_image_pixels: frame_output_arrays.append(output_image_pixels),
        ) as frame_operation_adapter:
            frame_execution_callback(
                NodeExecutionContext(
                    {
                        **{declared_input_port: frame_paths_by_port[declared_input_port.node_port_identifier]
                           for declared_input_port in declared_input_ports if declared_input_port.node_port_identifier in frame_paths_by_port},
                        **{
                            declared_node_parameter: variant_parameter_values[declared_node_parameter.declared_parameter_identifier]
                            for declared_node_parameter in declared_node_definition.declared_parameter_descriptors
                        },
                    },
                    {target_image_port: (trial_output_path,)},
                    frame_operation_adapter,
                    execution_checkpoint_callback,
                )
            )
        if frame_output_arrays:
            (variant_output_pixels,) = frame_output_arrays
            yield variant_output_pixels[None]
        else:
            with open_working_image_pixels(trial_output_path) as mapped_output_pixels:
                yield mapped_output_pixels[None]


def compare_node_parameters(
    node_result_store: NodeResultStore,
    software_control_service: SoftwareRegistryService,
    published_image_reference: PublishedNodeReference,
    preview_comparison_request: ParameterComparisonRequest,
    application_stopping_predicate: Callable[[], bool],
) -> tuple[bytes, dict[str, object]]:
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
    prior_candidate_count = 0
    ranked_baseline_patch = None
    winning_variant_index = None
    requested_parameter_changes = preview_comparison_request.parameter_variant_changes
    parameter_search_options = preview_comparison_request.parameter_search_options
    if parameter_search_options is not None:
        published_parameter_values = image_trial_record.selected_parameter_values
        if not {"shadowsclip", "targetbg"} <= published_parameter_values.keys():
            raise ValueError("PREVIEW_UNSUPPORTED")
        candidate_parameter_history = generate_parameter_candidates(
            parameter_search_options,
            published_parameter_values["shadowsclip"],
            published_parameter_values["targetbg"],
        )
        prior_candidate_count = len(candidate_parameter_history) - SEARCH_ROUND_CANDIDATE_COUNT
        requested_parameter_changes = candidate_parameter_history[prior_candidate_count:]
        ranked_candidate_indices = parameter_search_options.finalist_candidate_indices or parameter_search_options.leader_candidate_indices
        if ranked_candidate_indices:
            winning_variant_index = ranked_candidate_indices[0]
            ranked_baseline_patch = candidate_parameter_history[winning_variant_index - 1]
    assert requested_parameter_changes is not None
    baseline_parameter_values, validated_parameter_variants = _validate_parameter_variants(
        image_trial_record, requested_parameter_changes, ranked_baseline_patch
    )
    registered_software_bundle = image_trial_record.node_entry_registration.software_bundle_definition
    image_backend_callback = image_trial_record.node_entry_registration.declared_node_definition.image_backend_callback
    if not software_control_service.is_software_enabled(registered_software_bundle):
        raise ValueError("PREVIEW_UNSUPPORTED")
    configured_external_program = software_control_service.get_software_program(registered_software_bundle)
    if configured_external_program is None:
        raise ValueError("PREVIEW_UNSUPPORTED")
    if image_trial_record.source_program_snapshot is not None and image_trial_record.source_program_snapshot != configured_external_program:
        raise RuntimeError("Software changed")

    def validate_preview_comparison_state() -> None:
        """Abort when stopping was requested or the trial publication changed."""
        if (
            application_stopping_predicate()
            or node_result_store.resolve_image_trial_record(published_image_reference) is not image_trial_record
        ):
            raise RuntimeError("Preview changed")

    with (
        node_result_store.open_node_computation(
            published_image_reference.target_canvas_identifier,published_image_reference.canvas_node_identifier,
            sum(node_result_store.estimate_execution_peak_bytes(input_frame_reference, is_display_request=False)
                for input_frame_reference in set(image_trial_record.input_references_by_port.values()) | {published_image_reference}),
            is_preview_execution=True,execution_interrupt_callback=validate_preview_comparison_state,
            external_program_definition=registered_software_bundle.external_program_definition,
        ),
        node_result_store.acquire_published_image(image_trial_record.source_node_reference) as (
            original_matrix_frame,
            _,
            source_published_metadata,
        ),
        node_result_store.acquire_published_image(published_image_reference) as (current_matrix_frame, _, current_published_metadata),
        ExitStack() as trial_source_resources,
    ):
        frame_paths_by_port = {}
        input_pixels_by_path = {}
        if image_backend_callback is None:
            if not isinstance(original_matrix_frame, Path) or not isinstance(current_matrix_frame, Path):
                raise ValueError("PREVIEW_UNSUPPORTED")
            leased_paths_by_reference = {image_trial_record.source_node_reference: original_matrix_frame}
            for input_port_name, input_frame_reference in image_trial_record.input_references_by_port.items():
                if input_frame_reference not in leased_paths_by_reference:
                    leased_paths_by_reference[input_frame_reference] = trial_source_resources.enter_context(
                        node_result_store.acquire_published_image(input_frame_reference)
                    )[0]
                input_frame_path = leased_paths_by_reference[input_frame_reference]
                if not isinstance(input_frame_path, Path):
                    raise ValueError("PREVIEW_UNSUPPORTED")
                frame_paths_by_port[input_port_name] = input_frame_path
                if input_frame_path not in input_pixels_by_path:
                    input_pixels_by_path[input_frame_path] = trial_source_resources.enter_context(open_working_image_pixels(input_frame_path))
            original_matrix_frame = PublishedMatrixFrameRecord(input_pixels_by_path[original_matrix_frame])
            current_matrix_frame = PublishedMatrixFrameRecord(trial_source_resources.enter_context(open_working_image_pixels(current_matrix_frame)))
        elif not isinstance(original_matrix_frame, PublishedMatrixFrameRecord) or not isinstance(
            current_matrix_frame, PublishedMatrixFrameRecord
        ):
            raise ValueError("PREVIEW_UNSUPPORTED")
        source_pixel_planes = _read_pixel_planes(original_matrix_frame)
        source_batch_pixels = source_pixel_planes.transpose(1, 2, 0)[None]
        source_height_pixels, source_width_pixels = source_pixel_planes.shape[-2:]
        source_pixel_dimensions = (source_width_pixels, source_height_pixels)
        current_pixel_planes = _read_pixel_planes(current_matrix_frame)
        if current_pixel_planes.shape[-2:] != source_pixel_planes.shape[-2:]:
            raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
        selected_region_bounds = [
            calculate_crop_rectangle(source_pixel_dimensions, selected_preview_region.normalized_region_center, selected_preview_region.region_size_pixels)
            for selected_preview_region in preview_comparison_request.selected_preview_regions or ()
        ]
        overview_pixel_dimensions = compute_fitted_pixel_size(source_pixel_dimensions, preview_comparison_request.preview_maximum_edge_pixels)
        overview_height_pixels = 0 if preview_comparison_request.is_region_only else overview_pixel_dimensions[1]
        panel_pixel_dimensions = (
            max([overview_pixel_dimensions[0] if overview_height_pixels else 0, *(region_pixel_bounds[2] for region_pixel_bounds in selected_region_bounds)]),
            overview_height_pixels + sum(region_pixel_bounds[3] for region_pixel_bounds in selected_region_bounds),
        )
        declared_node_definition = image_trial_record.node_entry_registration.declared_node_definition
        trial_pixel_bounds = None
        trial_execution_policy = "full_frame"
        if preview_comparison_request.is_region_only and frame_paths_by_port and declared_node_definition.trial_execution_policy in (
            "local", "local_with_margin"
        ) and (preview_comparison_request.display_reference_kind or preview_comparison_request.stretch_correction_mode == "none"):
            trial_execution_policy = declared_node_definition.trial_execution_policy
            trial_margin_pixels = declared_node_definition.trial_margin_pixels
            crop_left_pixels = max(0, min(region_pixel_bounds[0] for region_pixel_bounds in selected_region_bounds) - trial_margin_pixels)
            crop_top_pixels = max(0, min(region_pixel_bounds[1] for region_pixel_bounds in selected_region_bounds) - trial_margin_pixels)
            crop_right_pixels = min(source_width_pixels, max(x + region_width_pixels for x, _, region_width_pixels, _ in selected_region_bounds) + trial_margin_pixels)
            crop_bottom_pixels = min(source_height_pixels, max(y + region_height_pixels for _, y, _, region_height_pixels in selected_region_bounds) + trial_margin_pixels)
            trial_pixel_bounds = (crop_left_pixels, crop_top_pixels, crop_right_pixels - crop_left_pixels, crop_bottom_pixels - crop_top_pixels)
        target_midtone_level = PREVIEW_STRETCH_TARGETS.get(preview_comparison_request.stretch_correction_mode)
        shared_channel_curves: tuple[ChannelStretchParameters, ...] | None = None
        source_header_values = _read_fits_header(original_matrix_frame)
        # The leased input and output have at most two ranges. Curves still depend on each panel's pixels.
        display_scales_by_bounds: dict[tuple[float, float] | None, FitsSampleScaleProcessor] = {}

        def render_trial_panel(
            panel_pixel_planes: PixelArrayAlias,
            display_value_bounds: tuple[float, float] | None,
            region_origin_pixels: tuple[int, int] = (0, 0),
            *,
            is_original_source: bool = False,
        ) -> Image.Image:
            """Render a single column while source pixels are still leased.

            Args:
                panel_pixel_planes: Channel-first original samples.
                display_value_bounds: Physical sample range.
                region_origin_pixels: Full-frame origin of local samples.
                is_original_source: Render the original without changing a pinned RGB reference.
            """
            nonlocal shared_channel_curves
            if display_value_bounds not in display_scales_by_bounds:
                display_scales_by_bounds[display_value_bounds] = _resolve_display_sample_scale(source_header_values, display_value_bounds)
            display_sample_scale = display_scales_by_bounds[display_value_bounds]
            has_independent_source = is_original_source and bool(preview_comparison_request.display_reference_kind)
            display_channel_curves = None if has_independent_source else shared_channel_curves
            if not display_channel_curves:
                display_channel_curves = (LINEAR_CHANNEL_STRETCH,) if target_midtone_level is None else calculate_channel_statistics(
                    panel_pixel_planes, display_sample_scale, preview_comparison_request.is_display_pair_linked, target_midtone_level
                )
            if preview_comparison_request.stretch_pairing_scope == "shared" and not has_independent_source:
                shared_channel_curves = display_channel_curves
            rendered_panel_column = Image.new("RGB", panel_pixel_dimensions)
            if overview_height_pixels:
                rendered_overview_pixels = render_preview_panel(
                    panel_pixel_planes, display_channel_curves, True, display_sample_scale, source_pixel_dimensions, is_byte_output=True
                )
                if overview_pixel_dimensions != source_pixel_dimensions:
                    rendered_overview_pixels = _render_box_overview(
                        rendered_overview_pixels, *overview_pixel_dimensions, resize_worker_count=node_result_store.resize_worker_count
                    )
                rendered_panel_column.paste(Image.fromarray(rendered_overview_pixels), (0, 0))
            region_offset_pixels = overview_height_pixels
            region_channel_statistics = []
            for x, y, region_width_pixels, region_height_pixels in selected_region_bounds:
                region_left_pixels, region_top_pixels = x - region_origin_pixels[0], y - region_origin_pixels[1]
                region_pixel_planes = panel_pixel_planes[
                    :, region_top_pixels:region_top_pixels + region_height_pixels, region_left_pixels:region_left_pixels + region_width_pixels
                ]
                rendered_region_pixels = render_preview_panel(
                    region_pixel_planes, display_channel_curves, True, display_sample_scale, (region_width_pixels, region_height_pixels), is_byte_output=True
                )
                rendered_panel_column.paste(Image.fromarray(rendered_region_pixels), (0, region_offset_pixels))
                region_offset_pixels += region_height_pixels
                if preview_comparison_request.should_include_region_statistics:
                    region_channel_statistics.append(_measure_region_channels(region_pixel_planes, display_value_bounds or (0.0, 1.0)))
            rendered_panel_column.info["statistics"] = region_channel_statistics
            return rendered_panel_column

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
                not software_control_service.is_software_enabled(registered_software_bundle)
                or software_control_service.get_software_program(registered_software_bundle) != configured_external_program
            ):
                raise RuntimeError("Software changed")
            with ExitStack() as candidate_resource_stack:
                if frame_paths_by_port:
                    variant_output_pixels = candidate_resource_stack.enter_context(_open_frame_variant(
                        node_result_store, published_image_reference, image_trial_record, frame_paths_by_port, input_pixels_by_path,
                        variant_parameter_values, validate_preview_comparison_state, trial_pixel_bounds,
                    ))
                else:
                    variant_output_pixels = image_backend_callback(
                        configured_external_program.executable_file_path, source_batch_pixels,
                        source_key=image_trial_record.source_node_reference, cancel=validate_preview_comparison_state,
                        **variant_parameter_values,
                    )
                expected_width_pixels, expected_height_pixels = trial_pixel_bounds[2:] if trial_pixel_bounds else source_pixel_dimensions
                if not configured_external_program.is_program_current():
                    raise RuntimeError("Software changed")
                if variant_output_pixels.shape != (
                    1, expected_height_pixels, expected_width_pixels, current_pixel_planes.shape[0]
                ) or variant_output_pixels.dtype != numpy.float32:
                    raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
                return render_trial_panel(
                    variant_output_pixels[0].transpose(2, 0, 1), current_published_metadata.display_value_bounds,
                    trial_pixel_bounds[:2] if trial_pixel_bounds else (0, 0),
                )

        if preview_comparison_request.display_reference_kind:
            current_preview_panel = render_trial_panel(current_pixel_planes, current_published_metadata.display_value_bounds)
        source_preview_panel = render_trial_panel(source_pixel_planes, source_published_metadata.display_value_bounds, is_original_source=True)
        if winning_variant_index:
            current_preview_panel = compute_variant_preview(baseline_parameter_values)
        elif not preview_comparison_request.display_reference_kind:
            current_preview_panel = render_trial_panel(current_pixel_planes, current_published_metadata.display_value_bounds)
        displayed_panel_tiles = [source_preview_panel, current_preview_panel]
        rendered_panels_by_parameter_key = {tuple(sorted(baseline_parameter_values.items())): displayed_panel_tiles[1]}
        for variant_parameter_values in validated_parameter_variants:
            variant_parameter_key = tuple(sorted(variant_parameter_values.items()))
            if variant_parameter_key not in rendered_panels_by_parameter_key:
                try:
                    rendered_panels_by_parameter_key[variant_parameter_key] = compute_variant_preview(variant_parameter_values)
                except (ValueError, RuntimeError) as candidate_trial_error:
                    validate_preview_comparison_state()
                    if str(candidate_trial_error) in ("Software changed", "Program or output changed", "Preview changed"):
                        raise
                    failed_preview_panel = Image.new("RGB", panel_pixel_dimensions)
                    failed_preview_panel.info["error"] = "TRIAL_FAILED"
                    ImageDraw.Draw(failed_preview_panel).text((4, 4), "Trial failed", fill="white")
                    rendered_panels_by_parameter_key[variant_parameter_key] = failed_preview_panel
            displayed_panel_tiles.append(rendered_panels_by_parameter_key[variant_parameter_key])
        validate_preview_comparison_state()

    source_batch_pixels = None
    del source_pixel_planes, original_matrix_frame, current_matrix_frame
    changed_parameter_names = [
        changed_parameter_name
        for changed_parameter_name in image_trial_record.selected_parameter_values
        if any(changed_parameter_name in requested_parameter_patch for requested_parameter_patch in requested_parameter_changes)
    ]
    current_panel_label = f"Current (#{winning_variant_index})" if winning_variant_index else "Current"
    rendered_panel_labels = [
        "Original",
        current_panel_label,
        *(f"#{prior_candidate_count + variant_ordinal_index}" for variant_ordinal_index in range(1, len(validated_parameter_variants) + 1)),
    ]
    panel_column_count = len(displayed_panel_tiles) if selected_region_bounds else ceil(sqrt(len(displayed_panel_tiles)))
    rendered_panel_font = ImageFont.load_default(size=_PANEL_FONT_PIXELS)
    panel_parameter_maps = [None, baseline_parameter_values, *validated_parameter_variants]
    panel_parameter_lines = [
        [f"{parameter_field_name} = {panel_parameter_values[parameter_field_name]}" for parameter_field_name in changed_parameter_names]
        if panel_parameter_values
        else []
        for panel_parameter_values in panel_parameter_maps
    ]
    panel_cell_width_pixels = max(
        panel_pixel_dimensions[0],
        _PANEL_MIN_WIDTH_PIXELS,
        *(
            ceil(rendered_panel_font.getlength(parameter_label_text)) + _PANEL_LABEL_PADDING_PIXELS
            for panel_label_lines in panel_parameter_lines
            for parameter_label_text in panel_label_lines
        ),
    )
    panel_header_height_pixels = _PANEL_TITLE_HEIGHT_PIXELS + len(changed_parameter_names) * _PARAMETER_LINE_HEIGHT_PIXELS
    panel_row_stride_pixels = panel_pixel_dimensions[1] + panel_header_height_pixels + _PANEL_GAP_PIXELS
    panel_column_stride_pixels = panel_cell_width_pixels + _PANEL_GAP_PIXELS
    rendered_comparison_sheet = Image.new(
        "RGB",
        (
            panel_column_count * panel_column_stride_pixels + _PANEL_GAP_PIXELS,
            ceil(len(displayed_panel_tiles) / panel_column_count) * panel_row_stride_pixels + _PANEL_GAP_PIXELS,
        ),
        "#10151c",
    )
    sheet_draw_context = ImageDraw.Draw(rendered_comparison_sheet)
    rendered_panel_metadata = []
    for panel_ordinal_index, (
        rendered_panel_label,
        rendered_panel_tile,
        displayed_parameter_values,
        panel_label_lines,
    ) in enumerate(
        zip(
            rendered_panel_labels,
            displayed_panel_tiles,
            panel_parameter_maps,
            panel_parameter_lines,
            strict=True,
        )
    ):
        panel_left_pixels = _PANEL_GAP_PIXELS + panel_ordinal_index % panel_column_count * panel_column_stride_pixels
        panel_top_pixels = _PANEL_GAP_PIXELS + panel_ordinal_index // panel_column_count * panel_row_stride_pixels
        text_left_pixels = panel_left_pixels + _PANEL_TEXT_LEFT_PIXELS
        sheet_draw_context.text(
            (text_left_pixels, panel_top_pixels + _TITLE_TOP_OFFSET_PIXELS),
            rendered_panel_label,
            font=rendered_panel_font,
            fill="#76d5ff",
        )
        for label_row_index, parameter_label_text in enumerate(panel_label_lines):
            sheet_draw_context.text(
                (text_left_pixels, panel_top_pixels + _PARAMETERS_TOP_OFFSET_PIXELS + _PARAMETER_LINE_HEIGHT_PIXELS * label_row_index),
                parameter_label_text,
                font=rendered_panel_font,
                fill="white",
            )
        tile_position_pixels = [
            panel_left_pixels + (panel_cell_width_pixels - panel_pixel_dimensions[0]) // 2,
            panel_top_pixels + panel_header_height_pixels,
        ]
        rendered_comparison_sheet.paste(rendered_panel_tile, tuple(tile_position_pixels))
        rendered_panel_metadata.append(
            dict(
                label=rendered_panel_label,
                parameters=displayed_parameter_values,
                position=tile_position_pixels,
                **rendered_panel_tile.info,
            )
        )
    return encode_preview_png(numpy.asarray(rendered_comparison_sheet)), dict(
        generation=published_image_reference.result_publication_generation,
        source_generation=image_trial_record.source_node_reference.result_publication_generation,
        inputs={
            input_port_name: dict(
                node_id=int(input_frame_reference.canvas_node_identifier) if input_frame_reference.canvas_node_identifier.isdecimal()
                else input_frame_reference.canvas_node_identifier,
                port=input_frame_reference.output_port_identifier.partition(".")[0],
                frame=int(input_frame_reference.output_port_identifier.partition(".")[2] or 0),
                generation=input_frame_reference.result_publication_generation,
            )
            for input_port_name, input_frame_reference in image_trial_record.input_references_by_port.items()
        },
        omitted_inputs=[
            declared_input_port.node_port_identifier for declared_input_port in declared_node_definition.declared_input_ports
            if declared_input_port.node_port_identifier not in image_trial_record.input_references_by_port
        ] if image_trial_record.frame_input_references else [],
        execution=trial_execution_policy,
        regions=[list(region_pixel_bounds) for region_pixel_bounds in selected_region_bounds],
        overview_height=overview_height_pixels,
        display_reference=preview_comparison_request.display_reference_kind,
        display_bounds=list(current_published_metadata.display_value_bounds or (0.0, 1.0)),
        original_size=list(source_pixel_dimensions),
        panel_size=list(panel_pixel_dimensions),
        panels=rendered_panel_metadata,
        computations=len(rendered_panels_by_parameter_key) - 1 + int(winning_variant_index is not None),
    )
