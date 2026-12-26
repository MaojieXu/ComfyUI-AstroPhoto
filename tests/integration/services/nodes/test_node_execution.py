"""Exercise node runtime caches, publication and FITS round trips across the SDK layer."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from tests.support.nodes.examples import (
    SDK_EXAMPLE_BUNDLE,
    SDK_FRAMES_OUTPUT,
    SDK_IMAGE_INPUT,
    SDK_IMAGE_OUTPUT,
    SDK_RESULT_OUTPUT,
    SDK_SOURCE_DEFINITION,
    SDK_TRANSFORM_DEFINITION,
    fits_reader_callback,
)

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.core.constants import FITS_BLOCK_SIZE_BYTES
from astrophoto.nodes import ExternalProgramDefinition, HostNodeDefinition, NodeExecutionContext, NodeInputPort, register_software_bundles
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference
from astrophoto.services.software import SoftwareProgramSnapshot

source_node_registration, multiply_node_registration, batch_node_registration = register_software_bundles(SDK_EXAMPLE_BUNDLE)
CANVAS_NODE_REGISTRATIONS = (source_node_registration, multiply_node_registration, batch_node_registration, multiply_node_registration)
REFERENCE_SEQUENCE_INPUT = NodeInputPort.create_sequence_input("references", port_display_label=SDK_FRAMES_OUTPUT.port_display_label)


@pytest.fixture
def canvas_result_cache(tmp_path: Path) -> Iterator[CanvasResultCache]:
    """Start the SDK cache before each scenario and release it even if setup fails.

    Args:
        tmp_path: Temporary data root for the cache directory.
    """
    isolated_canvas_cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    isolated_canvas_cache.start_canvas_cache(
        frozenset(
            registered_node_entry.declared_node_definition.node_type_identifier for registered_node_entry in CANVAS_NODE_REGISTRATIONS
        )
    )
    try:
        yield isolated_canvas_cache
    finally:
        isolated_canvas_cache.close_canvas_cache()


@pytest.fixture
def node_result_store(canvas_result_cache: CanvasResultCache) -> NodeResultStore:
    """Bind the default example nodes in canvas order.

    Args:
        canvas_result_cache: Started cache for the SDK registrations.
    """
    canvas_result_cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="SDK",
            nodes=[
                CanvasCacheNodeRecord(
                    id=str(canvas_node_position),
                    name="Test",
                    type=registered_node_entry.declared_node_definition.node_type_identifier,
                )
                for canvas_node_position, registered_node_entry in enumerate(CANVAS_NODE_REGISTRATIONS, 1)
            ],
        )
    )
    return canvas_result_cache.node_result_store


@pytest.fixture
def formal_source_result(node_result_store: NodeResultStore) -> PublishedNodeExecutionResult:
    """Publish the example image and two source frames.

    Args:
        node_result_store: Isolated result store for the default SDK canvas.
    """
    return run_node_operation(source_node_registration, node_result_store, 1, "1", {}, False)


def test_file_node_uses_configured_executable_path_once_per_publication(node_result_store, tmp_path):
    """Pass the validated program path to the driver factory only on a cache miss."""
    received_executable_paths: list[Path] = []
    external_program_definition = ExternalProgramDefinition(
        download_location_url="https://example.invalid/",
        program_detection_callback=lambda: None,
        program_validation_callback=lambda executable_file_path: ("ready", "1.0"),
        program_creation_callback=received_executable_paths.append,
    )
    external_source_registration = replace(
        source_node_registration,
        software_bundle_definition=replace(SDK_EXAMPLE_BUNDLE, external_program_definition=external_program_definition),
    )
    configured_program_snapshot = SoftwareProgramSnapshot(tmp_path / "example.exe", "1.0", (1, 2, 3, 4))
    with pytest.raises(ValueError, match="External program is not configured"):
        run_node_operation(external_source_registration, node_result_store, 1, "1", {}, False)
    for is_preview_execution in (False, True):
        run_node_operation(
            external_source_registration,
            node_result_store,
            1,
            "1",
            {},
            is_preview_execution,
            configured_external_program=configured_program_snapshot,
        )
    assert received_executable_paths == [configured_program_snapshot.executable_file_path]


def test_trial_chain_formal_reuse_and_batch(node_result_store):
    def run_fixture_operation(
        node_ordinal_index: int,
        is_preview_execution: bool = True,
        **fixture_operation_arguments: object,
    ) -> PublishedNodeExecutionResult:
        """Execute one registered fixture node through the shared node operation.

        Args:
            node_ordinal_index: One-based position of the node on the fixture canvas.
            is_preview_execution: Whether the run publishes a preview result.
            fixture_operation_arguments: Input and parameter values supplied to the node.

        Returns:
            Published node execution result for the fixture operation.
        """
        return run_node_operation(
            CANVAS_NODE_REGISTRATIONS[node_ordinal_index - 1],
            node_result_store,
            1,
            str(node_ordinal_index),
            fixture_operation_arguments,
            is_preview_execution,
        )

    trial_execution_result = run_fixture_operation(1)
    first_multiply_result = run_fixture_operation(
        2,
        image=trial_execution_result.resolve_output_port(SDK_IMAGE_OUTPUT),
    )
    second_multiply_result = run_fixture_operation(
        4,
        image=first_multiply_result.resolve_output_port(SDK_RESULT_OUTPUT),
    )
    with node_result_store.acquire_result_path(
        second_multiply_result.resolve_output_port(SDK_RESULT_OUTPUT),
        is_formal_lease=False,
    ) as leased_result_path:
        stored_pixel_values, stored_header_values = fits_reader_callback(leased_result_path)
        assert stored_pixel_values.shape == (32, 32)
        assert stored_header_values["ROWORDER"] == "TOP-DOWN"
    with pytest.raises(RuntimeError):
        run_fixture_operation(
            2,
            False,
            image=trial_execution_result.resolve_output_port(SDK_IMAGE_OUTPUT),
        )
    formal_source_result = run_fixture_operation(1, False)
    assert run_fixture_operation(1) == formal_source_result
    formal_multiply_result = run_fixture_operation(
        2,
        False,
        image=formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT),
    )
    assert run_fixture_operation(2, image=formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)) == formal_multiply_result
    alternate_multiply_result = run_fixture_operation(
        2,
        image=formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT),
        factor=3,
    )
    with node_result_store.acquire_result_path(
        alternate_multiply_result.resolve_output_port(SDK_RESULT_OUTPUT),
        is_formal_lease=False,
    ) as leased_result_path:
        assert fits_reader_callback(leased_result_path)[0].shape == (32, 32)
    with node_result_store.acquire_result_path(formal_multiply_result.resolve_output_port(SDK_RESULT_OUTPUT)) as leased_result_path:
        assert fits_reader_callback(leased_result_path)[0].shape == (32, 32)
    formal_batch_result = run_fixture_operation(
        3,
        False,
        image=formal_source_result.resolve_output_port(SDK_FRAMES_OUTPUT),
    )
    published_sequence_references = formal_batch_result.resolve_output_port(batch_node_registration.registered_output_ports[0])
    assert isinstance(published_sequence_references, tuple) and len(published_sequence_references) == 2
    for member_ordinal_index, published_member_reference in enumerate(published_sequence_references):
        with node_result_store.acquire_result_path(published_member_reference) as leased_result_path:
            assert fits_reader_callback(leased_result_path)[0][0, 0] == (2 + member_ordinal_index) * 2
    published_image_reference = formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)
    assert isinstance(published_image_reference, PublishedNodeReference)
    with pytest.raises(ValueError, match="canvas"):
        run_fixture_operation(
            2,
            image=replace(published_image_reference, target_canvas_identifier=99),
        )


def test_trial_frame_uses_original_index_in_reordered_batch(node_result_store, formal_source_result):
    """Select frame zero from the second input position and retain its source metadata."""
    ordered_frame_references = formal_source_result.resolve_output_port(SDK_FRAMES_OUTPUT)
    assert isinstance(ordered_frame_references, tuple)
    reversed_frame_references = ordered_frame_references[::-1]
    for invalid_frame_index in (False, -2, "0"):
        with pytest.raises(ValueError, match="Invalid Batch trial frame"):
            run_node_operation(
                batch_node_registration,
                node_result_store,
                1,
                "3",
                {"image": reversed_frame_references, "astrophoto_frame": invalid_frame_index},
                True,
            )
    trial_batch_result = run_node_operation(
        batch_node_registration, node_result_store, 1, "3", {"image": reversed_frame_references, "astrophoto_frame": 0}, True
    )
    (selected_frame_reference,) = trial_batch_result.execution_result_references
    assert selected_frame_reference.output_port_identifier == "result.0"
    assert node_result_store.read_result_metadata(selected_frame_reference).member_frame_count == 2
    with node_result_store.acquire_result_path(selected_frame_reference, is_formal_lease=False) as selected_frame_path:
        assert fits_reader_callback(selected_frame_path)[0][0, 0] == 4
    with pytest.raises(ValueError, match="Batch trial frame is unavailable"):
        run_node_operation(
            batch_node_registration, node_result_store, 1, "3", {"image": reversed_frame_references[:1], "astrophoto_frame": 0}, True
        )


def test_batch_keeps_an_independent_sequence_port_in_input_order(node_result_store, formal_source_result):
    """Only the batch source advances. The other port receives its entire ordered sequence."""
    recorded_input_paths: list[Path] = []
    recorded_sequence_paths: list[tuple[Path, ...]] = []

    def record_batch_inputs(node_execution_context: NodeExecutionContext) -> None:
        """Record the frame path and reference sequence before multiplying the frame.

        Args:
            node_execution_context: Working frame and fixed reference sequence.
        """
        recorded_input_paths.append(node_execution_context[SDK_IMAGE_INPUT])
        recorded_sequence_paths.append(node_execution_context[REFERENCE_SEQUENCE_INPUT])
        SDK_TRANSFORM_DEFINITION.execution_backend_callback(node_execution_context)

    batch_with_references = replace(
        batch_node_registration,
        declared_node_definition=replace(
            batch_node_registration.declared_node_definition,
            declared_input_ports=(SDK_IMAGE_INPUT, REFERENCE_SEQUENCE_INPUT),
            execution_backend_callback=record_batch_inputs,
        ),
    )
    ordered_frame_references = formal_source_result.resolve_output_port(SDK_FRAMES_OUTPUT)
    assert isinstance(ordered_frame_references, tuple)
    run_node_operation(
        batch_with_references,
        node_result_store,
        1,
        "3",
        {"image": ordered_frame_references, "references": ordered_frame_references[::-1]},
        False,
    )
    assert len(recorded_input_paths) == 2
    assert recorded_input_paths[0] != recorded_input_paths[1]
    assert recorded_sequence_paths == [tuple(reversed(recorded_input_paths))] * 2


def test_trial_and_formal_execute_independently_on_same_grid(node_result_store, formal_source_result):
    multiply_operation_parameters = {"image": formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)}
    recorded_input_paths: list[Path] = []

    def record_transform_backend(node_execution_context: NodeExecutionContext) -> None:
        """Record the backend input path and delegate to the transform fixture.

        Args:
            node_execution_context: Node context supplied to the backend call.
        """
        recorded_input_paths.append(node_execution_context[SDK_IMAGE_INPUT])
        SDK_TRANSFORM_DEFINITION.execution_backend_callback(node_execution_context)

    recorded_node_registration = replace(
        multiply_node_registration,
        declared_node_definition=replace(
            SDK_TRANSFORM_DEFINITION,
            execution_backend_callback=record_transform_backend,
        ),
    )
    trial_execution_result = run_node_operation(
        recorded_node_registration,
        node_result_store,
        1,
        "2",
        multiply_operation_parameters,
        True,
    )
    formal_execution_result = run_node_operation(
        recorded_node_registration,
        node_result_store,
        1,
        "2",
        multiply_operation_parameters,
        False,
    )
    assert trial_execution_result.result_publication_kind == "preview" and formal_execution_result.result_publication_kind == "output"
    with node_result_store.acquire_result_path(formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)) as leased_result_path:
        assert recorded_input_paths == [leased_result_path, leased_result_path]
    with (
        node_result_store.acquire_result_path(
            trial_execution_result.execution_result_references[0],
            is_formal_lease=False,
        ) as trial_result_path,
        node_result_store.acquire_result_path(formal_execution_result.execution_result_references[0]) as formal_result_path,
    ):
        trial_pixel_values, trial_header_values = fits_reader_callback(trial_result_path)
        formal_pixel_values, formal_header_values = fits_reader_callback(formal_result_path)
        assert trial_pixel_values.shape == formal_pixel_values.shape == (32, 32)
        assert (trial_pixel_values == formal_pixel_values).all()
        for metadata_key_name in ("BITPIX", "NAXIS1", "NAXIS2", "ROWORDER"):
            assert trial_header_values[metadata_key_name] == formal_header_values[metadata_key_name]
    assert (
        run_node_operation(
            recorded_node_registration,
            node_result_store,
            1,
            "2",
            multiply_operation_parameters,
            True,
        )
        == formal_execution_result
    )
    assert len(recorded_input_paths) == 2


def test_failed_batch_keeps_complete_generation(node_result_store, formal_source_result):
    batch_operation_parameters = {"image": formal_source_result.resolve_output_port(SDK_FRAMES_OUTPUT)}
    initial_batch_result = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "3",
        batch_operation_parameters,
        False,
    )
    backend_call_count = 0

    def raise_second_frame_error(node_execution_context: NodeExecutionContext) -> None:
        """Run the first batch member and raise before writing the second.

        Args:
            node_execution_context: Node context supplied to the batch backend.
        """
        nonlocal backend_call_count
        backend_call_count += 1
        if backend_call_count == 2:
            raise RuntimeError("second member")
        SDK_TRANSFORM_DEFINITION.execution_backend_callback(node_execution_context)

    failing_batch_registration = replace(
        batch_node_registration,
        declared_node_definition=replace(
            batch_node_registration.declared_node_definition,
            execution_backend_callback=raise_second_frame_error,
        ),
    )
    with pytest.raises(RuntimeError, match="second member"):
        run_node_operation(
            failing_batch_registration,
            node_result_store,
            1,
            "3",
            dict(batch_operation_parameters, factor=3),
            False,
        )
    assert (
        run_node_operation(
            batch_node_registration,
            node_result_store,
            1,
            "3",
            batch_operation_parameters,
            False,
        )
        == initial_batch_result
    )


def test_trial_invalidated_when_reused_formal_disappears(node_result_store, formal_source_result):
    cached_fingerprint_stamp = node_result_store.calculate_input_fingerprint(
        1,
        "1",
        "preview",
        (2,),
        registered_node_type=SDK_SOURCE_DEFINITION.node_type_identifier,
    )
    with node_result_store.acquire_result_path(formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)) as leased_result_path:
        pass
    leased_result_path.unlink()
    assert (
        node_result_store.calculate_input_fingerprint(
            1,
            "1",
            "preview",
            (2,),
            registered_node_type=SDK_SOURCE_DEFINITION.node_type_identifier,
        )
        != cached_fingerprint_stamp
    )
    assert (
        run_node_operation(
            source_node_registration,
            node_result_store,
            1,
            "1",
            {},
            True,
        ).result_publication_kind
        == "preview"
    )


def test_readonly_resource_preview_can_only_reuse_formal_image_result(node_result_store):
    with pytest.raises(ValueError, match="Run the upstream"):
        run_node_operation(
            source_node_registration,
            node_result_store,
            1,
            "1",
            {},
            True,
            is_readonly_execution=True,
        )
    assert node_result_store.used_cache_bytes == 0
    formal_execution_result = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    assert (
        run_node_operation(
            source_node_registration,
            node_result_store,
            1,
            "1",
            {},
            True,
            is_readonly_execution=True,
        )
        == formal_execution_result
    )


def test_queued_source_cannot_replace_another_type(canvas_result_cache):
    def apply_canvas_node_type(candidate_node_definition: HostNodeDefinition) -> int | None:
        """Synchronize one candidate node type into the canvas cache snapshot.

        Args:
            candidate_node_definition: Node definition owning the active node type.

        Returns:
            Synchronized canvas cache scope identifier.
        """
        return canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="SDK",
                nodes=[
                    CanvasCacheNodeRecord(
                        id="1",
                        name="Same",
                        type=candidate_node_definition.node_type_identifier,
                    ),
                    CanvasCacheNodeRecord(
                        id="2",
                        name="Source",
                        type=SDK_SOURCE_DEFINITION.node_type_identifier,
                    ),
                ],
            )
        ).scope_canvas_identifier

    assert apply_canvas_node_type(SDK_SOURCE_DEFINITION) == apply_canvas_node_type(SDK_TRANSFORM_DEFINITION) == 1
    node_result_store = canvas_result_cache.node_result_store
    original_source_result = run_node_operation(source_node_registration, node_result_store, 1, "2", {}, False)
    multiply_operation_inputs = {"image": original_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)}
    current_transform_result = run_node_operation(multiply_node_registration, node_result_store, 1, "1", multiply_operation_inputs, False)
    initial_cache_bytes = node_result_store.used_cache_bytes
    with pytest.raises(RuntimeError, match="type changed"):
        run_node_operation(source_node_registration, node_result_store, 1, "1", {}, False)
    with pytest.raises(RuntimeError, match="type changed"):
        with node_result_store.begin_result_stage(
            1,
            "1",
            "output",
            (),
            0,
            registered_node_type=SDK_SOURCE_DEFINITION.node_type_identifier,
        ):
            pytest.fail("Stale writer admitted")
    assert node_result_store.used_cache_bytes == initial_cache_bytes
    assert (
        run_node_operation(multiply_node_registration, node_result_store, 1, "1", multiply_operation_inputs, False)
        == current_transform_result
    )
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_source_reclaims_only_idle_trial_at_publish(node_result_store):
    trial_execution_result = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        True,
    )
    # Three 32x32 float FITS files, one header and two data blocks each.
    publication_size_bytes = 3 * 3 * FITS_BLOCK_SIZE_BYTES
    node_result_store.runtime_cache_settings = RuntimeCacheSettings(
        cache_limit_bytes=publication_size_bytes,
        minimum_free_bytes=0,
    )
    with node_result_store.acquire_result_path(
        trial_execution_result.resolve_output_port(SDK_IMAGE_OUTPUT),
        is_formal_lease=False,
    ) as leased_result_path:
        with pytest.raises(OSError, match="Insufficient"):
            run_node_operation(
                source_node_registration,
                node_result_store,
                1,
                "1",
                {},
                False,
            )
        assert leased_result_path.is_file()
    formal_source_result = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    assert formal_source_result.result_publication_kind == "output"
    assert not leased_result_path.exists()
    assert node_result_store.used_cache_bytes == publication_size_bytes
