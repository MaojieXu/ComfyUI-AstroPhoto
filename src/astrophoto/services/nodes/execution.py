"""Execute a single registered operation inside the host's dependency schedule."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.assets.files import load_node_file_members
from ...nodes import (
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodeRegistrationRecord,
    RectangleGeometryValue,
    RectangleSelectorControl,
    RegionGroupSelectorControl,
)
from ...nodes.declarations.ports import resolve_display_range
from ...storage.media.reading import read_managed_file_identity
from ..media.runtime import MediaLibraryService
from ..software import SoftwareProgramSnapshot
from .preview.frames import (
    PreparedWorkingImageRecord,
    convert_fits_working_file,
    inspect_preview_input,
    open_fits_image,
    should_convert_fits_pixels,
)
from .preview.geometry import parse_geometry_selection, validate_rectangle_bounds
from .results import (
    NodePublicationKind,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)


@dataclass(frozen=True)
class ManagedAssetMemberRecord:
    """Identity of one managed asset file member referenced by a node input."""

    managed_asset_identifier: int
    managed_asset_version: int
    managed_file_identifier: int


def resolve_managed_member_paths(
    media_runtime_service: MediaLibraryService,
    asset_member_references: set[ManagedAssetMemberRecord],
) -> dict[ManagedAssetMemberRecord, Path]:
    """Resolve once per unique managed member while preserving caller order.

    Args:
        media_runtime_service: Runtime supplying database sessions and managed paths.
        asset_member_references: Unique managed member identities to resolve.

    Returns:
        Resolved filesystem paths indexed by managed member identity.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_member_rows = load_node_file_members(
            database_read_session,
            {managed_member_record.managed_asset_identifier for managed_member_record in asset_member_references},
            {managed_member_record.managed_file_identifier for managed_member_record in asset_member_references},
        )
        pending_member_paths = {}
        for managed_member_record in asset_member_references:
            matched_member_row = managed_member_rows.get(managed_member_record.managed_file_identifier)
            if not matched_member_row or matched_member_row[0].media_asset_id != managed_member_record.managed_asset_identifier:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            database_asset_record, managed_file_record = matched_member_row
            if database_asset_record.asset_row_version != managed_member_record.managed_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if database_asset_record.asset_media_type == "video" or managed_file_record.is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            pending_member_paths[managed_member_record] = (
                media_runtime_service.managed_media_paths.build_asset_relative_key(
                    database_asset_record.asset_media_type,
                    database_asset_record.media_asset_name,
                    managed_file_record.managed_file_stored_filename,
                ),
                managed_file_record.managed_file_registered_fingerprint,
            )
    resolved_member_paths = {}
    for managed_member_record, (
        relative_storage_key,
        expected_file_fingerprint,
    ) in pending_member_paths.items():
        try:
            if (
                read_managed_file_identity(media_runtime_service.managed_media_paths, relative_storage_key).encode_file_identity()
                != expected_file_fingerprint
            ):
                raise ValueError("Changed member")
            resolved_member_paths[managed_member_record] = media_runtime_service.managed_media_paths.resolve_managed_file_path(
                relative_storage_key
            )
        except (OSError, ValueError) as member_resolution_error:
            raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE) from member_resolution_error
    return resolved_member_paths


@dataclass(frozen=True)
class PublishedNodeExecutionResult:
    """Published result kind and ordered node references returned to the host."""

    result_publication_kind: NodePublicationKind
    execution_result_references: tuple[PublishedNodeReference, ...]

    def resolve_output_port(
        self, declared_output_port: NodeOutputPort
    ) -> PublishedNodeReference | tuple[PublishedNodeReference, ...]:
        """Select this publication's reference or references for one declared output.

        Args:
            declared_output_port: Output declaration whose port or sequence members are selected.

        Returns:
            One node reference or the ordered matching sequence references.
        """
        if declared_output_port.port_media_kind in ("sequence", "folder"):
            return tuple(
                result_node_reference
                for result_node_reference in self.execution_result_references
                if result_node_reference.output_port_identifier.startswith(
                    declared_output_port.node_port_identifier + "."
                )
            )
        return next(
            result_node_reference
            for result_node_reference in self.execution_result_references
            if result_node_reference.output_port_identifier == declared_output_port.node_port_identifier
        )


