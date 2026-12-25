"""Exercise node runtime caches, publication and FITS round trips across the SDK layer."""

from dataclasses import replace

import pytest
from tests.support.nodes.examples import (
    SDK_EXAMPLE_BUNDLE,
    SDK_FRAMES_OUTPUT,
    SDK_IMAGE_OUTPUT,
    SDK_RESULT_OUTPUT,
    SDK_SOURCE_DEFINITION,
    SDK_TRANSFORM_DEFINITION,
    fits_reader_callback,
)

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import HostNodeDefinition, register_software_bundles
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import PublishedNodeReference

registered_example_entries = register_software_bundles(SDK_EXAMPLE_BUNDLE)


@pytest.fixture
def node_result_store(tmp_path):
    """Provide an isolated node result store populated with example cache states.

    Args:
        tmp_path: Temporary data root for the cache directory.
    """
    canvas_result_cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    canvas_result_cache.start_canvas_cache(
        frozenset(
            registered_node_entry.declared_node_definition.node_type_identifier
            for registered_node_entry in registered_example_entries
        )
    )
    canvas_result_cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="SDK",
            nodes=[
                CanvasCacheNodeRecord(
                    id=str(canvas_node_position),
                    name="Test",
                    type=registered_node_entry.declared_node_definition.node_type_identifier,
                )
                for canvas_node_position, registered_node_entry in enumerate(
                    (*registered_example_entries, registered_example_entries[1]),
                    1,
                )
            ],
        )
    )
    yield canvas_result_cache.node_result_store
    canvas_result_cache.close_canvas_cache()


def test_trial_chain_formal_reuse_and_batch(node_result_store):
    def run_fixture_operation(
        node_ordinal_index: int,
        is_preview_execution: bool = True,
        **fixture_operation_arguments: object,
    ) -> PublishedNodeExecutionResult:
        """Execute one registered fixture node through the shared node operation.

        Args:
            node_ordinal_index: One-based fixture registration position to run.
            is_preview_execution: Whether the run publishes a preview result.
            fixture_operation_arguments: Input and parameter values supplied to the node.

        Returns:
            Published node execution result for the fixture operation.
        """
        return run_node_operation(
            registered_example_entries[1 if node_ordinal_index == 4 else node_ordinal_index - 1],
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
    assert run_node_operation(registered_example_entries[0], node_result_store, 1, "1", {}, True) == formal_source_result
    formal_multiply_result = run_fixture_operation(
        2,
        False,
        image=formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT),
    )
    assert (
        run_node_operation(
            registered_example_entries[1],
            node_result_store,
            1,
            "2",
            {"image": formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)},
            True,
        )
        == formal_multiply_result
    )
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
    published_sequence_references = formal_batch_result.resolve_output_port(
        registered_example_entries[2].registered_output_ports[0]
    )
    assert isinstance(published_sequence_references, tuple) and len(published_sequence_references) == 2
    for member_ordinal_index, published_member_reference in enumerate(published_sequence_references):
        with node_result_store.acquire_result_path(published_member_reference) as leased_result_path:
            assert fits_reader_callback(leased_result_path)[0][0, 0] == (2 + member_ordinal_index) * 2
    published_full_image = formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)
    assert isinstance(published_full_image, PublishedNodeReference)
    with pytest.raises(ValueError, match="canvas"):
        run_fixture_operation(
            2,
            image=replace(published_full_image, target_canvas_identifier=99),
        )


