"""Small arrays and working FITS contexts for independent node algorithm tests."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import HostNodeDefinition, NodeExecutionContext, NodeParameterDescriptor
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment, Float32ImageArray


@pytest.fixture
def create_image_node_context(tmp_path: Path) -> Callable[..., NodeExecutionContext]:
    """Build contexts for single-input nodes using real working FITS files.

    Args:
        tmp_path: Isolated directory for the source and generated results.
    """

    def prepare_image_context(
        image_node_definition: HostNodeDefinition,
        source_image_pixels: Float32ImageArray,
        input_parameter_values: dict[NodeParameterDescriptor[Any], object],
        *,
        exposure_time_seconds: int,
        stored_bayer_pattern: str | None = None,
        row_order_name: str | None = "TOP-DOWN",
    ) -> NodeExecutionContext:
        """Write the input and bind one output path per declared port.

        Args:
            image_node_definition: Node with one required image input.
            source_image_pixels: Source samples to store without transformation.
            input_parameter_values: Parameter values keyed by their declarations.
            exposure_time_seconds: Source exposure for header preservation checks.
            stored_bayer_pattern: Pattern of the first stored pixels, or None to omit BAYERPAT.
            row_order_name: FITS row order for displayed selections, or None to omit ROWORDER.
        """
        (source_image_port,) = image_node_definition.declared_input_ports
        source_fits_path = tmp_path / "input.fits"
        source_fits_header = fits.Header({"EXPTIME": exposure_time_seconds})
        if row_order_name is not None:
            source_fits_header["ROWORDER"] = row_order_name
        if stored_bayer_pattern is not None:
            source_fits_header["BAYERPAT"] = stored_bayer_pattern
        fits.writeto(source_fits_path, source_image_pixels, source_fits_header, overwrite=True)
        return NodeExecutionContext(
            {source_image_port: source_fits_path, **input_parameter_values},
            {
                output_image_port: (tmp_path / f"{output_image_port.node_port_identifier}.fits",)
                for output_image_port in image_node_definition.declared_output_ports
            },
            BasicNodesEnvironment(),
            lambda: None,
        )

    return prepare_image_context


@pytest.fixture
def image_execution_callback() -> Callable[..., list[tuple[Float32ImageArray, fits.Header]]]:
    """Run a registered backend in memory and check its write order and destinations."""

    def capture_image_outputs(
        image_node_definition: HostNodeDefinition,
        source_images_by_port: dict[str, tuple[Float32ImageArray, fits.Header]],
        **node_parameter_overrides: object,
    ) -> list[tuple[Float32ImageArray, fits.Header]]:
        """Bind synthetic images by port identifier and capture each declared output once.

        Args:
            image_node_definition: File node whose registered backend should run.
            source_images_by_port: Pixel samples and source headers keyed by input identifier.
            **node_parameter_overrides: Values keyed by declared parameter identifier.
        """

        def load_input_image(source_image_path: Path) -> tuple[Float32ImageArray, fits.Header]:
            """Give the backend a private copy of the pixels and header for this port.

            Args:
                source_image_path: Virtual FITS path whose stem identifies the requested input.
            """
            source_image_pixels, source_fits_header = source_images_by_port[source_image_path.stem]
            return numpy.array(source_image_pixels, dtype=numpy.float32), source_fits_header.copy()

        image_environment_mock = create_autospec(BasicNodesEnvironment, instance=True)
        image_environment_mock.load_working_image.side_effect = load_input_image
        input_paths_by_port = {
            input_image_port: Path(f"{input_image_port.node_port_identifier}.fits")
            for input_image_port in image_node_definition.declared_input_ports
        }
        assert {input_image_path.stem for input_image_path in input_paths_by_port.values()} == source_images_by_port.keys()
        parameter_values_by_descriptor = {
            node_parameter_descriptor: node_parameter_overrides.pop(
                node_parameter_descriptor.declared_parameter_identifier, node_parameter_descriptor.default_parameter_value
            )
            for node_parameter_descriptor in image_node_definition.declared_parameter_descriptors
        }
        assert not node_parameter_overrides
        node_execution_context = NodeExecutionContext(
            {**input_paths_by_port, **parameter_values_by_descriptor},
            {
                output_image_port: (Path("output") / f"{output_image_port.node_port_identifier}.fits",)
                for output_image_port in image_node_definition.declared_output_ports
            },
            image_environment_mock,
            lambda: None,
        )
        assert image_node_definition.execution_backend_callback is not None
        image_node_definition.execution_backend_callback(node_execution_context)
        saved_output_images = []
        for output_image_port, save_result_call in zip(
            image_node_definition.declared_output_ports,
            image_environment_mock.save_float32_result.call_args_list,
            strict=True,
        ):
            saved_result_pixels, saved_fits_header, saved_result_path = save_result_call.args
            assert saved_result_path == node_execution_context.get_output_path(output_image_port)
            saved_output_images.append((saved_result_pixels, saved_fits_header))
        return saved_output_images

    return capture_image_outputs


@pytest.fixture
def run_image_filter(
    image_execution_callback: Callable[..., list[tuple[Float32ImageArray, fits.Header]]],
) -> Callable[..., Float32ImageArray]:
    """Return the sole output array of a single-image filter.

    Args:
        image_execution_callback: In-memory executor that checks every output path.
    """

    def run_filter_backend(
        filter_node_definition: HostNodeDefinition,
        source_image_pixels: Float32ImageArray,
        *,
        stored_bayer_pattern: str | None = None,
        **node_parameter_overrides: object,
    ) -> Float32ImageArray:
        """Use declared defaults and capture the pixels sent to the only output.

        Args:
            filter_node_definition: File node whose registered backend should run.
            source_image_pixels: Synthetic input samples supplied to the filter.
            stored_bayer_pattern: Optional mosaic marker in the source header.
            **node_parameter_overrides: Values keyed by declared parameter identifier.
        """
        (source_image_port,) = filter_node_definition.declared_input_ports
        source_fits_header = fits.Header()
        if stored_bayer_pattern is not None:
            source_fits_header["BAYERPAT"] = stored_bayer_pattern
        ((saved_result_pixels, _),) = image_execution_callback(
            filter_node_definition,
            {source_image_port.node_port_identifier: (source_image_pixels, source_fits_header)},
            **node_parameter_overrides,
        )
        return saved_result_pixels

    return run_filter_backend


@pytest.fixture
def stacking_frame_writer(tmp_path: Path) -> Callable[..., tuple[Path, ...]]:
    """Provide a FITS sequence writer for block and node tests.

    Args:
        tmp_path: Directory reserved for one synthetic sequence.
    """

    def write_stacking_frames(
        frame_pixel_arrays: Iterable[Float32ImageArray], *, exposure_time_seconds: int = 30
    ) -> tuple[Path, ...]:
        """Write each frame in order with a known exposure.

        Args:
            frame_pixel_arrays: Synthetic planes or channel-first RGB images.
            exposure_time_seconds: Exposure to verify on the output header.
        """
        frame_file_paths = []
        for source_frame_index, source_frame_pixels in enumerate(frame_pixel_arrays):
            frame_file_path = tmp_path / f"{source_frame_index:02d}.fits"
            fits.writeto(frame_file_path, source_frame_pixels, fits.Header({"EXPTIME": exposure_time_seconds}))
            frame_file_paths.append(frame_file_path)
        return tuple(frame_file_paths)

    return write_stacking_frames
