"""Exercise Bayer phase and sample preservation through the FITS node."""

import numpy
import pytest
from astropy.io import fits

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


@pytest.fixture
def create_debayer_context(create_image_node_context):
    """Bind the Debayer selection independently of the source FITS pattern.

    Args:
        create_image_node_context: Factory for single-input nodes using real FITS files.
    """

    def prepare_mosaic_context(source_image_pixels, stored_bayer_pattern=None, requested_bayer_pattern="header"):
        """Write the chosen mosaic without an explicit display row order.

        Args:
            source_image_pixels: Bayer mosaic samples in storage order.
            stored_bayer_pattern: Optional pattern written to the input header.
            requested_bayer_pattern: Explicit pattern or header selection from the user.
        """
        return create_image_node_context(
            debayer.DEBAYER_NODE_DEFINITION,
            source_image_pixels,
            {debayer.BAYER_PATTERN_PARAMETER: requested_bayer_pattern},
            exposure_time_seconds=120,
            stored_bayer_pattern=stored_bayer_pattern,
            row_order_name=None,
        )

    return prepare_mosaic_context


@pytest.mark.parametrize("bayer_pattern_name", debayer.BAYER_PATTERN_OPTIONS)
def test_measured_samples_and_fits_metadata(create_debayer_context, bayer_pattern_name):
    """Preserve measured Bayer samples and strip pattern cards after debayering.

    Args:
        create_debayer_context: Factory for a real mosaic with a pattern card.
        bayer_pattern_name: CFA pattern under test.
    """
    source_image_pixels = numpy.tile(
        numpy.array([[-0.25, 0.5], [0.4, 4.0]], dtype="f4"), (4, 5)
    )
    node_execution_context = create_debayer_context(source_image_pixels, bayer_pattern_name)
    debayer.run_debayer_node(node_execution_context)
    (
        debayered_rgb_pixels,
        result_header_values,
    ) = fits.getdata(
        node_execution_context.get_output_path(debayer.DEBAYER_RGB_OUTPUT),
        header=True,
    )
    assert debayered_rgb_pixels.shape == (3, 8, 10)
    assert result_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == 120
    assert result_header_values["CTYPE3"] == "RGB"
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
            debayered_rgb_pixels[
                "RGB".index(color_channel_character),
                pattern_row_offset_pixels::2,
                pattern_column_offset_pixels::2,
            ],
            source_image_pixels[
                pattern_row_offset_pixels::2,
                pattern_column_offset_pixels::2,
            ],
        )


def test_manual_pattern_works_without_metadata(create_debayer_context):
    """Debayer an image using an explicitly selected pattern without BAYERPAT."""
    node_execution_context = create_debayer_context(numpy.ones((8, 8), dtype="f4"), requested_bayer_pattern="RGGB")
    debayer.run_debayer_node(node_execution_context)
    assert node_execution_context.get_output_path(
        debayer.DEBAYER_RGB_OUTPUT
    ).is_file()


def test_manual_bayer_pattern_overrides_conflicting_header(create_debayer_context):
    """Use the selected first stored pixel and clear obsolete sensor offsets."""
    source_image_pixels = numpy.arange(48, dtype=numpy.float32).reshape(6, 8)
    node_execution_context = create_debayer_context(source_image_pixels, "BGGR", "RGGB")
    source_fits_path = node_execution_context[debayer.SOURCE_IMAGE_INPUT]
    fits.setval(source_fits_path, "XBAYROFF", value=1)
    fits.setval(source_fits_path, "YBAYROFF", value=1)
    debayer.run_debayer_node(node_execution_context)
    debayered_rgb_pixels, result_fits_header = fits.getdata(node_execution_context.get_output_path(debayer.DEBAYER_RGB_OUTPUT), header=True)
    numpy.testing.assert_array_equal(debayered_rgb_pixels[0, ::2, ::2], source_image_pixels[::2, ::2])
    assert all(pattern_card_name not in result_fits_header for pattern_card_name in ("BAYERPAT", "XBAYROFF", "YBAYROFF"))
    assert fits.getheader(source_fits_path)["BAYERPAT"] == "BGGR"


def test_missing_bayer_pattern_requires_selection(create_debayer_context):
    """Reject debayering when neither metadata nor an explicit pattern exists."""
    with pytest.raises(ValueError, match="Select"):
        debayer.run_debayer_node(create_debayer_context(numpy.ones((4, 4), dtype="f4")))


def test_nonfinite_bayer_samples_fail_debayer_and_mosaic_prevents_crop(create_debayer_context):
    """Reject non-finite Bayer pixels and downstream crop of a raw mosaic."""
    source_image_pixels = numpy.ones((8, 8), dtype="f4")
    source_image_pixels[3, 3] = numpy.nan
    node_execution_context = create_debayer_context(source_image_pixels, "GBRG")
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
def test_strip_boundaries_match_full_malvar(create_debayer_context, bayer_pattern_name):
    """Match full-image Malvar demosaicing across bounded row strips.

    Args:
        create_debayer_context: Factory for a real mosaic with a pattern card.
        bayer_pattern_name: CFA pattern under test.
    """
    from colour_demosaicing import demosaicing_CFA_Bayer_Malvar2004

    source_image_pixels = numpy.random.default_rng(64).normal(
        size=(513, 19)
    ).astype("f4")
    node_execution_context = create_debayer_context(source_image_pixels, bayer_pattern_name)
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
