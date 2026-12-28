"""Execute a single registered operation inside the host's dependency schedule."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy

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
from ...storage.matrices import ZARR_IMAGE_SUFFIX
from ...storage.media.reading import read_managed_file_identity
from ...storage.nodes.matrices import NODE_IMAGE_SUFFIX, measure_matrix_bytes, read_node_image_header, write_node_image_matrix
from ..media.runtime import MediaLibraryService
from ..software import SoftwareProgramSnapshot
from .preview.frames import (
    PreparedWorkingImageRecord,
    convert_fits_working_file,
    inspect_preview_input,
    open_fits_image,
    open_working_image_pixels,
    should_convert_fits_pixels,
)
from .preview.geometry import parse_geometry_selection, validate_rectangle_bounds
from .results import (
    ImageParameterTrialRecord,
    NodePublicationKind,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)

ALL_BATCH_FRAMES = -1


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
    """Check member ownership and revision before verifying each file on disk.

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
        registered_member_locations = {}
        for managed_member_record in asset_member_references:
            matched_member_row = managed_member_rows.get(managed_member_record.managed_file_identifier)
            if not matched_member_row or matched_member_row[0].media_asset_id != managed_member_record.managed_asset_identifier:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            database_asset_record, managed_file_record = matched_member_row
            if database_asset_record.asset_row_version != managed_member_record.managed_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if database_asset_record.asset_media_type == "video" or managed_file_record.is_file_excluded:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            registered_member_locations[managed_member_record] = (
                database_asset_record.storage_location_id,
                media_runtime_service.managed_media_paths.build_asset_relative_key(
                    database_asset_record.asset_media_type,
                    database_asset_record.media_asset_name,
                    managed_file_record.managed_file_stored_filename,
                ),
                managed_file_record.managed_file_registered_fingerprint,
            )
    resolved_member_paths = {}
    for managed_member_record, (
        storage_location_id,
        relative_storage_key,
        expected_file_fingerprint,
    ) in registered_member_locations.items():
        try:
            assigned_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(storage_location_id)
            if (
                read_managed_file_identity(assigned_media_paths, relative_storage_key).encode_file_identity()
                != expected_file_fingerprint
            ):
                raise ValueError("Changed member")
            resolved_member_paths[managed_member_record] = assigned_media_paths.resolve_managed_file_path(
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

    def resolve_output_port(self, declared_output_port: NodeOutputPort) -> PublishedNodeReference | tuple[PublishedNodeReference, ...]:
        """Select this publication's reference or references for one declared output.

        Args:
            declared_output_port: Output declaration whose port or sequence members are selected.

        Returns:
            One node reference or the ordered matching sequence references.
        """
        if declared_output_port.port_media_kind in ("sequence", "folder"):
            member_port_prefix = declared_output_port.node_port_identifier + "."
            return tuple(
                result_node_reference
                for result_node_reference in self.execution_result_references
                if result_node_reference.output_port_identifier.startswith(member_port_prefix)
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
            ):
                break
            frame_index_text = candidate_result_reference.output_port_identifier[len(port_prefix_text) :]
            if not frame_index_text.isdecimal():
                break
            observed_frame_indices.append(int(frame_index_text))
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
    if output_filesystem_path.suffix == NODE_IMAGE_SUFFIX:
        with output_filesystem_path.open("rb") as output_image_stream:
            image_array_shape, image_sample_dtype, _ = read_node_image_header(output_image_stream)
        if image_sample_dtype != numpy.float32:
            raise ValueError("Node output must be float32")
        return image_array_shape[1], image_array_shape[0]
    if output_filesystem_path.suffix == ZARR_IMAGE_SUFFIX:
        return inspect_preview_input(output_filesystem_path)[0].working_pixel_dimensions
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
    is_frame_adapter_enabled = registered_node_definition.is_frame_adapter_enabled
    result_file_suffix = NODE_IMAGE_SUFFIX if is_frame_adapter_enabled else ".fits"
    image_backend_callback = registered_node_definition.execution_backend_callback
    if image_backend_callback is None:
        raise ValueError("Expected an image computation")
    batch_execution_policy = registered_node_definition.batch_execution_policy if registered_node_entry.is_batch_variant else None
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
    for declared_input_field, registered_input_port in zip(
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
        source_reference_values = supplied_field_value if registered_input_port.port_media_kind == "sequence" else (supplied_field_value,)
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
    registered_software_bundle = registered_node_entry.software_bundle_definition
    external_program_definition = registered_software_bundle.external_program_definition
    if external_program_definition:
        if configured_external_program is None:
            raise ValueError("External program is not configured")
        parameter_key_values += (configured_external_program,)
    complete_input_cache_key = (
        registered_node_definition.node_type_identifier,
        tuple(source_references_by_field.values()),
        parameter_key_values,
    )
    execution_cache_key: object = complete_input_cache_key
    selected_frame_index = (
        supplied_parameter_values.get("astrophoto_frame", ALL_BATCH_FRAMES)
        if batch_source_field is not None and is_preview_execution
        else ALL_BATCH_FRAMES
    )
    if type(selected_frame_index) is not int or selected_frame_index < ALL_BATCH_FRAMES:
        raise ValueError("Invalid Batch trial frame")
    execution_frame_indices, source_frame_count = (
        _resolve_frame_indices(node_result_store, source_references_by_field[batch_source_field])
        if batch_source_field is not None
        else ((0,), 1)
    )
    if selected_frame_index >= 0 and batch_source_field is not None:
        try:
            selected_input_position = execution_frame_indices.index(selected_frame_index)
        except ValueError:
            raise ValueError("Batch trial frame is unavailable") from None
        source_references_by_field[batch_source_field] = (source_references_by_field[batch_source_field][selected_input_position],)
        execution_frame_indices = (selected_frame_index,)
        execution_cache_key = (
            registered_node_definition.node_type_identifier,
            tuple(source_references_by_field.values()),
            parameter_key_values,
            selected_frame_index,
            source_frame_count,
        )
    elif len(execution_frame_indices) != source_frame_count:
        raise ValueError("Complete Batch execution requires the whole input sequence")
    managed_member_references = {
        input_member_reference
        for input_field_references in source_references_by_field.values()
        for input_member_reference in input_field_references
        if isinstance(input_member_reference, ManagedAssetMemberRecord)
    }
    managed_paths_by_member: dict[ManagedAssetMemberRecord, Path] = {}
    if managed_member_references:
        if not media_runtime_service:
            raise ValueError("Managed storage unavailable")
        managed_paths_by_member = resolve_managed_member_paths(media_runtime_service, managed_member_references)
    if selected_frame_index >= 0:
        complete_formal_publication = node_result_store.lookup_published_results(
            target_canvas_identifier,
            canvas_node_identifier,
            complete_input_cache_key,
            registered_node_type=registered_node_definition.node_type_identifier,
            is_formal_only_lookup=True,
        )
        # A multi-frame receipt omits region diagnostics. A frame preview needs its own report.
        needs_frame_report = source_frame_count > 1 and any(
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
            complete_input_cache_key,
            registered_node_type=registered_node_definition.node_type_identifier,
            is_formal_only_lookup=True,
        )
        if found_formal_publication:
            return PublishedNodeExecutionResult(*found_formal_publication)
        raise ValueError("Run the upstream image operation before previewing its files")
    matched_cached_publication = node_result_store.lookup_published_results(
        target_canvas_identifier,
        canvas_node_identifier,
        execution_cache_key,
        registered_node_type=registered_node_definition.node_type_identifier,
        is_formal_only_lookup=not is_preview_execution,
    )
    if matched_cached_publication:
        return PublishedNodeExecutionResult(*matched_cached_publication)
    result_publication_kind: NodePublicationKind = "preview" if is_preview_execution else "output"
    for declared_input_field, input_field_references in source_references_by_field.items():
        if not input_field_references:
            resolved_parameter_values[declared_input_field] = None
    with ExitStack() as resource_context_stack:
        # Frame adapters consume at most one member of each batch input simultaneously.
        requested_growth_bytes = sum(
            max((node_result_store.estimate_execution_peak_bytes(input_member_reference,is_display_request=False)
                 if isinstance(input_member_reference,PublishedNodeReference) else 128*1024**2
                 for input_member_reference in input_field_references),default=0)
            for input_field_references in source_references_by_field.values()
        )
        resource_context_stack.enter_context(node_result_store.open_node_computation(
            target_canvas_identifier,canvas_node_identifier,max(requested_growth_bytes,1024**2),
            is_preview_execution=is_preview_execution,execution_interrupt_callback=execution_interrupt_callback,
            external_program_definition=external_program_definition,
        ))
        working_frames_by_reference: dict[
            PublishedNodeReference | ManagedAssetMemberRecord,
            PreparedWorkingImageRecord,
        ] = {}
        conversion_member_references: list[ManagedAssetMemberRecord] = []
        estimated_stage_bytes = 0
        for input_field_references in source_references_by_field.values():
            for input_member_reference in input_field_references:
                if input_member_reference in working_frames_by_reference:
                    continue
                if execution_interrupt_callback:
                    execution_interrupt_callback()
                if isinstance(input_member_reference, ManagedAssetMemberRecord):
                    (
                        inspected_working_frame,
                        required_conversion_bytes,
                    ) = inspect_preview_input(managed_paths_by_member[input_member_reference])
                    if required_conversion_bytes and not (
                        is_frame_adapter_enabled
                        and inspected_working_frame.working_filesystem_path.suffix in (ZARR_IMAGE_SUFFIX, NODE_IMAGE_SUFFIX)
                    ):
                        conversion_member_references.append(input_member_reference)
                        estimated_stage_bytes += required_conversion_bytes
                else:
                    inspected_working_frame = resource_context_stack.enter_context(
                        node_result_store.acquire_working_frame(
                            input_member_reference,
                            can_read_image_array=is_frame_adapter_enabled,
                            is_formal_lease=not is_preview_execution,
                            execution_interrupt_callback=execution_interrupt_callback,
                        )
                    )
                working_frames_by_reference[input_member_reference] = inspected_working_frame
                if not is_frame_adapter_enabled:
                    estimated_stage_bytes += inspected_working_frame.working_filesystem_path.stat().st_size
        backend_execution_environment = (
            external_program_definition.program_creation_callback(configured_external_program.executable_file_path)
            if configured_external_program and external_program_definition
            else registered_software_bundle.environment_provider_callback()
        )
        sequence_input_count = next((
            len(input_field_references) for declared_input_field, input_field_references in source_references_by_field.items()
            if declared_input_field.port_media_kind == "sequence"
        ), 0)
        if is_frame_adapter_enabled:
            peak_exchange_bytes = 0
            for selection_position_index in range(len(execution_frame_indices)):
                frame_input_layouts = []
                for declared_input_field, input_field_references in source_references_by_field.items():
                    if not input_field_references:
                        continue
                    working_input_record = working_frames_by_reference[input_field_references[selection_position_index if declared_input_field is batch_source_field else 0]]
                    frame_input_layouts.append((*working_input_record.working_pixel_dimensions,
                                                working_input_record.working_channel_count,working_input_record.is_direct_float_matrix))
                estimate_operation_storage = getattr(backend_execution_environment, "estimate_operation_storage", None)
                if estimate_operation_storage is not None:
                    output_storage_bytes, exchange_storage_bytes = estimate_operation_storage(
                        frame_input_layouts, registered_node_definition, resolved_parameter_values, sequence_input_count
                    )
                    estimated_stage_bytes += output_storage_bytes
                    peak_exchange_bytes = max(peak_exchange_bytes, exchange_storage_bytes)
                    continue
                output_channel_count, exchange_storage_bytes = backend_execution_environment.estimate_frame_storage(frame_input_layouts)
                output_width_pixels,output_height_pixels,_,_ = frame_input_layouts[0]
                estimated_stage_bytes += measure_matrix_bytes((output_height_pixels,output_width_pixels,output_channel_count),numpy.dtype("float32"))
                peak_exchange_bytes = max(peak_exchange_bytes,exchange_storage_bytes)
            estimated_stage_bytes += peak_exchange_bytes
        with node_result_store.begin_result_stage(
            target_canvas_identifier,
            canvas_node_identifier,
            result_publication_kind,
            execution_cache_key,
            estimated_stage_bytes,
            registered_node_type=registered_node_definition.node_type_identifier,
        ) as result_execution_session:

            def validate_execution_checkpoint() -> None:
                """Reject cancellation or user interruption before the next step."""
                if result_execution_session.node_cancellation_event.is_set():
                    raise RuntimeError("Node removed")
                if execution_interrupt_callback:
                    execution_interrupt_callback()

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
                    working_frames_by_reference[input_member_reference] for input_member_reference in input_field_references
                )
                for declared_input_field, input_field_references in source_references_by_field.items()
                if input_field_references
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

            # Batching expands a declared image input. Sequence ports keep all their paths.
            sequence_paths_by_port = {
                declared_input_field: tuple(source_frame_record.working_filesystem_path for source_frame_record in input_field_frames)
                for declared_input_field, input_field_frames in prepared_frames_by_input_field.items()
                if declared_input_field.port_media_kind == "sequence"
            }
            display_range_source_port = batch_source_field or next(iter(prepared_frames_by_input_field), None)
            is_single_frame_execution = len(execution_frame_indices) == 1
            for selection_position_index, source_frame_index in enumerate(execution_frame_indices):
                validate_execution_checkpoint()
                execution_parameter_values = resolved_parameter_values.copy()
                input_dimensions_by_field: dict[NodeInputPort[Any], tuple[int, int]] = {}
                input_bounds_by_field: dict[NodeInputPort[Any], tuple[float, float]] = {}
                for declared_input_field, input_field_frames in prepared_frames_by_input_field.items():
                    selected_working_frame = input_field_frames[
                        selection_position_index if declared_input_field is batch_source_field else 0
                    ]
                    if selected_working_frame.display_value_bounds is not None:
                        input_bounds_by_field[declared_input_field] = selected_working_frame.display_value_bounds
                    if declared_input_field in sequence_paths_by_port:
                        execution_parameter_values[declared_input_field] = sequence_paths_by_port[declared_input_field]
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
                            for sequence_member_index in range(sequence_input_count if is_frame_adapter_enabled else declared_output_port.sequence_member_count)
                        ]
                        if declared_output_port.port_media_kind == "sequence"
                        else [
                            f"{declared_output_port.node_port_identifier}.{source_frame_index}"
                            if batch_source_field
                            else declared_output_port.node_port_identifier
                        ]
                    )
                    output_paths_by_port[declared_output_port] = tuple(
                        result_execution_session.staged_result_store.allocate_output_file_path(
                            output_port_name, output_port_name + result_file_suffix
                        )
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
                frame_trial_record = None
                if is_frame_adapter_enabled:
                    target_image_port = registered_node_definition.declared_output_ports[0]
                    is_grouped_output = len(output_paths_by_port) > 1 or bool(sequence_input_count)
                    frame_paths_by_port = {
                        source_image_port.node_port_identifier: node_execution_context[source_image_port]
                        for source_image_port in registered_node_definition.declared_input_ports
                        if source_references_by_field[source_image_port]
                    }
                    frame_input_references = tuple(
                        (
                            source_image_port.node_port_identifier,
                            source_frame_references[selection_position_index if source_image_port is batch_source_field else 0],
                        )
                        for source_image_port, source_frame_references in source_references_by_field.items()
                        if source_frame_references
                    )
                    if (
                        frame_input_references
                        and not is_grouped_output
                        and registered_node_definition.trial_execution_policy != "disabled"
                        and all(isinstance(source_frame_reference, PublishedNodeReference) for _, source_frame_reference in frame_input_references)
                        and registered_node_definition.declared_parameter_descriptors
                        and configured_external_program is not None
                        and all(
                            type(resolved_parameter_values[declared_node_parameter]) in (float, int, bool)
                            for declared_node_parameter in registered_node_definition.declared_parameter_descriptors
                        )
                    ):
                        frame_trial_record = ImageParameterTrialRecord(
                            registered_node_entry,
                            frame_input_references[0][1],
                            {
                                declared_node_parameter.declared_parameter_identifier: resolved_parameter_values[declared_node_parameter]
                                for declared_node_parameter in registered_node_definition.declared_parameter_descriptors
                            },
                            configured_external_program,
                            frame_input_references=frame_input_references,
                        )
                    with backend_execution_environment.open_image_frame(
                        frame_paths_by_port,
                        {declared_output_port.node_port_identifier: output_file_paths for declared_output_port, output_file_paths in output_paths_by_port.items()}
                        if is_grouped_output else node_execution_context.get_output_path(target_image_port),
                        validate_execution_checkpoint,
                        (tuple(frame_paths_by_port.values()), frame_input_references),
                        open_working_image_pixels,
                        write_node_image_matrix,
                    ) as frame_operation_adapter:
                        node_execution_context.software_environment_context = frame_operation_adapter
                        image_backend_callback(node_execution_context)
                else:
                    image_backend_callback(node_execution_context)
                validate_execution_checkpoint()
                inherited_display_bounds = input_bounds_by_field.get(display_range_source_port) if display_range_source_port else None
                first_output_path = output_paths_by_port[registered_node_definition.declared_output_ports[0]][0]
                for declared_output_port, output_file_paths in output_paths_by_port.items():
                    crop_placement_rect = resolved_crop_rectangles.get(declared_output_port)
                    for staged_output_path in output_file_paths:
                        staged_output_dimensions = _inspect_output_dimensions(staged_output_path)
                        if crop_placement_rect is not None and staged_output_dimensions != crop_placement_rect[2:]:
                            raise ValueError(
                                f"Crop output {declared_output_port.node_port_identifier} has dimensions {staged_output_dimensions}, "
                                f"expected {crop_placement_rect[2:]}"
                            )
                        should_attach_frame_report = is_single_frame_execution and staged_output_path == first_output_path
                        result_execution_session.result_metadata_by_port[staged_output_path.stem] = PublishedResultMetadata(
                            staged_output_dimensions,
                            resolve_display_range(
                                declared_output_port.declared_display_range,
                                node_execution_context,
                            )
                            or inherited_display_bounds,
                            crop_placement_rect,
                            source_frame_count if batch_source_field else len(output_file_paths),
                            display_file_name=staged_output_path.name if is_frame_adapter_enabled else None,
                            frame_trial_record=frame_trial_record,
                            measured_region_reports=tuple(node_execution_context.region_statistics_records)
                            if should_attach_frame_report
                            else (),
                            sampling_pixel_dimensions=node_execution_context.sampling_dimension_size
                            if should_attach_frame_report
                            else None,
                        )
    return PublishedNodeExecutionResult(
        result_publication_kind,
        tuple(
            result_execution_session.create_node_reference(output_port_name)
            for output_port_name in result_execution_session.staged_result_store.relative_file_keys_by_port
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
        node_entry_component.crop_output_port: crop_rectangles_by_parameter[node_entry_component.bound_parameter_descriptor]
        for node_entry_component in registered_node_entry.resolved_component_descriptors
        if isinstance(node_entry_component, RectangleSelectorControl) and node_entry_component.crop_output_port is not None
    }
