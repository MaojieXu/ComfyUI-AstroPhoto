"""Check full-size working FITS, execution and publication."""

from pathlib import Path
from unittest.mock import create_autospec

import numpy
import pytest
from astropy.io import fits

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import NodeExecutionContext, register_software_bundles
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeResultStore
from astrophoto.storage.media.reading import read_source_fingerprint
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.detail import gaussian_denoise
from astrophoto_software.basic_nodes.nodes.pixel_math import (
    merge_rgb,
    pixel_math,
    split_rgb,
)
from astrophoto_software.basic_nodes.nodes.stretch import (
    auto_stretch,
    linear_stretch,
)


def test_working_image_skips_empty_primary_and_unsupported_extensions(tmp_path: Path) -> None:
    """Use the first non-empty mono or RGB image and its own header."""
    source_fits_path = tmp_path / "extensions.fits"
    expected_image_pixels = numpy.arange(18, dtype=numpy.float32).reshape(3, 2, 3)
    with fits.HDUList(
        [
            fits.PrimaryHDU(),
            fits.ImageHDU(numpy.zeros((2, 2, 3), dtype=numpy.float32)),
            fits.ImageHDU(expected_image_pixels, name="RGB"),
            fits.ImageHDU(expected_image_pixels[0], name="OTHER"),
        ]
    ) as source_fits_hdus:
        source_fits_hdus.writeto(source_fits_path)
    basic_nodes_environment = BasicNodesEnvironment()
    loaded_image_pixels, selected_image_header = basic_nodes_environment.load_working_image(source_fits_path)
    assert loaded_image_pixels.dtype == numpy.float32
    numpy.testing.assert_array_equal(loaded_image_pixels, expected_image_pixels)
    assert selected_image_header["EXTNAME"] == "RGB"
    selected_image_header["EXTNAME"] = "EDITED"
    assert fits.getheader(source_fits_path, ext=2)["EXTNAME"] == "RGB"


def test_working_image_rejects_two_plane_cube(tmp_path: Path) -> None:
    """Reject a two-plane cube without treating it as RGB."""
    source_fits_path = tmp_path / "unsupported.fits"
    fits.writeto(source_fits_path, numpy.ones((2, 3, 4), dtype=numpy.float32))
    with pytest.raises(ValueError, match="mono or RGB"):
        BasicNodesEnvironment().load_working_image(source_fits_path)


@pytest.mark.parametrize(
    "registered_node_definition",
    [
        pixel_math.PIXEL_MATH_NODE_DEFINITION,
        linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
        auto_stretch.AUTO_STRETCH_NODE_DEFINITION,
    ],
    ids=lambda registered_node_definition: registered_node_definition.node_type_identifier,
)
def test_float32_output_does_not_depend_on_viewer_range(
    tmp_path, registered_node_definition
):
    """Store Float32 outputs independently from viewer display ranges."""
    source_image_pixels = numpy.array(
        [[-0.2, 0.3, 1.4], [0.0, 0.8, numpy.nan]], dtype="f4"
    )
    source_fits_path = tmp_path / "input.fits"
    output_fits_path = tmp_path / "result.fits"
    fits.writeto(source_fits_path, source_image_pixels)
    source_input_port = registered_node_definition.declared_input_ports[0]
    node_execution_context = NodeExecutionContext(
        declared_input_value_map={
            source_input_port: source_fits_path,
            **{
                node_parameter_definition: node_parameter_definition.default_parameter_value
                for node_parameter_definition in registered_node_definition.declared_parameter_descriptors
            },
        },
        output_paths_by_port={
            registered_node_definition.declared_output_ports[0]: (output_fits_path,)
        },
        software_environment_context=BasicNodesEnvironment(),
        execution_checkpoint_callback=lambda: None,
        input_ranges_by_port={source_input_port: (-100, 999)},
    )
    registered_node_definition.execution_backend_callback(node_execution_context)
    result_image_pixels, result_header_values = fits.getdata(
        output_fits_path, header=True
    )
    assert result_header_values["BITPIX"] == -32
    assert "BZERO" not in result_header_values
    assert "BSCALE" not in result_header_values
    if (
        registered_node_definition
        is auto_stretch.AUTO_STRETCH_NODE_DEFINITION
    ):
        assert numpy.isnan(result_image_pixels[1, 2])
        assert numpy.nanmin(result_image_pixels) == 0
        assert numpy.nanmax(result_image_pixels) == pytest.approx(1)
    else:
        numpy.testing.assert_array_equal(
            result_image_pixels, source_image_pixels
        )
    numpy.testing.assert_array_equal(
        fits.getdata(source_fits_path), source_image_pixels
    )


