"""Run independent resource declarations in an isolated application canvas."""

import asyncio

import numpy
from astropy.io import fits

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult
from astrophoto.services.nodes.resources import run_resource_operation
from astrophoto.services.nodes.results import PublishedResultMetadata


def build_node_reference_payload(published_node_reference):
    """Project an internal published node reference into the public HTTP shape.

    Args:
        published_node_reference: Published node reference carrying internal field names.
    """
    return {
        "canvas_id": published_node_reference.target_canvas_identifier,
        "node_id": published_node_reference.canvas_node_identifier,
        "generation": published_node_reference.result_publication_generation,
        "port": published_node_reference.output_port_identifier,
    }


def write_constant_fits_frame(frame_output_path, constant_pixel_value):
    """Write one constant-valued mono frame.

    Args:
        frame_output_path: Destination FITS file path.
        constant_pixel_value: Constant pixel value placed in every frame cell.
    """
    fits.writeto(
        frame_output_path,
        numpy.full((8, 8), constant_pixel_value, dtype=numpy.int16),
    )
    return frame_output_path


def create_resource_test_application(
    temporary_directory_path,
    registered_node_entries,
):
    """Create a fresh library without the workstation cache reserve.

    Args:
        temporary_directory_path: Temporary test root hosting the isolated application.
        registered_node_entries: Resource node registrations exposed by the fixture application.
    """
    isolated_application_instance = AstroPhotoApplication[LibraryServiceRegistry](
        RuntimeAppSettings(
            library_root_path=temporary_directory_path / ".astrophoto",
            runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0)),
        ),
        is_trusted_local_host=True,
    )
    isolated_application_instance.registered_node_types = frozenset(
        registered_node_entries
    )
    return isolated_application_instance


def bind_resource_canvas_nodes(
    isolated_host_application,
    managed_media_bundle,
    node_registrations_by_identifier,
    extra_registration_records=(),
):
    """Assign canvas node IDs to fixture node types and optional downstream nodes.

    Args:
        isolated_host_application: Isolated application whose canvas cache receives the fixture.
        managed_media_bundle: Media library binding used by resource execution.
        node_registrations_by_identifier: Mapping from node type identifiers to registrations.
        extra_registration_records: Additional downstream registrations placed after fixture nodes.
    """
    ordered_fixture_entries = tuple(
        node_registrations_by_identifier.items()
    )
    all_fixture_entries = (
        *(
            resolved_registration_record
            for _, resolved_registration_record in ordered_fixture_entries
        ),
        *extra_registration_records,
    )
    fixture_canvas_node_ids = [
        str(canvas_node_number)
        for canvas_node_number in range(1, len(all_fixture_entries) + 1)
    ]
    node_cache_service = isolated_host_application.canvas_result_cache
    canvas_scope_identifier = node_cache_service.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="Resource Fixture",
            nodes=[
                CanvasCacheNodeRecord(
                    id=canvas_node_identifier,
                    name=resolved_registration_record.declared_node_definition.display_title_text.english_text_value,
                    type=resolved_registration_record.declared_node_definition.node_type_identifier,
                )
                for canvas_node_identifier, resolved_registration_record in zip(
                    fixture_canvas_node_ids,
                    all_fixture_entries,
                    strict=True,
                )
            ],
        )
    ).scope_canvas_identifier
    assert canvas_scope_identifier is not None
    canvas_node_ids_by_node_type = {
        node_type_identifier: fixture_canvas_node_ids[entry_position_index]
        for entry_position_index, (
            node_type_identifier,
            _,
        ) in enumerate(ordered_fixture_entries)
    }
    downstream_canvas_node_ids = fixture_canvas_node_ids[
        len(ordered_fixture_entries) :
    ]

    def run_registered_resource(
        registered_node_identifier,
        is_trial_execution=False,
        workflow_prompt_identifier=None,
        **resource_parameter_values,
    ):
        """Execute one declared resource action against this canvas."""
        return run_resource_operation(
            node_registrations_by_identifier[registered_node_identifier],
            node_cache_service.node_result_store,
            managed_media_bundle,
            canvas_scope_identifier,
            canvas_node_ids_by_node_type[registered_node_identifier],
            resource_parameter_values,
            is_trial_execution,
            lambda: None,
            workflow_prompt_identifier,
        )

    return (
        run_registered_resource,
        node_cache_service.node_result_store,
        canvas_scope_identifier,
        canvas_node_ids_by_node_type,
        downstream_canvas_node_ids,
    )


