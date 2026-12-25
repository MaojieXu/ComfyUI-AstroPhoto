"""Exercise SDK geometry nodes through the host's FITS execution path."""

from collections.abc import Iterator
from pathlib import Path

import numpy
import pytest
from tests.support.nodes.examples import (
    SDK_EXAMPLE_BUNDLE,
    SDK_IMAGE_OUTPUT,
    fits_header_factory,
    fits_reader_callback,
    fits_writer_callback,
)
from tests.support.nodes.geometry import SDK_GEOMETRY_BUNDLE

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeExecutionContext,
    NodeRegistrationRecord,
    register_software_bundles,
)
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference

RGB_FIXTURE_LABEL = LocalizedTextValue("RGB fixture", "RGB 测试图")
RGB_FIXTURE_PIXELS = numpy.arange(3 * 6 * 8, dtype=numpy.float32).reshape(3, 6, 8)


def _write_rgb_fixture_image(node_execution_context: NodeExecutionContext) -> None:
    """Write the deterministic RGB fixture image to the staged output path.

    Args:
        node_execution_context: Node context supplying the staged output path.
    """
    fixture_header_record = fits_header_factory()
    fixture_header_record["ROWORDER"] = "BOTTOM-UP"
    fixture_header_record["CRPIX1"] = 6.5
    fixture_header_record["CRPIX2"] = 4.5
    fits_writer_callback(
        node_execution_context.get_output_path(SDK_IMAGE_OUTPUT),
        RGB_FIXTURE_PIXELS[..., ::-1, :],
        fixture_header_record,
    )


RGB_FIXTURE_DEFINITION = HostNodeDefinition(
    "AstroPhotoSdkGeometryRgbFixture",
    RGB_FIXTURE_LABEL,
    (SDK_IMAGE_OUTPUT,),
    _write_rgb_fixture_image,
)
EXAMPLE_SOURCE_REGISTRATION, *_ = register_software_bundles(SDK_EXAMPLE_BUNDLE)
GEOMETRY_CROP_REGISTRATION, GEOMETRY_POINTS_REGISTRATION = register_software_bundles(SDK_GEOMETRY_BUNDLE)
GEOMETRY_RESULT_PORT = GEOMETRY_CROP_REGISTRATION.registered_output_ports[0]


@pytest.fixture
def geometry_result_store(tmp_path: Path) -> Iterator[NodeResultStore]:
    """Provide one isolated result store for geometry fixture nodes.

    Args:
        tmp_path: Temporary root directory for node cache files.
    """
    canvas_result_cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    registered_node_definitions = (
        EXAMPLE_SOURCE_REGISTRATION.declared_node_definition,
        GEOMETRY_CROP_REGISTRATION.declared_node_definition,
        GEOMETRY_POINTS_REGISTRATION.declared_node_definition,
        RGB_FIXTURE_DEFINITION,
    )
    canvas_result_cache.start_canvas_cache(
        frozenset(
            registered_node_definition.node_type_identifier
            for registered_node_definition in registered_node_definitions
        )
    )
    try:
        canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="SDK Geometry",
                nodes=[
                    CanvasCacheNodeRecord(
                        id=str(canvas_node_position),
                        name=registered_node_definition.display_title_text.english_text_value,
                        type=registered_node_definition.node_type_identifier,
                    )
                    for canvas_node_position, registered_node_definition in enumerate(
                        registered_node_definitions,
                        1,
                    )
                ],
            )
        )
        yield canvas_result_cache.node_result_store
    finally:
        canvas_result_cache.close_canvas_cache()