def test_split_merge_round_trip_preserves_pixels_and_grid(tmp_path):
    """Split and merge RGB FITS images while preserving grid metadata."""
    rgb_image_pixels = numpy.linspace(-0.5, 2.0, 60, dtype="f4").reshape(
        3, 4, 5
    )
    rgb_image_pixels[1, 0, 0] = numpy.nan
    source_fits_path = tmp_path / "rgb.fits"
    fits.writeto(
        source_fits_path,
        rgb_image_pixels,
        fits.Header({"CRPIX1": 2.5, "CTYPE3": "RGB"}),
    )
    plane_fits_paths = [
        tmp_path / f"{split_output_port.node_port_identifier}.fits"
        for split_output_port in split_rgb.SPLIT_RGB_OUTPUTS
    ]
    basic_nodes_environment = BasicNodesEnvironment()
    split_rgb.run_split_rgb_node(
        NodeExecutionContext(
            {split_rgb.SOURCE_IMAGE_INPUT: source_fits_path},
            {
                split_output_port: (plane_file_path,)
                for split_output_port, plane_file_path in zip(
                    split_rgb.SPLIT_RGB_OUTPUTS,
                    plane_fits_paths,
                    strict=True,
                )
            },
            basic_nodes_environment,
            lambda: None,
        )
    )
    for plane_file_path in plane_fits_paths:
        assert "CTYPE3" not in fits.getheader(plane_file_path)
    round_trip_fits_path = tmp_path / "roundtrip.fits"
    merge_rgb.run_merge_rgb_node(
        NodeExecutionContext(
            dict(
                zip(
                    merge_rgb.MERGE_RGB_NODE_DEFINITION.declared_input_ports,
                    plane_fits_paths,
                    strict=True,
                )
            ),
            {merge_rgb.MERGED_RGB_IMAGE_OUTPUT: (round_trip_fits_path,)},
            basic_nodes_environment,
            lambda: None,
        )
    )
    round_trip_pixels, round_trip_header_values = fits.getdata(
        round_trip_fits_path, header=True
    )
    numpy.testing.assert_array_equal(round_trip_pixels, rgb_image_pixels)
    assert round_trip_header_values["CRPIX1"] == 2.5
    assert round_trip_header_values["CTYPE3"] == "RGB"
    assert round_trip_header_values["BITPIX"] == -32


def test_full_grid_gaussian_trials_and_formal_read_the_same_source(
    tmp_path, monkeypatch
):
    """Read the same source for trial and formal Gaussian node executions."""
    registered_node_entry = next(
        registered_node_item
        for registered_node_item in register_software_bundles(BASIC_NODES_BUNDLE)
        if registered_node_item.declared_node_definition
        is gaussian_denoise.GAUSSIAN_DENOISE_NODE_DEFINITION
        and not registered_node_item.is_batch_variant
    )
    source_image_pixels = numpy.zeros((7, 9), dtype=numpy.float32)
    source_image_pixels[2, 3] = 1
    source_fits_path = tmp_path / "source.fits"
    fits.writeto(
        source_fits_path,
        source_image_pixels,
        fits.Header({"ROWORDER": "TOP-DOWN"}),
    )
    source_file_identity = read_source_fingerprint(source_fits_path)
    node_result_store = NodeResultStore(
        RuntimeCacheSettings(minimum_free_bytes=0)
    )
    filter_node_type = registered_node_entry.declared_node_definition.node_type_identifier
    for canvas_node_identifier, registered_node_type in (("1", "source"), ("2", filter_node_type), ("3", filter_node_type)):
        cache_root_path = tmp_path / canvas_node_identifier
        cache_root_path.mkdir()
        node_result_store.attach_node_cache(
            1,
            canvas_node_identifier,
            cache_root_path,
            registered_node_type,
        )
    _, published_node_references = node_result_store.publish_node_references(
        1,
        "1",
        "output",
        {"image": AuthorizedSourceFile(source_fits_path, source_file_identity)},
        {},
        registered_node_type="source",
    )
    working_image_load_probe = create_autospec(
        BasicNodesEnvironment.load_working_image, side_effect=BasicNodesEnvironment.load_working_image
    )
    monkeypatch.setattr(BasicNodesEnvironment, "load_working_image", working_image_load_probe)
    expected_output_pixels = gaussian_denoise.apply_gaussian_filter(source_image_pixels, 2.0)
    for canvas_node_identifier, is_preview_trial in (
        ("2", True),
        ("2", False),
        ("3", True),
    ):
        published_node_result = run_node_operation(
            registered_node_entry,
            node_result_store,
            1,
            canvas_node_identifier,
            {"image": published_node_references[0], "sigma": 2.0},
            is_preview_trial,
        )
        with node_result_store.acquire_result_path(
            published_node_result.execution_result_references[0],
            is_formal_lease=not is_preview_trial,
        ) as published_result_path:
            stored_image_pixels, stored_header_values = fits.getdata(published_result_path, header=True)
            assert stored_header_values["BITPIX"] == -32
            assert stored_header_values["ROWORDER"] == "TOP-DOWN"
            numpy.testing.assert_array_equal(
                stored_image_pixels, expected_output_pixels
            )
    assert [image_load_call.args[1] for image_load_call in working_image_load_probe.call_args_list] == [source_fits_path] * 3
    assert not list(tmp_path.rglob("working"))
    numpy.testing.assert_array_equal(
        fits.getdata(source_fits_path), source_image_pixels
    )
    assert read_source_fingerprint(source_fits_path) == source_file_identity
