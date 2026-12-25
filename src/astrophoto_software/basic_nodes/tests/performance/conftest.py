"""Run registered nodes against an isolated NodeResults cache."""

from collections.abc import Mapping, Sequence

import numpy
import pytest
from astropy.io import fits

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import register_software_bundles
from astrophoto.services.nodes.cache import (
    CanvasCacheNodeRecord,
    CanvasCacheSnapshotRecord,
    CanvasResultCache,
)
from astrophoto.services.nodes.execution import (
    PublishedNodeExecutionResult,
    run_node_operation,
)
from astrophoto.services.nodes.results import (
    PublishedNodeReference,
    PublishedResultMetadata,
)
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE


class RegisteredNodeBenchmarkRunner:
    """Execute registered nodes against an isolated benchmark canvas and result cache."""

    def __init__(self, cache_root_path):
        """Create an isolated benchmark canvas for all registered Basic Nodes.

        Args:
            cache_root_path: Temporary root directory for cached benchmark results.
        """
        self.registered_entries_by_type = {
            registered_node_entry.declared_node_definition.node_type_identifier: registered_node_entry
            for registered_node_entry in register_software_bundles(BASIC_NODES_BUNDLE)
        }
        self.canvas_node_identifiers_by_type = {
            registered_node_type_identifier: str(node_identifier_index)
            for node_identifier_index, registered_node_type_identifier in enumerate(
                self.registered_entries_by_type, 2
            )
        }
        registered_node_types = (
            "FixtureSource",
            *self.registered_entries_by_type,
        )
        self.canvas_result_cache = CanvasResultCache(
            cache_root_path,
            RuntimeCacheSettings(minimum_free_bytes=0),
        )
        self.canvas_result_cache.start_canvas_cache(
            frozenset(registered_node_types)
        )
        canvas_node_records = [
            CanvasCacheNodeRecord(id="1", name="Inputs", type="FixtureSource")
        ]
        canvas_node_records.extend(
            CanvasCacheNodeRecord(
                id=canvas_node_identifier,
                name=registered_node_type_identifier,
                type=registered_node_type_identifier,
            )
            for (
                registered_node_type_identifier,
                canvas_node_identifier,
            ) in self.canvas_node_identifiers_by_type.items()
        )
        self.canvas_scope_identifier = self.canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="Test", nodes=canvas_node_records)
        ).scope_canvas_identifier
        assert self.canvas_scope_identifier is not None
        self.node_result_store = self.canvas_result_cache.node_result_store

    def close_canvas_cache(self):
        """Release the benchmark canvas and its cached result files."""
        self.canvas_result_cache.close_canvas_cache()

    def publish_fixture_images(
        self,
        fixture_arrays_by_input_name: Mapping[
            str, numpy.ndarray | Sequence[numpy.ndarray]
        ],
        *,
        row_orders_by_port: Mapping[str, str] | None = None,
        exposure_seconds_by_port: Mapping[str, float] | None = None,
        display_ranges_by_port: Mapping[str, tuple[float, float]] | None = None,
    ) -> dict[
        str, PublishedNodeReference | tuple[PublishedNodeReference, ...]
    ]:
        """Publish fixture images as a source result and return generated references.

        Args:
            fixture_arrays_by_input_name: Float32 image arrays or ordered frame sequences by input name.
            row_orders_by_port: Optional FITS ROWORDER values keyed by output port name.
            exposure_seconds_by_port: Optional exposure second values keyed by output port name.
            display_ranges_by_port: Optional display value bounds keyed by output port name.

        Returns:
            Published node references keyed by input name, or reference tuples for sequences.
        """
        staged_image_ports = []
        for image_port_name, image_input_value in fixture_arrays_by_input_name.items():
            if isinstance(image_input_value, numpy.ndarray):
                staged_image_ports.append(
                    (image_port_name, image_input_value, 1)
                )
            else:
                sequence_frame_arrays = tuple(image_input_value)
                staged_image_ports.extend(
                    (
                        f"{image_port_name}.{sequence_frame_index}",
                        sequence_frame_pixels,
                        len(sequence_frame_arrays),
                    )
                    for sequence_frame_index, sequence_frame_pixels in enumerate(
                        sequence_frame_arrays
                    )
                )
        total_image_bytes = sum(
            fixture_image_pixels.nbytes
            for _, fixture_image_pixels, _ in staged_image_ports
        )
        with self.node_result_store.begin_result_stage(
            self.canvas_scope_identifier,
            "1",
            "output",
            (),
            total_image_bytes,
            registered_node_type="FixtureSource",
        ) as published_result_stage:
            for (
                image_port_name,
                fixture_image_pixels,
                member_frame_count,
            ) in staged_image_ports:
                result_file_path = published_result_stage.staged_result_store.allocate_output_file_path(
                    image_port_name, image_port_name + ".fits"
                )
                fits_header_values = fits.Header(
                    {
                        "ROWORDER": (row_orders_by_port or {}).get(
                            image_port_name, "TOP-DOWN"
                        ),
                        "EXPTIME": (exposure_seconds_by_port or {}).get(
                            image_port_name, 30.0
                        ),
                        "BUNIT": "adu",
                    }
                )
                float32_image_pixels = numpy.asarray(
                    fixture_image_pixels, dtype=numpy.float32
                )
                fits.writeto(
                    result_file_path,
                    float32_image_pixels,
                    fits_header_values,
                )
                published_result_stage.result_metadata_by_port[
                    result_file_path.stem
                ] = PublishedResultMetadata(
                    original_pixel_dimensions=(
                        float32_image_pixels.shape[-1],
                        float32_image_pixels.shape[-2],
                    ),
                    display_value_bounds=(display_ranges_by_port or {}).get(
                        image_port_name
                    ),
                    member_frame_count=member_frame_count,
                )
        published_references_by_port = {}
        for image_port_name, image_input_value in fixture_arrays_by_input_name.items():
            if isinstance(image_input_value, numpy.ndarray):
                published_references_by_port[
                    image_port_name
                ] = published_result_stage.create_node_reference(
                    image_port_name
                )
            else:
                published_references_by_port[image_port_name] = tuple(
                    published_result_stage.create_node_reference(
                        f"{image_port_name}.{sequence_frame_index}"
                    )
                    for sequence_frame_index in range(
                        len(image_input_value)
                    )
                )
        return published_references_by_port

    def run_registered_node(
        self,
        registered_node_identifier: str,
        supplied_input_values: Mapping[str, object],
        *,
        is_preview_execution: bool = False,
        sequence_frame_index: int | None = None,
    ) -> PublishedNodeExecutionResult:
        """Execute one registered node on the isolated benchmark canvas.

        Args:
            registered_node_identifier: ComfyUI node type identifier to execute.
            supplied_input_values: Input and parameter values keyed by declaration name.
            is_preview_execution: Whether the execution is an isolated preview trial.
            sequence_frame_index: Optional frame index supplied for sequence execution.

        Returns:
            Published node execution result produced by the node operation.
        """
        runtime_input_values = dict(supplied_input_values)
        if sequence_frame_index is not None:
            runtime_input_values["astrophoto_frame"] = sequence_frame_index
        return run_node_operation(
            self.registered_entries_by_type[registered_node_identifier],
            self.node_result_store,
            self.canvas_scope_identifier,
            self.canvas_node_identifiers_by_type[
                registered_node_identifier
            ],
            runtime_input_values,
            is_preview_execution,
        )

    def resolve_output_references(
        self,
        registered_node_identifier: str,
        published_node_execution_result: PublishedNodeExecutionResult,
        output_port_identifier: str = "result",
    ) -> tuple[PublishedNodeReference, ...]:
        """Resolve one published node output as an ordered reference tuple.

        Args:
            registered_node_identifier: ComfyUI node type identifier.
            published_node_execution_result: Result containing resolved output values.
            output_port_identifier: Output port identifier to resolve.

        Returns:
            Tuple of published node references for the requested output port.
        """
        output_port_definition = next(
            candidate_output_port
            for candidate_output_port in self.registered_entries_by_type[
                registered_node_identifier
            ].registered_output_ports
            if candidate_output_port.node_port_identifier == output_port_identifier
        )
        resolved_output_value = (
            published_node_execution_result.resolve_output_port(
                output_port_definition
            )
        )
        return (
            resolved_output_value
            if isinstance(resolved_output_value, tuple)
            else (resolved_output_value,)
        )

    def read_published_result(
        self,
        published_node_reference: PublishedNodeReference,
        *,
        is_formal_lease: bool,
    ):
        """Read pixels and headers from one published benchmark result.

        Args:
            published_node_reference: Published result reference to lease and read.
            is_formal_lease: Whether the result must be acquired as a formal publication.

        Returns:
            Float32 pixel array and FITS header read from the leased file.
        """
        with self.node_result_store.acquire_result_path(
            published_node_reference,
            is_formal_lease=is_formal_lease,
        ) as result_file_path:
            stored_image_pixels, stored_header_values = fits.getdata(
                result_file_path, header=True, memmap=False
            )
        return numpy.asarray(stored_image_pixels), stored_header_values


@pytest.fixture
def node_runner_fixture(tmp_path):
    """Provide a benchmark runner bound to a temporary isolated result cache.

    Args:
        tmp_path: Pytest temporary directory used as the isolated cache root.

    Yields:
        RegisteredNodeBenchmarkRunner that releases its canvas on teardown.
    """
    benchmark_runner_instance = RegisteredNodeBenchmarkRunner(tmp_path)
    try:
        yield benchmark_runner_instance
    finally:
        benchmark_runner_instance.close_canvas_cache()