def test_formal_rgb_geometry(geometry_result_store: NodeResultStore) -> None:
    published_source_reference = run_node_operation(
        NodeRegistrationRecord(RGB_FIXTURE_DEFINITION, SDK_EXAMPLE_BUNDLE),
        geometry_result_store,
        1,
        "4",
        {},
        False,
    ).resolve_output_port(SDK_IMAGE_OUTPUT)
    published_crop_reference = run_node_operation(
        GEOMETRY_CROP_REGISTRATION,
        geometry_result_store,
        1,
        "2",
        {"image": published_source_reference, "area": "[2,1,3,2]"},
        False,
    ).resolve_output_port(GEOMETRY_RESULT_PORT)
    assert isinstance(published_crop_reference, PublishedNodeReference)
    with geometry_result_store.acquire_result_path(published_crop_reference) as result_filesystem_path:
        stored_pixel_values, stored_header_values = fits_reader_callback(result_filesystem_path)
    numpy.testing.assert_array_equal(
        stored_pixel_values,
        RGB_FIXTURE_PIXELS[..., 1:3, 2:5][..., ::-1, :],
    )
    assert stored_header_values["ROWORDER"] == "BOTTOM-UP"
    assert (stored_header_values["CRPIX1"], stored_header_values["CRPIX2"]) == (4.5, 1.5)
    assert geometry_result_store.read_result_metadata(published_crop_reference).output_placement_rect == (2, 1, 3, 2)
    assert geometry_result_store.read_result_metadata(published_crop_reference).original_pixel_dimensions == (3, 2)

    published_points_reference = run_node_operation(
        GEOMETRY_POINTS_REGISTRATION,
        geometry_result_store,
        1,
        "3",
        {"image": published_source_reference, "sample_points": "[[2,1],[4,3]]"},
        False,
    ).resolve_output_port(GEOMETRY_RESULT_PORT)
    assert isinstance(published_points_reference, PublishedNodeReference)
    with geometry_result_store.acquire_result_path(published_points_reference) as result_filesystem_path:
        stored_pixel_values, stored_header_values = fits_reader_callback(result_filesystem_path)
    expected_channel_mean = (RGB_FIXTURE_PIXELS[:, 1, 2] + RGB_FIXTURE_PIXELS[:, 3, 4]) / 2
    numpy.testing.assert_array_equal(
        stored_pixel_values,
        RGB_FIXTURE_PIXELS[..., ::-1, :] - expected_channel_mean[:, None, None],
    )
    assert stored_header_values["ROWORDER"] == "BOTTOM-UP"
    assert (stored_header_values["CRPIX1"], stored_header_values["CRPIX2"]) == (6.5, 4.5)

    for selection_parameter_values in ({}, {"sample_points": "[]"}):
        unchanged_points_reference = run_node_operation(
            GEOMETRY_POINTS_REGISTRATION,
            geometry_result_store,
            1,
            "3",
            {"image": published_source_reference, **selection_parameter_values},
            False,
        ).resolve_output_port(GEOMETRY_RESULT_PORT)
        assert isinstance(unchanged_points_reference, PublishedNodeReference)
        with geometry_result_store.acquire_result_path(unchanged_points_reference) as result_filesystem_path:
            numpy.testing.assert_array_equal(
                fits_reader_callback(result_filesystem_path)[0],
                RGB_FIXTURE_PIXELS[..., ::-1, :],
            )


def test_trial_uses_actual_selection_in_synthetic_fits(
    geometry_result_store: NodeResultStore,
) -> None:
    published_source_reference = run_node_operation(
        EXAMPLE_SOURCE_REGISTRATION,
        geometry_result_store,
        1,
        "1",
        {},
        True,
    ).resolve_output_port(SDK_IMAGE_OUTPUT)
    synthetic_source_pixels = numpy.arange(1024, dtype=numpy.float32).reshape(32, 32) + 2

    published_crop_reference = run_node_operation(
        GEOMETRY_CROP_REGISTRATION,
        geometry_result_store,
        1,
        "2",
        {"image": published_source_reference, "area": "[3,5,4,4]"},
        True,
    ).resolve_output_port(GEOMETRY_RESULT_PORT)
    assert isinstance(published_crop_reference, PublishedNodeReference)
    with geometry_result_store.acquire_result_path(
        published_crop_reference,
        is_formal_lease=False,
    ) as result_filesystem_path:
        stored_pixel_values, stored_header_values = fits_reader_callback(result_filesystem_path)
        numpy.testing.assert_array_equal(stored_pixel_values, synthetic_source_pixels[5:9, 3:7])
        assert stored_header_values["ROWORDER"] == "TOP-DOWN"
    assert geometry_result_store.read_result_metadata(published_crop_reference).output_placement_rect == (3, 5, 4, 4)
    assert geometry_result_store.read_result_metadata(published_crop_reference).original_pixel_dimensions == (4, 4)

    published_points_reference = run_node_operation(
        GEOMETRY_POINTS_REGISTRATION,
        geometry_result_store,
        1,
        "3",
        {"image": published_source_reference, "sample_points": "[[1,1],[7,5]]"},
        True,
    ).resolve_output_port(GEOMETRY_RESULT_PORT)
    assert isinstance(published_points_reference, PublishedNodeReference)
    with geometry_result_store.acquire_result_path(
        published_points_reference,
        is_formal_lease=False,
    ) as result_filesystem_path:
        numpy.testing.assert_array_equal(
            fits_reader_callback(result_filesystem_path)[0],
            synthetic_source_pixels - (synthetic_source_pixels[1, 1] + synthetic_source_pixels[5, 7]) / 2,
        )