async def import_node_source(media_library_runtime, media_import_request, import_operation_key):
    """Wait for a real source import and return its single new asset identifier.

    Args:
        media_library_runtime: Isolated library that receives the asset.
        media_import_request: Video or ordered sequence import for the source node.
        import_operation_key: Stable submission key in the selected library.
    """
    import_preview_plan = build_import_preview(media_library_runtime, media_import_request)
    scheduled_import_jobs = []
    accepted_import_operation = commit_import_plan(
        media_library_runtime,
        import_preview_plan.import_preview_identifier,
        import_operation_key,
        operation_scheduled_callback=scheduled_import_jobs.append,
    )
    (scheduled_import_job,) = scheduled_import_jobs
    await asyncio.wrap_future(scheduled_import_job)
    completed_import_outcome = read_import_receipt(media_library_runtime, accepted_import_operation.media_operation_identifier)
    assert completed_import_outcome.operation_status_kind == "completed"
    (created_asset_result,) = completed_import_outcome.created_unit_results
    return created_asset_result.created_asset_identifier


def publish_fixture_frames(node_result_store, registered_node_type, canvas_node_identifier="1", *, pixels_by_port=None, fixture_image_header=None, display_value_bounds=None):
    """Seed cache inputs directly without registering or executing a producer.

    Args:
        node_result_store: Isolated cache with a fixture slot.
        registered_node_type: Owner of the fixture slot.
        canvas_node_identifier: Slot identifier on the test canvas.
        pixels_by_port: Optional image planes keyed by the expected input references.
        fixture_image_header: Optional FITS geometry for the supplied planes.
        display_value_bounds: Optional declared display range for synthetic inputs.
    """
    if pixels_by_port is None:
        ramp_pixel_values = numpy.arange(1024, dtype=numpy.float32).reshape(32, 32) + 2
        pixels_by_port = {"image": ramp_pixel_values, "frames.0": ramp_pixel_values, "frames.1": ramp_pixel_values + 1}
    if fixture_image_header is None:
        fixture_image_header = fits.Header({"ROWORDER": "TOP-DOWN"})
    with node_result_store.begin_result_stage(
        1, canvas_node_identifier, "output", (), sum(fixture_frame_pixels.nbytes for fixture_frame_pixels in pixels_by_port.values()),
        registered_node_type=registered_node_type,
    ) as fixture_result_stage:
        for fixture_port_name, fixture_frame_pixels in pixels_by_port.items():
            staged_frame_path = fixture_result_stage.staged_result_store.allocate_output_file_path(
                fixture_port_name, f"{fixture_port_name}.fits"
            )
            fits.writeto(staged_frame_path, fixture_frame_pixels, fixture_image_header.copy())
            fixture_result_stage.result_metadata_by_port[fixture_port_name] = PublishedResultMetadata(
                display_value_bounds=display_value_bounds,
                original_pixel_dimensions=fixture_frame_pixels.shape[-2:][::-1],
                member_frame_count=sum(fixture_port_name.startswith("frames.") for fixture_port_name in pixels_by_port)
                if fixture_port_name.startswith("frames.") else 1,
            )
        return PublishedNodeExecutionResult(
            "output", tuple(fixture_result_stage.create_node_reference(fixture_port_name) for fixture_port_name in pixels_by_port)
        )
