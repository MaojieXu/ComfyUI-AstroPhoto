"""Publish native tensors and keep generation references only in the observer."""

from collections.abc import Callable
from typing import Any

import numpy
import torch
from comfy_api.latest import io

from ...app import AstroPhotoApplication
from ...nodes import NodeRegistrationRecord
from ...services import LibraryServiceRegistry
from ...services.media.runtime import MediaLibraryService
from ...services.nodes.execution import PublishedNodeExecutionResult
from ...services.nodes.preview.frames import read_working_pixels
from ...services.nodes.resources import resolve_matrix_source_record
from ...services.nodes.results import AuthorizedSourceFile, ImageParameterTrialRecord, PublishedResultMetadata
from ...storage.matrices import ZARR_IMAGE_SUFFIX, read_image_array
from ...storage.media.identity import read_media_file_identity
from .identifiers import convert_execution_to_cache_node_identifier
from .views import build_execution_receipt, resolve_node_parameter_values

NORMALIZED_IMAGE_DISPLAY_VALUE_BOUNDS = (0.0, 1.0)


def resolve_source_signature(
    media_library_runtime: MediaLibraryService,
    source_selector_value: str,
) -> tuple[int, int, AuthorizedSourceFile]:
    """Resolve a matrix source locator and verify its current file identity.

    Args:
        media_library_runtime: Managed media runtime resolving the source locator.
        source_selector_value: Library source locator naming one matrix file.

    Returns:
        Asset version, managed file identifier, and verified source file record.
    """
    asset_row_version, member_file_identifier, authorized_source_file = resolve_matrix_source_record(
        media_library_runtime, source_selector_value
    )
    authorized_source_file.read_verified_source_path()
    return asset_row_version, member_file_identifier, authorized_source_file


