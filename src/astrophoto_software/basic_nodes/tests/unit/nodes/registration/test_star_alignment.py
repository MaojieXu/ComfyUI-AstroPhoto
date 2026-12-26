"""Measure registration errors independently of FITS serialization."""

from unittest.mock import Mock

import numpy
import pytest
from astropy.io import fits
from scipy.ndimage import maximum_filter, rotate
from scipy.spatial import cKDTree
from skimage.transform import SimilarityTransform

from astrophoto.nodes import NodeExecutionContext, NodePreviewComponent
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.registration.star_alignment import (
    ALIGNED_IMAGE_OUTPUT,
    REFERENCE_IMAGE_INPUT,
    SOURCE_IMAGE_INPUT,
    STAR_ALIGNMENT_NODE_DEFINITION,
    register_image_to_reference,
    run_star_alignment_node,
)


def _locate_star_centers(star_field_plane):
    """Return bright local-maximum star coordinates for a synthetic star plane."""
    return numpy.argwhere(
        (maximum_filter(star_field_plane, 9) == star_field_plane)
        & (star_field_plane > 0.15)
    )


def _assert_star_positions(aligned_star_pixels, expected_star_centers):
    """Compare the nearest aligned peaks with the reference field in pixel units.

    Args:
        aligned_star_pixels: One aligned plane normalized to the reference gain.
        expected_star_centers: Independent peak coordinates measured on the reference.
    """
    measured_star_centers = _locate_star_centers(aligned_star_pixels)
    star_distances_pixels, _ = cKDTree(measured_star_centers).query(expected_star_centers)
    assert numpy.median(star_distances_pixels) <= 0.5
    assert numpy.max(star_distances_pixels) <= 1.5


@pytest.mark.parametrize("rotation_angle_degrees", [0, 2])
def test_rgb_transform_aligns_all_channels(synthetic_star_field, rotation_angle_degrees):
    """Align every RGB channel with one common transform and matching gap masks."""
    shifted_star_field = numpy.roll(synthetic_star_field, 4, axis=1)
    moving_star_field = (
        rotate(shifted_star_field, rotation_angle_degrees, reshape=False)
        if rotation_angle_degrees
        else shifted_star_field
    )
    moving_rgb_pixels = numpy.stack(
        [moving_star_field, moving_star_field * 2, moving_star_field * 3]
    )
    reference_rgb_pixels = numpy.stack([synthetic_star_field] * 3)
    aligned_rgb_pixels = register_image_to_reference(
        moving_rgb_pixels, reference_rgb_pixels
    )

    uncovered_pixel_mask = numpy.isnan(aligned_rgb_pixels)
    uncovered_region_mask = uncovered_pixel_mask.all(axis=0)
    assert uncovered_region_mask.any()
    assert not uncovered_region_mask.all()
    numpy.testing.assert_array_equal(
        uncovered_pixel_mask[0], uncovered_pixel_mask[1]
    )
    numpy.testing.assert_array_equal(
        uncovered_pixel_mask[0], uncovered_pixel_mask[2]
    )

    expected_star_centers = _locate_star_centers(synthetic_star_field)
    assert len(expected_star_centers) >= 20
    for channel_gain_factor, aligned_channel_plane in enumerate(aligned_rgb_pixels, 1):
        _assert_star_positions(aligned_channel_plane / channel_gain_factor, expected_star_centers)


def test_uncovered_and_invalid_source_pixels_become_nan(synthetic_star_field):
    """Turn uncovered borders and invalid source pixels into NaN samples."""
    moving_star_field = numpy.roll(synthetic_star_field, 4, axis=1)
    moving_rgb_pixels = numpy.stack(
        [moving_star_field, moving_star_field * 2, moving_star_field * 3]
    )
    moving_rgb_pixels[:, 10:20, 10:20] = numpy.nan

    aligned_rgb_pixels = register_image_to_reference(
        moving_rgb_pixels,
        numpy.stack([synthetic_star_field] * 3),
    )

    assert numpy.isnan(aligned_rgb_pixels[:, :, -4:]).all()
    assert numpy.isnan(aligned_rgb_pixels[:, 12:18, 8:14]).all()
    assert numpy.isfinite(aligned_rgb_pixels[:, 100:120, 100:120]).all()