def test_trial_and_formal_execute_independently_on_same_grid(node_result_store):
    formal_source_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    multiply_operation_parameters = {"image": formal_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)}
    recorded_backend_inputs = []
    transform_node_registration = registered_example_entries[1]

    def record_transform_backend(node_execution_context):
        """Record the backend input path and delegate to the transform fixture.

        Args:
            node_execution_context: Node context supplied to the backend call.
        """
        recorded_backend_inputs.append(
            node_execution_context[SDK_TRANSFORM_DEFINITION.declared_input_ports[0]]
        )
        SDK_TRANSFORM_DEFINITION.execution_backend_callback(node_execution_context)

    recorded_node_registration = replace(
        transform_node_registration,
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
        assert recorded_backend_inputs == [leased_result_path, leased_result_path]
    with (
        node_result_store.acquire_result_path(
            trial_execution_result.execution_result_references[0],
            is_formal_lease=False,
        ) as first_leased_path,
        node_result_store.acquire_result_path(formal_execution_result.execution_result_references[0]) as second_leased_path,
    ):
        trial_pixel_values, trial_header_values = fits_reader_callback(first_leased_path)
        formal_pixel_values, formal_header_values = fits_reader_callback(second_leased_path)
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
    assert len(recorded_backend_inputs) == 2


def test_failed_batch_keeps_complete_generation(node_result_store):
    formal_source_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    batch_operation_parameters = {"image": formal_source_result.resolve_output_port(SDK_FRAMES_OUTPUT)}
    initial_batch_result = run_node_operation(
        registered_example_entries[2],
        node_result_store,
        1,
        "3",
        batch_operation_parameters,
        False,
    )
    backend_call_count = 0

    def report_second_frame_error(node_execution_context):
        """Raise on the second batch member before delegating the first member.

        Args:
            node_execution_context: Node context supplied to the batch backend.
        """
        nonlocal backend_call_count
        backend_call_count += 1
        if backend_call_count == 2:
            raise RuntimeError("second member")
        SDK_TRANSFORM_DEFINITION.execution_backend_callback(node_execution_context)

    failing_batch_registration = replace(
        registered_example_entries[2],
        declared_node_definition=replace(
            registered_example_entries[2].declared_node_definition,
            execution_backend_callback=report_second_frame_error,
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
            registered_example_entries[2],
            node_result_store,
            1,
            "3",
            batch_operation_parameters,
            False,
        )
        == initial_batch_result
    )


def test_trial_invalidated_when_reused_formal_disappears(node_result_store):
    formal_source_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        False,
    )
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
            registered_example_entries[0],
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
            registered_example_entries[0],
            node_result_store,
            1,
            "1",
            {},
            True,
            is_readonly_execution=True,
        )
    assert node_result_store.used_cache_bytes == 0
    formal_execution_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    assert (
        run_node_operation(
            registered_example_entries[0],
            node_result_store,
            1,
            "1",
            {},
            True,
            is_readonly_execution=True,
        )
        == formal_execution_result
    )


def test_queued_source_cannot_replace_another_type(tmp_path):
    canvas_result_cache = CanvasResultCache(
        tmp_path,
        RuntimeCacheSettings(minimum_free_bytes=0),
    )
    canvas_result_cache.start_canvas_cache(
        frozenset(
            registered_node_entry.declared_node_definition.node_type_identifier
            for registered_node_entry in registered_example_entries
        )
    )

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

    try:
        assert apply_canvas_node_type(SDK_SOURCE_DEFINITION) == apply_canvas_node_type(SDK_TRANSFORM_DEFINITION) == 1
        node_result_store = canvas_result_cache.node_result_store
        original_source_result = run_node_operation(
            registered_example_entries[0],
            node_result_store,
            1,
            "2",
            {},
            False,
        )
        source_operation_inputs = {"image": original_source_result.resolve_output_port(SDK_IMAGE_OUTPUT)}
        current_transform_result = run_node_operation(
            registered_example_entries[1],
            node_result_store,
            1,
            "1",
            source_operation_inputs,
            False,
        )
        used_cache_byte_count = node_result_store.used_cache_bytes
        with pytest.raises(RuntimeError, match="type changed"):
            run_node_operation(
                registered_example_entries[0],
                node_result_store,
                1,
                "1",
                {},
                False,
            )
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
        assert node_result_store.used_cache_bytes == used_cache_byte_count
        assert (
            run_node_operation(
                registered_example_entries[1],
                node_result_store,
                1,
                "1",
                source_operation_inputs,
                False,
            )
            == current_transform_result
        )
        assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))
    finally:
        canvas_result_cache.close_canvas_cache()


def test_source_reclaims_only_idle_trial_at_publish(node_result_store):
    trial_execution_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        True,
    )
    # Three 32x32 float FITS files, one header and two data blocks each.
    cache_limit_bytes_value = 3 * 3 * 2880
    node_result_store.runtime_cache_settings = RuntimeCacheSettings(
        cache_limit_bytes=cache_limit_bytes_value,
        minimum_free_bytes=0,
    )
    with node_result_store.acquire_result_path(
        trial_execution_result.resolve_output_port(SDK_IMAGE_OUTPUT),
        is_formal_lease=False,
    ) as leased_result_path:
        with pytest.raises(OSError, match="Insufficient"):
            run_node_operation(
                registered_example_entries[0],
                node_result_store,
                1,
                "1",
                {},
                False,
            )
        assert leased_result_path.is_file()
    formal_source_result = run_node_operation(
        registered_example_entries[0],
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    assert formal_source_result.result_publication_kind == "output"
    assert not leased_result_path.exists()
    assert node_result_store.used_cache_bytes == cache_limit_bytes_value
