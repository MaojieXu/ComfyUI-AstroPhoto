"""Run each registered image node independently with the installed Siril CLI."""

import pytest
from astropy.io import fits

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.siril.adapter import driver, session
from astrophoto_software.siril.nodes.detail import gaussian_blur
from astrophoto_software.siril.nodes.geometry import pixel_binning
from astrophoto_software.siril.registry import SIRIL_NODE_DEFINITIONS


@pytest.fixture(scope="module")
def installed_siril_driver():
    """Provide a validated installed Siril driver or skip when the CLI is unavailable."""
    siril_executable_path = driver.detect_siril_executable()
    if siril_executable_path is None:
        pytest.skip("Siril CLI unavailable; real node outputs not verified")
        return
    validation_status_name, reported_version_text = driver.validate_siril_executable(
        siril_executable_path
    )
    assert validation_status_name == "ready", (
        validation_status_name,
        reported_version_text,
    )
    try:
        yield driver.SirilCommandDriver(siril_executable_path)
    finally:
        session.shutdown_siril_session()


@pytest.mark.parametrize(
    "siril_node_definition",
    SIRIL_NODE_DEFINITIONS,
    ids=lambda siril_node_declaration: siril_node_declaration.node_type_identifier,
)
def test_registered_node_writes_valid_image_output(
    siril_node_definition, execute_siril_node, installed_siril_driver
):
    """Write a non-empty FITS image for each registered node and bin matching sizes."""
    node_execution_context = execute_siril_node(
        siril_node_definition, installed_siril_driver
    )
    result_image_output = siril_node_definition.declared_output_ports[0]
    output_image_pixels = fits.getdata(
        node_execution_context.get_output_path(result_image_output)
    )
    assert output_image_pixels.ndim in (2, 3) and output_image_pixels.size > 0
    if siril_node_definition is pixel_binning.PIXEL_BINNING_NODE_DEFINITION:
        input_width_pixels, input_height_pixels = (
            node_execution_context.input_sizes_by_port[pixel_binning.SOURCE_IMAGE_INPUT]
        )
        binning_coefficient_value = node_execution_context[
            pixel_binning.BINNING_COEFFICIENT_PARAMETER
        ]
        expected_output_shape = (
            input_width_pixels // binning_coefficient_value,
            input_height_pixels // binning_coefficient_value,
        )
        assert output_image_pixels.shape[-2:] == expected_output_shape[::-1]


def test_binned_frame_is_the_next_filters_full_input(
    execute_siril_node, installed_siril_driver, tmp_path
):
    """Feed the binned frame into Gaussian blur and keep its full binned shape."""
    binned_node_context = execute_siril_node(
        pixel_binning.PIXEL_BINNING_NODE_DEFINITION,
        installed_siril_driver,
        coefficient=2,
    )
    binned_result_file_path = binned_node_context.get_output_path(
        pixel_binning.BINNED_IMAGE_OUTPUT
    )
    binned_result_pixels = fits.getdata(binned_result_file_path)
    assert binned_result_pixels.shape[-2:] == (40, 50)
    blurred_target_file_path = tmp_path / "blurred.fits"
    node_execution_context = NodeExecutionContext(
        {
            gaussian_blur.SOURCE_IMAGE_INPUT: binned_result_file_path,
            gaussian_blur.GAUSSIAN_SIGMA_PIXELS_PARAMETER: 2.0,
        },
        {
            gaussian_blur.GAUSSIAN_BLURRED_IMAGE_OUTPUT: (
                blurred_target_file_path,
            )
        },
        installed_siril_driver,
        lambda: None,
        input_sizes_by_port={gaussian_blur.SOURCE_IMAGE_INPUT: (50, 40)},
    )
    gaussian_blur.run_gaussian_blur_node(node_execution_context)
    assert fits.getdata(blurred_target_file_path).shape == binned_result_pixels.shape