def _resolve_frame_indices(
    node_result_store: NodeResultStore,
    ordered_result_references: tuple[PublishedNodeReference | ManagedAssetMemberRecord, ...],
) -> tuple[tuple[int, ...], int]:
    """Resolve ordered sparse sequence indices and total frame count.

    Args:
        node_result_store: Store used to read existing frame-count metadata.
        ordered_result_references: Ordered references supplied for the input field.

    Returns:
        Frame indices in input order and the complete frame count.
    """
    first_result_reference = ordered_result_references[0]
    if isinstance(first_result_reference, PublishedNodeReference) and "." in first_result_reference.output_port_identifier:
        port_prefix_text = first_result_reference.output_port_identifier.rpartition(".")[0] + "."
        observed_frame_indices = []
        for candidate_result_reference in ordered_result_references:
            if (
                not isinstance(candidate_result_reference, PublishedNodeReference)
                or (
                    candidate_result_reference.canvas_node_identifier,
                    candidate_result_reference.result_publication_generation,
                )
                != (
                    first_result_reference.canvas_node_identifier,
                    first_result_reference.result_publication_generation,
                )
                or not candidate_result_reference.output_port_identifier.startswith(port_prefix_text)
                or not candidate_result_reference.output_port_identifier[len(port_prefix_text) :].isdecimal()
            ):
                break
            observed_frame_indices.append(int(candidate_result_reference.output_port_identifier[len(port_prefix_text) :]))
        else:
            if len(set(observed_frame_indices)) == len(observed_frame_indices):
                return (
                    tuple(observed_frame_indices),
                    max(
                        node_result_store.read_result_metadata(first_result_reference).member_frame_count,
                        max(observed_frame_indices) + 1,
                    ),
                )
    return tuple(range(len(ordered_result_references))), len(ordered_result_references)


def _inspect_output_dimensions(
    output_filesystem_path: Path,
) -> tuple[int, int]:
    """Validate one node output FITS grid without decoding scaled samples.

    Args:
        output_filesystem_path: Staged output FITS path to inspect.

    Returns:
        Width and height of the staged FITS image in pixels.
    """
    with open_fits_image(output_filesystem_path) as opened_fits_hdu:
        if should_convert_fits_pixels(opened_fits_hdu.header):
            raise ValueError("Node output must be unscaled float32 FITS (BITPIX=-32)")
        output_height_pixels, output_width_pixels = opened_fits_hdu.shape[-2:]
        return output_width_pixels, output_height_pixels


