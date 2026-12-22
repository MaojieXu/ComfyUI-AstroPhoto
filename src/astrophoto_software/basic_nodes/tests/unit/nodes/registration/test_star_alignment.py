"""Measure registration errors independently of FITS serialization."""

import numpy as np
import pytest
from astropy.io import fits
from scipy.ndimage import maximum_filter, rotate
from scipy.spatial import cKDTree

from astrophoto.node_sdk import NodeContext, Preview
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.registration import star_alignment
from astrophoto_software.basic_nodes.nodes.registration.star_alignment import NODE, RESULT, align


def _centers(plane):
    return np.argwhere((maximum_filter(plane, 9) == plane) & (plane > 0.15))


@pytest.mark.parametrize("angle", [0, 2])
def test_common_rgb_transform_aligns_all_channels(stars, angle):
    shifted = np.roll(stars, 4, axis=1)
    moving = rotate(shifted, angle, reshape=False) if angle else shifted
    rgb = np.stack([moving, moving * 2, moving * 3]).astype(np.float32)
    data = align(rgb, np.stack([stars] * 3).astype(np.float32))

    gaps = np.isnan(data)
    assert gaps.all(axis=0).any() and (~gaps.all(axis=0)).any()
    np.testing.assert_array_equal(gaps[0], gaps[1])
    np.testing.assert_array_equal(gaps[0], gaps[2])

    expected = _centers(stars)
    assert len(expected) >= 20
    for gain, plane in enumerate(data, 1):
        measured = _centers(plane / gain)
        distances, _ = cKDTree(measured).query(expected)
        assert np.median(distances) <= 0.5
        assert np.max(distances) <= 1.5


def test_uncovered_and_invalid_source_pixels_become_nan(stars):
    moving = np.roll(stars, 4, axis=1).astype(np.float32)
    rgb = np.stack([moving, moving * 2, moving * 3]).astype(np.float32)
    rgb[:, 10:20, 10:20] = np.nan

    data = align(rgb, np.stack([stars] * 3).astype(np.float32))

    assert np.isnan(data[:, :, -4:]).all()
    assert np.isnan(data[:, 12:18, 8:14]).all()
    assert np.isfinite(data[:, 100:120, 100:120]).all()


def test_star_alignment_declares_no_parameters_and_single_output():
    assert NODE.node_id == "AstroPhotoStarAlignmentV2"
    assert NODE.parameters == ()
    assert NODE.outputs == (RESULT,)
    assert star_alignment.IMAGE.id == "image"
    assert star_alignment.REFERENCE.id == "reference"
    assert NODE.category is not None
    assert (NODE.category.en, NODE.category.zh) == ("Registration & Stacking", "配准与叠加")
    (preview,) = [component for component in NODE.components if isinstance(component, Preview)]
    assert preview.sources == (star_alignment.IMAGE, star_alignment.REFERENCE, RESULT)


def test_rejects_images_that_are_not_grayscale_or_rgb():
    pixels = np.zeros((4, 8, 8), dtype=np.float32)
    with pytest.raises(ValueError, match="grayscale or RGB"):
        align(pixels, pixels)


@pytest.mark.parametrize("bayer_input", ["image", "reference"])
def test_execute_rejects_raw_cfa(tmp_path, bayer_input):
    image_path = tmp_path / "image.fits"
    reference_path = tmp_path / "reference.fits"
    image_header = fits.Header({"BAYERPAT": "RGGB"} if bayer_input == "image" else {})
    reference_header = fits.Header({"BAYERPAT": "RGGB"} if bayer_input == "reference" else {})
    pixels = np.zeros((8, 8), dtype=np.float32)
    fits.writeto(image_path, pixels, image_header)
    fits.writeto(reference_path, pixels, reference_header)
    ctx = NodeContext(
        {star_alignment.IMAGE: image_path, star_alignment.REFERENCE: reference_path},
        {RESULT: (tmp_path / "result.fits",)},
        BasicNodesEnvironment(),
        lambda: None,
    )

    with pytest.raises(ValueError, match="Debayer"):
        star_alignment.execute(ctx)


def test_alignment_uses_reference_dimensions(stars):
    reference = stars.astype(np.float32)
    moving = np.pad(reference, ((2, 3), (5, 7)))
    aligned = align(moving, reference)
    assert aligned.shape == reference.shape != moving.shape
    # Registration interpolates intensities. Check the positions on the reference grid.
    expected = _centers(reference)
    assert len(expected) >= 20
    distances, _ = cKDTree(_centers(aligned)).query(expected)
    assert np.median(distances) <= 0.5
    assert np.max(distances) <= 1.5