def test_star_alignment_declares_no_parameters_and_single_output():
    """Declare no parameters, one aligned output, and a preview of both inputs."""
    assert (
        STAR_ALIGNMENT_NODE_DEFINITION.node_type_identifier
        == "AstroPhotoStarAlignmentV2"
    )
    assert STAR_ALIGNMENT_NODE_DEFINITION.declared_parameter_descriptors == ()
    assert STAR_ALIGNMENT_NODE_DEFINITION.declared_output_ports == (ALIGNED_IMAGE_OUTPUT,)
    assert SOURCE_IMAGE_INPUT.node_port_identifier == "image"
    assert REFERENCE_IMAGE_INPUT.node_port_identifier == "reference"
    assert STAR_ALIGNMENT_NODE_DEFINITION.category_label_text is not None
    assert (
        STAR_ALIGNMENT_NODE_DEFINITION.category_label_text.english_text_value,
        STAR_ALIGNMENT_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Registration & Stacking", "配准与叠加")
    (star_alignment_preview,) = [
        star_alignment_component
        for star_alignment_component in STAR_ALIGNMENT_NODE_DEFINITION.declared_component_descriptors
        if isinstance(star_alignment_component, NodePreviewComponent)
    ]
    assert star_alignment_preview.preview_source_ports == (
        SOURCE_IMAGE_INPUT,
        REFERENCE_IMAGE_INPUT,
        ALIGNED_IMAGE_OUTPUT,
    )


def test_rejects_images_that_are_not_grayscale_or_rgb():
    """Reject image planes that are neither grayscale nor three-channel RGB."""
    invalid_image_pixels = numpy.zeros((4, 8, 8), dtype=numpy.float32)
    with pytest.raises(ValueError, match="grayscale or RGB"):
        register_image_to_reference(invalid_image_pixels, invalid_image_pixels)
    with pytest.raises(ValueError, match="grayscale or RGB"):
        register_image_to_reference(invalid_image_pixels[0], invalid_image_pixels[:3])


def test_star_alignment_preserves_matching_failure_cause():
    """A blank field must surface the matching failure without producing a result."""
    blank_image_pixels = numpy.zeros((64, 64), dtype=numpy.float32)
    with pytest.raises(ValueError, match="failed matching stars") as star_matching_failure:
        register_image_to_reference(blank_image_pixels, blank_image_pixels)
    assert isinstance(star_matching_failure.value.__cause__, ValueError)


def test_rgb_star_mask_excludes_any_invalid_channel_but_warps_each_independently(monkeypatch):
    """One bad color must exclude the star but leave the other channel samples usable."""
    import astroalign

    moving_rgb_pixels = numpy.ones((3, 3, 4), dtype=numpy.float32)
    moving_rgb_pixels[1, 1, 2] = numpy.inf
    reference_rgb_pixels = numpy.ones_like(moving_rgb_pixels)

    def find_identity_transform(moving_luminance_pixels, fixed_luminance_pixels):
        """Check the star masks and use an identity warp for independent channel checks.

        Args:
            moving_luminance_pixels: Source brightness with one invalid green pixel.
            fixed_luminance_pixels: Fully finite reference brightness.
        """
        assert moving_luminance_pixels.mask.sum() == 1
        assert moving_luminance_pixels.mask[1, 2]
        assert not fixed_luminance_pixels.mask.any()
        return SimilarityTransform(), None

    monkeypatch.setattr(astroalign, "find_transform", find_identity_transform)
    aligned_rgb_pixels = register_image_to_reference(moving_rgb_pixels, reference_rgb_pixels)
    assert numpy.isnan(aligned_rgb_pixels[1, 1, 2])
    numpy.testing.assert_array_equal(aligned_rgb_pixels[[0, 2]], moving_rgb_pixels[[0, 2]])
    assert numpy.isinf(moving_rgb_pixels[1, 1, 2])


def test_monochrome_alignment_reuses_the_masked_plane_for_warp(monkeypatch):
    """Finding stars and interpolating a monochrome image use the same masked samples."""
    import astroalign

    source_image_pixels = numpy.ones((4, 5), dtype=numpy.float32)
    source_image_pixels[1, 2] = numpy.nan
    find_transform_mock = Mock(return_value=(SimilarityTransform(), None))
    apply_transform_mock = Mock(wraps=astroalign.apply_transform)
    monkeypatch.setattr(astroalign, "find_transform", find_transform_mock)
    monkeypatch.setattr(astroalign, "apply_transform", apply_transform_mock)
    aligned_image_pixels = register_image_to_reference(source_image_pixels, numpy.ones_like(source_image_pixels))
    numpy.testing.assert_array_equal(aligned_image_pixels, source_image_pixels)
    assert find_transform_mock.call_args.args[0] is apply_transform_mock.call_args.args[1]


@pytest.mark.parametrize("bayer_header_target", ["image", "reference"])
def test_execute_rejects_raw_cfa(tmp_path, bayer_header_target):
    """Reject Bayer CFA headers on either the source or reference input."""
    image_file_path = tmp_path / "image.fits"
    reference_file_path = tmp_path / "reference.fits"
    image_fits_header = fits.Header(
        {"BAYERPAT": "RGGB"} if bayer_header_target == "image" else {}
    )
    reference_fits_header = fits.Header(
        {"BAYERPAT": "RGGB"} if bayer_header_target == "reference" else {}
    )
    synthetic_image_pixels = numpy.zeros((8, 8), dtype=numpy.float32)
    fits.writeto(image_file_path, synthetic_image_pixels, image_fits_header)
    fits.writeto(reference_file_path, synthetic_image_pixels, reference_fits_header)
    node_execution_context = NodeExecutionContext(
        {
            SOURCE_IMAGE_INPUT: image_file_path,
            REFERENCE_IMAGE_INPUT: reference_file_path,
        },
        {ALIGNED_IMAGE_OUTPUT: (tmp_path / "result.fits",)},
        BasicNodesEnvironment(),
        lambda: None,
    )

    with pytest.raises(ValueError, match="Debayer"):
        run_star_alignment_node(node_execution_context)


def test_alignment_uses_reference_dimensions(synthetic_star_field):
    """Return an aligned image whose dimensions and grid match the reference."""
    reference_star_pixels = synthetic_star_field
    padded_moving_pixels = numpy.pad(reference_star_pixels, ((2, 3), (5, 7)))
    aligned_star_pixels = register_image_to_reference(
        padded_moving_pixels, reference_star_pixels
    )
    assert aligned_star_pixels.shape == reference_star_pixels.shape
    assert aligned_star_pixels.shape != padded_moving_pixels.shape
    # Registration interpolates intensities. Check the positions on the reference grid.
    expected_star_centers = _locate_star_centers(reference_star_pixels)
    assert len(expected_star_centers) >= 20
    _assert_star_positions(aligned_star_pixels, expected_star_centers)