def run_node_operation(
    registered_node_entry: NodeRegistrationRecord,
    node_result_store: NodeResultStore,
    target_canvas_identifier: int,
    canvas_node_identifier: str,
    supplied_parameter_values: dict[str, Any],
    is_preview_execution: bool,
    execution_interrupt_callback: Callable[[], None] | None = None,
    media_runtime_service: MediaLibraryService | None = None,
    is_readonly_execution: bool = False,
    configured_external_program: SoftwareProgramSnapshot | None = None,
) -> PublishedNodeExecutionResult:
    """Execute one registered operation and publish or reuse its node results.

    Args:
        registered_node_entry: Registered node entry selected by the host.
        node_result_store: Store owning publications and cache leases.
        target_canvas_identifier: Canvas identifier that owns the node.
        canvas_node_identifier: Node identifier within that canvas.
        supplied_parameter_values: Parameter and input values supplied by the host.
        is_preview_execution: Whether this run publishes a preview rather than a formal output.
        execution_interrupt_callback: Optional cancellation callback checked between steps.
        media_runtime_service: Managed media runtime when inputs reference library members.
        is_readonly_execution: Whether execution may only reuse an existing formal result.
        configured_external_program: Validated external program for external bundles.

    Returns:
        Published result kind and ordered node references.
    """
    registered_node_definition = registered_node_entry.declared_node_definition
    image_backend_callback = registered_node_definition.execution_backend_callback
    if image_backend_callback is None:
        raise ValueError("Expected an image computation")
    batch_execution_policy = (
        registered_node_definition.batch_execution_policy
        if registered_node_entry.is_batch_variant
        else None
    )
    batch_source_field = batch_execution_policy.batch_source_input if batch_execution_policy else None
    resolved_parameter_values: dict[NodeInputPort[Any] | NodeParameterDescriptor[Any], object] = {
        declared_node_parameter: supplied_parameter_values.get(
            declared_node_parameter.declared_parameter_identifier,
            declared_node_parameter.default_parameter_value,
        )
        for declared_node_parameter in registered_node_definition.declared_parameter_descriptors
    }
    source_references_by_field: dict[
        NodeInputPort[Any],
        tuple[PublishedNodeReference | ManagedAssetMemberRecord, ...],
    ] = {}
    for declared_input_field, actual_input_argument in zip(
        registered_node_definition.declared_input_ports,
        registered_node_entry.registered_input_ports,
        strict=True,
    ):
        if declared_input_field.is_port_optional:
            supplied_field_value = supplied_parameter_values.get(declared_input_field.node_port_identifier)
            if supplied_field_value is None:
                source_references_by_field[declared_input_field] = ()
                continue
        else:
            supplied_field_value = supplied_parameter_values[declared_input_field.node_port_identifier]
        source_reference_values = (
            supplied_field_value
            if actual_input_argument.port_media_kind == "sequence"
            else (supplied_field_value,)
        )
        if (
            not isinstance(source_reference_values, tuple)
            or not source_reference_values
            or any(
                not isinstance(source_reference_value, ManagedAssetMemberRecord)
                and (
                    not isinstance(source_reference_value, PublishedNodeReference)
                    or source_reference_value.target_canvas_identifier != target_canvas_identifier
                )
                for source_reference_value in source_reference_values
            )
        ):
            raise ValueError("Invalid input or canvas")
        source_references_by_field[declared_input_field] = source_reference_values
    parameter_key_values = tuple(resolved_parameter_values.values())
    if registered_node_entry.software_bundle_definition.external_program_definition:
        if configured_external_program is None:
            raise ValueError("External program is not configured")
        parameter_key_values += (configured_external_program,)
    full_cache_key = (
        registered_node_definition.node_type_identifier,
        tuple(source_references_by_field.values()),
        parameter_key_values,
    )
    cache_key_value: object = full_cache_key
    selected_batch_frame = (
        supplied_parameter_values.get("astrophoto_frame", -1) if batch_source_field is not None and is_preview_execution else -1
    )
    if type(selected_batch_frame) is not int or selected_batch_frame < -1:
        raise ValueError("Invalid Batch trial frame")
    candidate_frame_indices, current_frame_count = (
        _resolve_frame_indices(node_result_store, source_references_by_field[batch_source_field])
        if batch_source_field is not None
        else ((0,), 1)
    )
    if selected_batch_frame >= 0 and batch_source_field is not None:
        if selected_batch_frame not in candidate_frame_indices:
            raise ValueError("Batch trial frame is unavailable")
        source_references_by_field[batch_source_field] = (
            source_references_by_field[batch_source_field][candidate_frame_indices.index(selected_batch_frame)],
        )
        candidate_frame_indices = (selected_batch_frame,)
        cache_key_value = (
            registered_node_definition.node_type_identifier,
            tuple(source_references_by_field.values()),
            parameter_key_values,
            selected_batch_frame,
            current_frame_count,
        )
    elif len(candidate_frame_indices) != current_frame_count:
        raise ValueError("Complete Batch execution requires the whole input sequence")
    managed_member_references = {
        source_node_reference
        for input_field_references in source_references_by_field.values()
        for source_node_reference in input_field_references
        if isinstance(source_node_reference, ManagedAssetMemberRecord)
    }
    if managed_member_references and not media_runtime_service:
        raise ValueError("Managed storage unavailable")
    resolved_managed_paths = (
        resolve_managed_member_paths(media_runtime_service, managed_member_references)
        if managed_member_references and media_runtime_service
        else {}
    )
    if selected_batch_frame >= 0:
        complete_formal_publication = node_result_store.lookup_published_results(
            target_canvas_identifier,
            canvas_node_identifier,
            full_cache_key,
            registered_node_type=registered_node_definition.node_type_identifier,
            is_formal_only_lookup=True,
        )
        # A multi-frame receipt omits region diagnostics. A frame preview needs its own report.
        needs_frame_report = current_frame_count > 1 and any(
            isinstance(selector_control_component, RegionGroupSelectorControl)
            and selector_control_component.automatic_filter_parameter is not None
            and resolved_parameter_values[selector_control_component.automatic_filter_parameter]
            for selector_control_component in registered_node_entry.resolved_component_descriptors
        )
        if complete_formal_publication and not needs_frame_report:
            return PublishedNodeExecutionResult(*complete_formal_publication)
    if is_readonly_execution:
        found_formal_publication = node_result_store.lookup_published_results(
            target_canvas_identifier,
            canvas_node_identifier,
            full_cache_key,
            registered_node_type=registered_node_definition.node_type_identifier,
            is_formal_only_lookup=True,
        )
        if found_formal_publication:
            return PublishedNodeExecutionResult(*found_formal_publication)
        raise ValueError("Run the upstream image operation before previewing its files")
    matched_cached_publication = node_result_store.lookup_published_results(
        target_canvas_identifier,
        canvas_node_identifier,
        cache_key_value,
        registered_node_type=registered_node_definition.node_type_identifier,
        is_formal_only_lookup=not is_preview_execution,
    )
    if matched_cached_publication:
        return PublishedNodeExecutionResult(*matched_cached_publication)
    result_publication_kind: NodePublicationKind = "preview" if is_preview_execution else "output"
    missing_input_fields = tuple(
        declared_input_field
        for declared_input_field, input_field_references in source_references_by_field.items()
        if not input_field_references
    )
    with ExitStack() as resource_context_stack:
        working_frames_by_reference: dict[
            PublishedNodeReference | ManagedAssetMemberRecord,
            PreparedWorkingImageRecord,
        ] = {}
        conversion_member_references: list[ManagedAssetMemberRecord] = []
        estimated_stage_bytes = 0
        for input_field_references in source_references_by_field.values():
            for source_node_reference in input_field_references:
                if source_node_reference in working_frames_by_reference:
                    continue
                if execution_interrupt_callback:
                    execution_interrupt_callback()
                if isinstance(source_node_reference, ManagedAssetMemberRecord):
                    (
                        inspected_working_frame,
                        required_conversion_bytes,
                    ) = inspect_preview_input(resolved_managed_paths[source_node_reference])
                    if required_conversion_bytes:
                        conversion_member_references.append(source_node_reference)
                        estimated_stage_bytes += required_conversion_bytes
                else:
                    inspected_working_frame = resource_context_stack.enter_context(
                        node_result_store.acquire_working_frame(
                            source_node_reference,
                            is_formal_lease=not is_preview_execution,
                            execution_interrupt_callback=execution_interrupt_callback,
                        )
                    )
                working_frames_by_reference[source_node_reference] = inspected_working_frame
                estimated_stage_bytes += inspected_working_frame.working_filesystem_path.stat().st_size
        with node_result_store.begin_result_stage(
            target_canvas_identifier,
            canvas_node_identifier,
            result_publication_kind,
            cache_key_value,
            estimated_stage_bytes,
            registered_node_type=registered_node_definition.node_type_identifier,
        ) as result_execution_session:

            def validate_execution_checkpoint() -> None:
                """Reject cancellation or user interruption before the next step."""
                if result_execution_session.node_cancellation_event.is_set():
                    raise RuntimeError("Node removed")
                if execution_interrupt_callback:
                    execution_interrupt_callback()

            backend_execution_environment = (
                registered_node_entry.software_bundle_definition.external_program_definition.program_creation_callback(
                    configured_external_program.path
                )
                if configured_external_program
                and registered_node_entry.software_bundle_definition.external_program_definition
                else registered_node_entry.software_bundle_definition.environment_provider_callback()
            )
            for conversion_ordinal_index, conversion_member_record in enumerate(conversion_member_references):
                validate_execution_checkpoint()
                source_working_frame = working_frames_by_reference[conversion_member_record]
                converted_stage_path = (
                    result_execution_session.staged_result_store.stage_directory_path / f"member.{conversion_ordinal_index}.fits"
                )
                convert_fits_working_file(
                    source_working_frame.working_filesystem_path,
                    converted_stage_path,
                )
                working_frames_by_reference[conversion_member_record] = source_working_frame._replace(
                    working_filesystem_path=converted_stage_path
                )
            prepared_frames_by_input_field = {
                declared_input_field: tuple(
                    working_frames_by_reference[source_node_reference] for source_node_reference in input_field_references
                )
                for declared_input_field, input_field_references in source_references_by_field.items()
            }
            if (
                batch_execution_policy
                and batch_execution_policy.has_size_matching_requirement
                and len(
                    {
                        prepared_input_frame.working_pixel_dimensions
                        for prepared_input_frame in prepared_frames_by_input_field[batch_source_field]
                    }
                )
                > 1
            ):
                raise ValueError("Batch input dimensions differ")

            for output_position_index, frame_index_value in enumerate(candidate_frame_indices):
                validate_execution_checkpoint()
                execution_parameter_values = resolved_parameter_values.copy()
                for missing_input_field in missing_input_fields:
                    execution_parameter_values[missing_input_field] = None
                input_dimensions_by_field: dict[NodeInputPort[Any], tuple[int, int]] = {}
                input_bounds_by_field: dict[NodeInputPort[Any], tuple[float, float]] = {}
                for declared_input_field, input_field_frames in prepared_frames_by_input_field.items():
                    if not input_field_frames:
                        continue
                    selected_working_frame = input_field_frames[output_position_index if declared_input_field is batch_source_field else 0]
                    if selected_working_frame.display_value_bounds is not None:
                        input_bounds_by_field[declared_input_field] = selected_working_frame.display_value_bounds
                    if declared_input_field.port_media_kind == "sequence":
                        execution_parameter_values[declared_input_field] = tuple(
                            source_frame_record.working_filesystem_path for source_frame_record in input_field_frames
                        )
                    else:
                        input_dimensions_by_field[declared_input_field] = selected_working_frame.working_pixel_dimensions
                        execution_parameter_values[declared_input_field] = selected_working_frame.working_filesystem_path
                resolved_crop_rectangles = _resolve_geometry_parameters(
                    registered_node_entry,
                    execution_parameter_values,
                    input_dimensions_by_field,
                )
                output_paths_by_port: dict[NodeOutputPort, tuple[Path, ...]] = {}
                for declared_output_port in registered_node_definition.declared_output_ports:
                    output_port_names = (
                        [
                            f"{declared_output_port.node_port_identifier}.{sequence_member_index}"
                            for sequence_member_index in range(declared_output_port.sequence_member_count)
                        ]
                        if declared_output_port.port_media_kind == "sequence"
                        else [
                            f"{declared_output_port.node_port_identifier}.{frame_index_value}"
                            if batch_source_field
                            else declared_output_port.node_port_identifier
                        ]
                    )
                    output_paths_by_port[declared_output_port] = tuple(
                        result_execution_session.staged_result_store.allocate_output_file_path(output_port_name, output_port_name + ".fits")
                        for output_port_name in output_port_names
                    )
                node_execution_context = NodeExecutionContext(
                    execution_parameter_values,
                    output_paths_by_port,
                    backend_execution_environment,
                    validate_execution_checkpoint,
                    input_sizes_by_port=input_dimensions_by_field,
                    input_ranges_by_port=input_bounds_by_field,
                )
                image_backend_callback(node_execution_context)
                validate_execution_checkpoint()
                reference_batch_field = batch_source_field or next(
                    (
                        declared_input_field
                        for declared_input_field, input_field_frames in prepared_frames_by_input_field.items()
                        if input_field_frames
                    ),
                    None,
                )
                inherited_display_bounds = input_bounds_by_field.get(reference_batch_field) if reference_batch_field else None
                first_output_path = output_paths_by_port[registered_node_definition.declared_output_ports[0]][0]
                is_single_frame_execution = len(candidate_frame_indices) == 1
                for declared_output_port, output_file_paths in output_paths_by_port.items():
                    for staged_output_path in output_file_paths:
                        crop_placement_rect = resolved_crop_rectangles.get(declared_output_port)
                        staged_output_dimensions = _inspect_output_dimensions(staged_output_path)
                        if crop_placement_rect is not None and staged_output_dimensions != crop_placement_rect[2:]:
                            raise ValueError(
                                f"Crop output {declared_output_port.node_port_identifier} has dimensions {staged_output_dimensions}, "
                                f"expected {crop_placement_rect[2:]}"
                            )
                        result_execution_session.result_metadata_by_port[staged_output_path.stem] = PublishedResultMetadata(
                            staged_output_dimensions,
                            resolve_display_range(
                                declared_output_port.declared_display_range,
                                node_execution_context,
                            )
                            or inherited_display_bounds,
                            crop_placement_rect,
                            current_frame_count if batch_source_field else len(output_file_paths),
                            measured_region_reports=tuple(node_execution_context.region_statistics_records)
                            if is_single_frame_execution and staged_output_path == first_output_path
                            else (),
                            sampling_pixel_dimensions=node_execution_context.sampling_dimension_size
                            if is_single_frame_execution and staged_output_path == first_output_path
                            else None,
                        )
    return PublishedNodeExecutionResult(
        result_publication_kind,
        tuple(
            result_execution_session.create_node_reference(output_port_name)
            for output_port_name in result_execution_session.staged_result_store.port_relative_file_keys
        ),
    )