def run_native_image_operation(
    bound_application_instance: AstroPhotoApplication[object],
    active_library_services: LibraryServiceRegistry,
    node_registration_entry: NodeRegistrationRecord,
    target_canvas_identifier: int,
    execution_node_identifier: str,
    cache_node_identifier: str,
    is_preview_execution: bool,
    supplied_parameter_values: dict[str, Any],
    host_prompt_workflow: dict[str, Any],
    execution_interrupt_callback: Callable[[], None],
) -> io.NodeOutput:
    """Publish one native IMAGE under the validated host contract and writer lease.

    Args:
        bound_application_instance: Application owning software and settings services.
        active_library_services: Active library service binding for the execution.
        node_registration_entry: Registered native node declaration and components.
        target_canvas_identifier: Canvas identifier owning the node cache entry.
        execution_node_identifier: ComfyUI execution node identifier for prompt lookups.
        cache_node_identifier: Dot-separated cache node identifier for result storage.
        is_preview_execution: Whether the execution publishes a preview generation.
        supplied_parameter_values: Host-supplied inputs and node parameters.
        host_prompt_workflow: Prompt graph keyed by ComfyUI execution identifiers.
        execution_interrupt_callback: Host callback checking interrupted execution.

    Returns:
        Native IMAGE output with its compact AstroPhoto result receipt.
    """
    node_result_store = active_library_services.canvas_result_cache.node_result_store
    result_publication_kind = "preview" if is_preview_execution else "output"
    declared_node_definition = node_registration_entry.declared_node_definition
    first_output_port = node_registration_entry.registered_output_ports[0]
    working_parameter_values = supplied_parameter_values.copy()
    parent_result_reference = None
    image_trial_record = None
    display_value_bounds = NORMALIZED_IMAGE_DISPLAY_VALUE_BOUNDS
    with node_result_store.open_native_image_writer(
        target_canvas_identifier,
        cache_node_identifier,
        result_publication_kind,
        declared_node_definition.node_type_identifier,
    ) as (writer_cancelled_event, publish_native_image):

        def check_execution_cancellation() -> None:
            """Reject interrupted or cancelled native image execution."""
            execution_interrupt_callback()
            if writer_cancelled_event.is_set():
                raise RuntimeError("Image computation cancelled")

        check_execution_cancellation()
        if declared_node_definition.resource_action_kind in ("to_image", "matrix"):
            if declared_node_definition.resource_action_kind == "to_image":
                source_node_reference = working_parameter_values["image"]
                if source_node_reference.target_canvas_identifier != target_canvas_identifier:
                    raise ValueError("Expected a frame from this canvas")
                with node_result_store.acquire_result_path(
                    source_node_reference, is_formal_lease=not is_preview_execution,
                ) as leased_frame_path:
                    if leased_frame_path.suffix.lower() == ZARR_IMAGE_SUFFIX:
                        raw_matrix_pixels = read_image_array(
                            leased_frame_path, read_media_file_identity(leased_frame_path, is_single_link_required=True),
                        )
                    else:
                        raw_matrix_pixels = read_working_pixels(leased_frame_path)
            else:
                source_file_signature = resolve_source_signature(
                    active_library_services.library_media_runtime, working_parameter_values["source"],
                )
                authorized_source_file = source_file_signature[-1]
                raw_matrix_pixels = read_image_array(
                    authorized_source_file.source_filesystem_path, authorized_source_file.tracked_file_identity,
                )
                if resolve_source_signature(
                    active_library_services.library_media_runtime, working_parameter_values["source"],
                ) != source_file_signature:
                    raise RuntimeError("Source changed")
            computed_output_pixels = raw_matrix_pixels.astype(numpy.float32, copy=False)
            if raw_matrix_pixels.dtype.kind in "ui":
                integer_dtype_limits = numpy.iinfo(raw_matrix_pixels.dtype)
                computed_output_pixels -= float(integer_dtype_limits.min)
                computed_output_pixels /= float(integer_dtype_limits.max - integer_dtype_limits.min)
            if computed_output_pixels.shape[-1] < 3:
                computed_output_pixels = numpy.repeat(computed_output_pixels[..., :1], 3, axis=-1)
            else:
                computed_output_pixels = computed_output_pixels[..., :3]
            computed_output_pixels = numpy.ascontiguousarray(computed_output_pixels[None, ...])
        else:
            input_image_tensor = working_parameter_values["image"]
            if (
                not isinstance(input_image_tensor, torch.Tensor)
                or input_image_tensor.ndim != 4
                or input_image_tensor.shape[0] != 1
                or input_image_tensor.shape[-1] not in (1, 3)
            ):
                raise ValueError("Expected one gray or RGB IMAGE")
            upstream_execution_node_identifier, input_slot_index = host_prompt_workflow[execution_node_identifier]["inputs"]["image"]
            if host_prompt_workflow[upstream_execution_node_identifier]["class_type"] in bound_application_instance.registered_node_types:
                upstream_cache_node_identifier = convert_execution_to_cache_node_identifier(str(upstream_execution_node_identifier))
                parent_result_reference = node_result_store.create_native_image_reference(
                    target_canvas_identifier,
                    upstream_cache_node_identifier,
                    input_slot_index,
                    input_image_tensor,
                    is_formal_publication=not is_preview_execution,
                )
                working_parameter_values["image"] = parent_result_reference
            elif is_preview_execution:
                raise ValueError("Unsupported trial source")
            configured_software_program = bound_application_instance.software_registry_service.get_software_program(
                node_registration_entry.software_bundle_definition
            )
            selected_parameter_values_by_identifier = resolve_node_parameter_values(node_registration_entry, working_parameter_values)
            if parent_result_reference is not None:
                image_trial_record = ImageParameterTrialRecord(
                    node_registration_entry,
                    parent_result_reference,
                    selected_parameter_values_by_identifier,
                )
            computed_output_pixels = declared_node_definition.image_backend_callback(
                configured_software_program.executable_file_path,
                input_image_tensor.detach().to(device="cpu", dtype=torch.float32).numpy(),
                source_key=parent_result_reference,
                cancel=check_execution_cancellation,
                **selected_parameter_values_by_identifier,
            )
            if (
                not configured_software_program.is_program_current()
                or computed_output_pixels.shape != tuple(input_image_tensor.shape)
                or computed_output_pixels.dtype != numpy.float32
            ):
                raise RuntimeError("Program or output changed")
        output_image_tensor = torch.from_numpy(computed_output_pixels)
        check_execution_cancellation()
        published_result_metadata = PublishedResultMetadata(
            original_pixel_dimensions=(computed_output_pixels.shape[2], computed_output_pixels.shape[1]),
            display_value_bounds=display_value_bounds,
        )
        published_result_reference = publish_native_image(
            first_output_port.node_port_identifier,
            output_image_tensor,
            published_result_metadata,
            parent_result_reference,
            image_trial_record=image_trial_record,
        )
        execution_receipt_payload = build_execution_receipt(
            node_registration_entry,
            node_result_store,
            PublishedNodeExecutionResult(result_publication_kind, (published_result_reference,)),
            working_parameter_values,
            execution_node_identifier=execution_node_identifier,
        )
        return io.NodeOutput(output_image_tensor, ui={"astrophoto_result": [execution_receipt_payload]})
