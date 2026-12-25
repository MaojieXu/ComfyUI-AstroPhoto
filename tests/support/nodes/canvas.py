"""Run independent resource declarations in an isolated application canvas."""

import numpy
from astropy.io import fits

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.resources import run_resource_operation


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
    """Bind fixture IDs to stable canvas positions and optional downstream nodes.

    Args:
        isolated_host_application: Isolated application whose canvas cache receives the fixture.
        managed_media_bundle: Media library binding used by resource execution.
        node_registrations_by_identifier: Mapping from fixture node identifiers to registrations.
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
    fixture_node_locations = [
        str(fixture_location_index)
        for fixture_location_index in range(1, len(all_fixture_entries) + 1)
    ]
    node_cache_service = isolated_host_application.canvas_result_cache
    canvas_scope_identifier = node_cache_service.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="Resource Fixture",
            nodes=[
                CanvasCacheNodeRecord(
                    id=fixture_node_location,
                    name=resolved_registration_record.declared_node_definition.display_title_text.english_text_value,
                    type=resolved_registration_record.declared_node_definition.node_type_identifier,
                )
                for fixture_node_location, resolved_registration_record in zip(
                    fixture_node_locations,
                    all_fixture_entries,
                    strict=True,
                )
            ],
        )
    ).scope_canvas_identifier
    assert canvas_scope_identifier is not None
    canvas_positions_by_node_identifier = {
        fixture_node_identifier: fixture_node_locations[entry_position_index]
        for entry_position_index, (
            fixture_node_identifier,
            _,
        ) in enumerate(ordered_fixture_entries)
    }
    extra_node_locations = fixture_node_locations[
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
            canvas_positions_by_node_identifier[registered_node_identifier],
            resource_parameter_values,
            is_trial_execution,
            lambda: None,
            workflow_prompt_identifier,
        )

    return (
        run_registered_resource,
        node_cache_service.node_result_store,
        canvas_scope_identifier,
        canvas_positions_by_node_identifier,
        extra_node_locations,
    )