def _resolve_geometry_parameters(
    registered_node_entry: NodeRegistrationRecord,
    resolved_parameter_values: dict[NodeInputPort[Any] | NodeParameterDescriptor[Any], object],
    input_dimensions_by_field: dict[NodeInputPort[Any], tuple[int, int]],
) -> dict[NodeOutputPort, RectangleGeometryValue]:
    """Validate geometry parameters and return crop rectangles by output port.

    Args:
        registered_node_entry: Registered node entry declaring geometry components.
        resolved_parameter_values: Mutable parameter values updated with parsed geometry.
        input_dimensions_by_field: Source image width and height pixels by input field.

    Returns:
        Crop rectangles indexed by declared output port.
    """
    crop_rectangles_by_parameter: dict[NodeParameterDescriptor[Any], RectangleGeometryValue] = {}
    for declared_node_parameter in registered_node_entry.declared_node_definition.declared_parameter_descriptors:
        if declared_node_parameter.relative_input_port is None:
            continue
        source_pixel_dimensions = input_dimensions_by_field[declared_node_parameter.relative_input_port]
        if declared_node_parameter.geometry_selection_kind == "rect":
            parsed_rectangle_bounds = parse_geometry_selection("rect", resolved_parameter_values[declared_node_parameter])
            if parsed_rectangle_bounds is not None:
                validate_rectangle_bounds(parsed_rectangle_bounds, source_pixel_dimensions)
            crop_rectangles_by_parameter[declared_node_parameter] = parsed_rectangle_bounds or (
                0,
                0,
                *source_pixel_dimensions,
            )
            resolved_parameter_values[declared_node_parameter] = parsed_rectangle_bounds
        elif declared_node_parameter.geometry_selection_kind == "points":
            parsed_point_coordinates = parse_geometry_selection("points", resolved_parameter_values[declared_node_parameter])
            if parsed_point_coordinates is not None and any(
                horizontal_pixel_value >= source_pixel_dimensions[0] or vertical_pixel_value >= source_pixel_dimensions[1]
                for horizontal_pixel_value, vertical_pixel_value in parsed_point_coordinates
            ):
                raise ValueError("Point outside the original image")
            resolved_parameter_values[declared_node_parameter] = parsed_point_coordinates
        elif declared_node_parameter.geometry_selection_kind == "regions":
            parsed_region_records = parse_geometry_selection("regions", resolved_parameter_values[declared_node_parameter])
            for parsed_region_record in parsed_region_records or ():
                validate_rectangle_bounds(
                    (
                        parsed_region_record.pixel_left_position,
                        parsed_region_record.pixel_top_position,
                        parsed_region_record.pixel_width_count,
                        parsed_region_record.pixel_height_count,
                    ),
                    source_pixel_dimensions,
                )
            resolved_parameter_values[declared_node_parameter] = parsed_region_records
    return {
        node_entry_component.crop_output_port: crop_rectangles_by_parameter[
            node_entry_component.bound_parameter_descriptor
        ]
        for node_entry_component in registered_node_entry.resolved_component_descriptors
        if isinstance(node_entry_component, RectangleSelectorControl)
        and node_entry_component.crop_output_port is not None
    }
