"""Exercise Bayer phase and sample preservation through the FITS node."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.calibration import debayer
from astrophoto_software.basic_nodes.nodes.geometry import crop

# Optional plotting and deprecated SciPy import paths in colour-demosaicing 0.2.7.
pytestmark = [
    pytest.mark.filterwarnings(
        'ignore:"Matplotlib" related API features are not available:Warning:colour.utilities.verbose'
    ),
    pytest.mark.filterwarnings(
        "ignore:Please import .*scipy.ndimage:DeprecationWarning:colour_demosaicing.bayer.demosaicing"
    ),
]


def _create_debayer_context(
    temporary_directory_path,
    source_image_pixels,
    stored_bayer_pattern=None,
    requested_pattern_name="header",
):
    """Build a node context with synthetic Bayer FITS input and output files.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated files.
        source_image_pixels: Float32 Bayer mosaic samples to write into the source FITS.
        stored_bayer_pattern: Optional Bayer pattern card written to the source header.
        requested_pattern_name: User-selected pattern choice or header fallback marker.

    Returns:
        Node context configured for Debayer execution.
    """
    source_fits_path = temporary_directory_path / "input.fits"
    fits_header_values = fits.Header({"EXPTIME": 120})
    if stored_bayer_pattern:
        fits_header_values["BAYERPAT"] = stored_bayer_pattern
    fits.writeto(
        source_fits_path, source_image_pixels, fits_header_values
    )
    return NodeExecutionContext(
        {
            debayer.SOURCE_IMAGE_INPUT: source_fits_path,
            debayer.BAYER_PATTERN_PARAMETER: requested_pattern_name,
        },
        {
            debayer.DEBAYER_RGB_OUTPUT: (
                temporary_directory_path / "output.fits",
            )
        },
        BasicNodesEnvironment(),
        lambda: None,
    )


@pytest.mark.parametrize("bayer_pattern_name", debayer.BAYER_PATTERN_OPTIONS)
def test_measured_samples_and_fits_metadata(tmp_path, bayer_pattern_name):
    """Preserve measured Bayer samples and strip pattern cards after debayering.

    Args:
        tmp_path: Pytest temporary directory used for source and output FITS files.
        bayer_pattern_name: CFA pattern under test.
    """
    source_image_pixels = numpy.tile(
        numpy.array([[-0.25, 0.5], [0.4, 4.0]], dtype="f4"), (4, 5)
    )
    node_execution_context = _create_debayer_context(
        tmp_path, source_image_pixels, bayer_pattern_name
    )
    debayer.run_debayer_node(node_execution_context)
    (
        bayer_result_pixels,
        result_header_values,
    ) = fits.getdata(
        node_execution_context.get_output_path(debayer.DEBAYER_RGB_OUTPUT),
        header=True,
    )
    assert bayer_result_pixels.shape == (3, 8, 10)
    assert result_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == 120
    assert "BAYERPAT" not in result_header_values
    assert (
        fits.getheader(
            node_execution_context[debayer.SOURCE_IMAGE_INPUT]
        )["BAYERPAT"]
        == bayer_pattern_name
    )
    for (
        pattern_character_index,
        color_channel_character,
    ) in enumerate(bayer_pattern_name):
        (
            pattern_row_offset_pixels,
            pattern_column_offset_pixels,
        ) = divmod(pattern_character_index, 2)
        numpy.testing.assert_array_equal(
            bayer_result_pixels[
                "RGB".index(color_channel_character),
                pattern_row_offset_pixels::2,
                pattern_column_offset_pixels::2,
            ],
            source_image_pixels[
                pattern_row_offset_pixels::2,
                pattern_column_offset_pixels::2,
            ],
        )


def test_manual_pattern_works_without_metadata(tmp_path):
    """Debayer an image using an explicitly selected pattern without BAYERPAT."""
    node_execution_context = _create_debayer_context(
        tmp_path,
        numpy.ones((8, 8), dtype="f4"),
        requested_pattern_name="RGGB",
    )
    debayer.run_debayer_node(node_execution_context)
    assert node_execution_context.get_output_path(
        debayer.DEBAYER_RGB_OUTPUT
    ).is_file()


def test_no_implicit_pattern(tmp_path):
    """Reject debayering when neither metadata nor an explicit pattern exists."""
    with pytest.raises(ValueError, match="Select"):
        debayer.run_debayer_node(
            _create_debayer_context(
                tmp_path, numpy.ones((4, 4), dtype="f4")
            )
        )


def test_no_color_blind_repairs_or_crop(tmp_path):
    """Reject non-finite Bayer pixels and downstream crop of a raw mosaic."""
    source_image_pixels = numpy.ones((8, 8), dtype="f4")
    source_image_pixels[3, 3] = numpy.nan
    node_execution_context = _create_debayer_context(
        tmp_path, source_image_pixels, "GBRG"
    )
    with pytest.raises(ValueError, match="finite"):
        debayer.run_debayer_node(node_execution_context)
    node_execution_context.declared_input_value_map = {
        crop.SOURCE_IMAGE_INPUT: node_execution_context[
            debayer.SOURCE_IMAGE_INPUT
        ],
        crop.CROP_RECTANGLE_PARAMETER: (1, 1, 2, 2),
    }
    with pytest.raises(ValueError, match="Debayer"):
        crop.run_crop_node(node_execution_context)


@pytest.mark.parametrize("bayer_pattern_name", debayer.BAYER_PATTERN_OPTIONS)
def test_strip_boundaries_match_full_malvar(tmp_path, bayer_pattern_name):
    """Match full-image Malvar demosaicing across bounded row strips.

    Args:
        tmp_path: Pytest temporary directory used for source and output FITS files.
        bayer_pattern_name: CFA pattern under test.
    """
    from colour_demosaicing import demosaicing_CFA_Bayer_Malvar2004

    source_image_pixels = numpy.random.default_rng(64).normal(
        size=(513, 19)
    ).astype("f4")
    node_execution_context = _create_debayer_context(
        tmp_path, source_image_pixels, bayer_pattern_name
    )
    debayer.run_debayer_node(node_execution_context)
    expected_demosaiced_pixels = demosaicing_CFA_Bayer_Malvar2004(
        source_image_pixels, bayer_pattern_name
    )
    numpy.testing.assert_array_equal(
        fits.getdata(
            node_execution_context.get_output_path(debayer.DEBAYER_RGB_OUTPUT)
        ),
        numpy.moveaxis(expected_demosaiced_pixels, -1, 0).astype("f4"),
    )
