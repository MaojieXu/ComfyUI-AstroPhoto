"""Run registered nodes against an isolated canvas cache."""

from collections.abc import Mapping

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

    def __init__(self, canvas_result_cache: CanvasResultCache):
        """Create an isolated benchmark canvas for all registered Basic Nodes.

        Args:
            canvas_result_cache: Isolated cache owned and closed by the fixture.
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
        canvas_result_cache.start_canvas_cache(frozenset(registered_node_types))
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
        self.canvas_scope_identifier = canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="Test", nodes=canvas_node_records)
        ).scope_canvas_identifier
        assert self.canvas_scope_identifier is not None
        self.node_result_store = canvas_result_cache.node_result_store

    def publish_fixture_images(
        self,
        fixture_arrays_by_input_name: Mapping[str, numpy.ndarray],
    ) -> dict[str, PublishedNodeReference]:
        """Publish fixture images as a source result and return generated references.

        Args:
            fixture_arrays_by_input_name: Synthetic light and master dark arrays keyed by input port.

        Returns:
            One published FITS reference per input name.
        """
        total_image_bytes = sum(fixture_image_pixels.nbytes for fixture_image_pixels in fixture_arrays_by_input_name.values())
        with self.node_result_store.begin_result_stage(
            self.canvas_scope_identifier,
            "1",
            "output",
            (),
            total_image_bytes,
            registered_node_type="FixtureSource",
        ) as source_image_stage:
            for image_port_name, fixture_image_pixels in fixture_arrays_by_input_name.items():
                result_file_path = source_image_stage.staged_result_store.allocate_output_file_path(
                    image_port_name, image_port_name + ".fits"
                )
                fits_header_values = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 30.0, "BUNIT": "adu"})
                float32_image_pixels = numpy.asarray(
                    fixture_image_pixels, dtype=numpy.float32
                )
                fits.writeto(
                    result_file_path,
                    float32_image_pixels,
                    fits_header_values,
                )
                source_image_stage.result_metadata_by_port[image_port_name] = PublishedResultMetadata(
                    original_pixel_dimensions=(
                        float32_image_pixels.shape[-1],
                        float32_image_pixels.shape[-2],
                    ),
                )
        return {
            image_port_name: source_image_stage.create_node_reference(image_port_name)
            for image_port_name in fixture_arrays_by_input_name
        }

    def run_registered_node(
        self,
        registered_node_type: str,
        supplied_input_values: Mapping[str, object],
    ) -> PublishedNodeExecutionResult:
        """Execute one registered node on the isolated benchmark canvas.

        Args:
            registered_node_type: ComfyUI node type identifier to execute.
            supplied_input_values: Input and parameter values keyed by declaration name.

        Returns:
            Published node execution result produced by the node operation.
        """
        return run_node_operation(
            self.registered_entries_by_type[registered_node_type],
            self.node_result_store,
            self.canvas_scope_identifier,
            self.canvas_node_identifiers_by_type[registered_node_type],
            dict(supplied_input_values),
            is_preview_execution=False,
        )

    def read_published_pixels(self, published_node_reference: PublishedNodeReference) -> numpy.ndarray:
        """Read one published FITS result while holding its formal lease.

        Args:
            published_node_reference: Published result reference to lease and read.

        Returns:
            Float32 pixels independent of the file after the lease ends.
        """
        with self.node_result_store.acquire_result_path(published_node_reference, is_formal_lease=True) as result_file_path:
            return numpy.asarray(fits.getdata(result_file_path, memmap=False))


@pytest.fixture
def registered_node_runner(tmp_path):
    """Provide a benchmark runner bound to a temporary isolated result cache.

    Args:
        tmp_path: Pytest temporary directory used as the isolated cache root.

    Yields:
        RegisteredNodeBenchmarkRunner that releases its canvas on teardown.
    """
    canvas_result_cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    try:
        yield RegisteredNodeBenchmarkRunner(canvas_result_cache)
    finally:
        canvas_result_cache.close_canvas_cache()
