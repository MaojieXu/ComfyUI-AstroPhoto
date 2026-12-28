"""Run each registered image node independently with the installed Siril CLI."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.core.config.preferences import RuntimeResourcePreferences
from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.core.resource_budget import ExecutionResourceRequest
from astrophoto.nodes import register_software_bundles
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.preview.frames import open_working_image_pixels
from astrophoto.services.nodes.results import NodeResultStore, PublishedResultMetadata
from astrophoto.services.resources.manager import RuntimeResourceManager
from astrophoto.services.software import SoftwareProgramSnapshot
from astrophoto.storage.nodes.matrices import write_node_image_matrix
from astrophoto_software.siril.adapter import driver, session
from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE


@pytest.fixture(scope="module")
def installed_siril_driver():
    """Provide a validated installed Siril driver or skip when the CLI is unavailable."""
    siril_executable_path = driver.detect_siril_executable()
    if siril_executable_path is None:
        pytest.skip("Siril CLI unavailable; real node outputs not verified")
    runtime_resource_manager = RuntimeResourceManager(RuntimeResourcePreferences())
    runtime_resource_manager.start_resource_monitor()
    with runtime_resource_manager.open_execution_scope(
        ExecutionResourceRequest(
            "test:siril",
            "validation",
            SIRIL_SOFTWARE_BUNDLE.external_program_definition.validation_memory_bytes,
            is_process_required=True,
        )
    ):
        validation_status_name, reported_version_text = driver.validate_siril_executable(siril_executable_path)
    assert validation_status_name == "ready", (
        validation_status_name,
        reported_version_text,
    )
    try:
        with runtime_resource_manager.open_execution_scope(
            ExecutionResourceRequest(
                "test:siril",
                "node",
                SIRIL_SOFTWARE_BUNDLE.external_program_definition.startup_memory_bytes,
                is_process_required=True,
            )
        ):
            yield driver.SirilCommandDriver(siril_executable_path)
    finally:
        session.shutdown_siril_session()
        runtime_resource_manager.close_resource_manager()


def test_public_siril_node_catalog(execute_siril_node):
    """Expose the migrated operations and their derived batch variants."""
    from astrophoto_software.siril.registry import SIRIL_NODE_DEFINITIONS

    for declared_siril_node in SIRIL_NODE_DEFINITIONS:
        assert execute_siril_node(declared_siril_node).frame_operation_commands
    registered_node_ids = [
        registered_node_entry.declared_node_definition.node_type_identifier
        for registered_node_entry in register_software_bundles(SIRIL_SOFTWARE_BUNDLE)
    ]
    assert len(registered_node_ids) == len(set(registered_node_ids)) == 119
    assert sum(not registered_node_id.endswith("Batch") for registered_node_id in registered_node_ids) == 64
    assert {
        "AstroPhotoSirilAutoStretch",
        "AstroPhotoSirilMidtonesTransfer",
        "AstroPhotoSirilRGBComposition",
        "AstroPhotoSirilChannelSplitBatch",
        "AstroPhotoSirilStarRegistration",
        "AstroPhotoSirilImageStack",
    } <= set(registered_node_ids)


def _run_registered_stretch(test_cache_directory, siril_executable_path, **parameter_value_overrides):
    """Publish an isolated RGB frame and consume the registered output.

    Args:
        test_cache_directory: Private result store.
        siril_executable_path: Real or simulated CLI.
        parameter_value_overrides: Widget values for this execution.
    """
    stretch_registration_entry, batch_registration_entry, *_ = register_software_bundles(SIRIL_SOFTWARE_BUNDLE)
    stretch_node_identifier = stretch_registration_entry.declared_node_definition.node_type_identifier
    assert stretch_node_identifier == "AstroPhotoSirilAutoStretch"
    assert batch_registration_entry.declared_node_definition.node_type_identifier == stretch_node_identifier + "Batch"
    node_result_store = NodeResultStore(RuntimeCacheSettings())
    (test_cache_directory / "source").mkdir()
    (test_cache_directory / "stretch").mkdir()
    node_result_store.attach_node_cache(1, "1", test_cache_directory / "source", "Source")
    node_result_store.attach_node_cache(1, "2", test_cache_directory / "stretch", stretch_node_identifier)
    input_frame_pixels = numpy.random.default_rng(42).random((80, 100, 3), dtype=numpy.float32) * 0.1
    with node_result_store.begin_result_stage(1, "1", "output", (), 0, registered_node_type="Source") as source_execution_session:
        input_frame_path = source_execution_session.staged_result_store.allocate_output_file_path("image", "image.npy")
        write_node_image_matrix(input_frame_path, input_frame_pixels)
        source_execution_session.result_metadata_by_port["image"] = PublishedResultMetadata((100, 80))
        source_frame_reference = source_execution_session.create_node_reference("image")
    stretch_execution_result = run_node_operation(
        stretch_registration_entry,
        node_result_store,
        1,
        "2",
        {"image": source_frame_reference, **parameter_value_overrides},
        False,
        configured_external_program=SoftwareProgramSnapshot(siril_executable_path, "test", (0, 0, 0, 0)),
    )
    with node_result_store.acquire_result_path(stretch_execution_result.execution_result_references[0]) as output_frame_path:
        assert output_frame_path.suffix == ".npy"
        with open_working_image_pixels(output_frame_path) as output_frame_pixels:
            assert output_frame_pixels.shape == input_frame_pixels.shape
            assert numpy.isfinite(output_frame_pixels).all()
            assert not numpy.array_equal(input_frame_pixels, output_frame_pixels)
    assert not list(test_cache_directory.rglob("*.fit*"))


def test_default_frame_exchange(tmp_path, installed_siril_driver):
    """Run the default operation through the installed CLI and real cache."""
    _run_registered_stretch(tmp_path, installed_siril_driver.executable_filesystem_path)


def test_unlinked_frame_exchange(tmp_path, monkeypatch):
    """Keep zero values and omit the disabled switch during parameter injection."""

    def run_mock_exchange(
        executable_filesystem_path, exchange_command_lines, *, exchange_directory_path, **exchange_runtime_options
    ):
        """Emulate the CLI within the node workspace.

        Args:
            executable_filesystem_path: Unused executable.
            exchange_command_lines: Commands to check.
            exchange_directory_path: Private FITS workspace.
            exchange_runtime_options: Deadline and cancellation options.
        """
        assert "temp" in exchange_directory_path.parts
        assert "autostretch -2.8 0.0" in exchange_command_lines
        fits.writeto(exchange_directory_path / "result.fit", fits.getdata(exchange_directory_path / "image.fit") * 2)

    monkeypatch.setattr(session, "run_siril_commands", run_mock_exchange)
    _run_registered_stretch(tmp_path, tmp_path / "siril-cli.exe", linked=False, targetbg=0.0)


def test_siril_rgb_composition(tmp_path, installed_siril_driver):
    """Verify three distinct channel planes through rgbcomp and NPY publication."""
    composition_node_identifier = "AstroPhotoSirilRGBComposition"
    composition_registration_entry = next(
        registered_node_entry
        for registered_node_entry in register_software_bundles(SIRIL_SOFTWARE_BUNDLE)
        if registered_node_entry.declared_node_definition.node_type_identifier == composition_node_identifier
    )
    node_result_store = NodeResultStore(RuntimeCacheSettings())
    (tmp_path / "source").mkdir()
    (tmp_path / "composition").mkdir()
    node_result_store.attach_node_cache(1, "1", tmp_path / "source", "Source")
    node_result_store.attach_node_cache(1, "2", tmp_path / "composition", composition_node_identifier)
    expected_rgb_pixels = numpy.random.default_rng(12).random((80, 100, 3), dtype=numpy.float32)
    channel_input_references = {}
    with node_result_store.begin_result_stage(1, "1", "output", (), 0, registered_node_type="Source") as source_execution_session:
        for channel_position_index, channel_port_identifier in enumerate(("red", "green", "blue")):
            input_frame_path = source_execution_session.staged_result_store.allocate_output_file_path(
                channel_port_identifier, channel_port_identifier + ".npy"
            )
            write_node_image_matrix(input_frame_path, expected_rgb_pixels[..., channel_position_index, None])
            source_execution_session.result_metadata_by_port[channel_port_identifier] = PublishedResultMetadata((100, 80))
            channel_input_references[channel_port_identifier] = source_execution_session.create_node_reference(
                channel_port_identifier
            )
    composition_execution_result = run_node_operation(
        composition_registration_entry,
        node_result_store,
        1,
        "2",
        channel_input_references,
        False,
        configured_external_program=SoftwareProgramSnapshot(
            installed_siril_driver.executable_filesystem_path, "test", (0, 0, 0, 0)
        ),
    )
    with node_result_store.acquire_result_path(composition_execution_result.execution_result_references[0]) as output_frame_path:
        assert output_frame_path.suffix == ".npy"
        with open_working_image_pixels(output_frame_path) as output_frame_pixels:
            numpy.testing.assert_array_equal(output_frame_pixels, expected_rgb_pixels)
    assert not list(tmp_path.rglob("*.fit*"))
