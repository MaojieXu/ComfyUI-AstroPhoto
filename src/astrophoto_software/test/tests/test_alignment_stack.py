"""Measure known star displacements and rejection on finite samples only."""

import numpy as np
import pytest
from astropy.io import fits
from scipy.ndimage import rotate, maximum_filter
from scipy.spatial import cKDTree

from astrophoto.core.errors import StorageError


@pytest.mark.parametrize("angle", [0, 2])
def test_fixed_reference(stars, execute, write, angle):
    shifted = np.roll(stars, 4, axis=1)
    moving = rotate(shifted, angle, reshape=False) if angle else shifted
    rgb = np.stack([moving, moving * 2, moving * 3])
    src = write("src.fit", rgb[:, ::-1], "BOTTOM-UP", 90)
    ref = write("ref.fit", np.stack([stars] * 3))
    result, mask = execute("TestStarAlignment", image=src, reference=ref, max_control_points=40, detection_sigma=4., min_area=4)
    data, header = fits.getdata(result, header=True, memmap=False)
    gaps, mh = fits.getdata(mask, header=True, memmap=False)
    assert header["EXPTIME"] == 90 and header["ROWORDER"] == "TOP-DOWN" and "BUNIT" not in mh
    assert gaps.shape == stars.shape and set(np.unique(gaps)) == {0, 1}
    np.testing.assert_array_equal(np.isnan(data).all(axis=0), gaps == 1)
    # Interpolation clips the brightest values and pads borders. Compare geometry
    # independently on each channel, including fainter stars away from the edge.
    def centers(plane):
        return np.argwhere((maximum_filter(plane, 9) == plane) & (plane > 0.15))

    expected = centers(stars)
    assert len(expected) >= 20
    for gain, plane in enumerate(data, 1):
        measured = centers(plane / gain)
        distances, _ = cKDTree(measured).query(expected)
        assert np.median(distances) <= 0.5
        assert np.max(distances) <= 1.5


def test_unmatchable(write, stars, execute):
    blank = write("blank.fit", np.zeros_like(stars))
    with pytest.raises(StorageError, match="matching stars"):
        execute("TestStarAlignment", image=blank, reference=blank)
    with pytest.raises(StorageError, match="channel counts"):
        execute("TestStarAlignment", image=blank, reference=write("rgb.fit", np.stack([stars] * 3)))


@pytest.mark.parametrize("values, expected", [([1, 3, 9], 3), ([1, 3, 5, 9], 4)])
def test_median(values, expected, write, tmp_path, execute):
    for i, value in enumerate(values):
        data = np.full((8, 8), float(value))
        data[0, 0] = np.nan
        if not i:
            data[0, 1] = np.nan
        write(f"in/{i}.fit", data if i % 2 else data[::-1], "TOP-DOWN" if i % 2 else "BOTTOM-UP")
    folder = str(tmp_path / "in")
    path, = execute("TestMedianStack", frames=folder)
    out = fits.getdata(path, memmap=False)
    assert np.isnan(out[-1, 0]) and out[-1, 1] == np.median(values[1:])
    assert (out[:-1] == expected).all()
    write("in/z.fit", np.ones((9, 8)))
    with pytest.raises(StorageError):
        execute("TestMedianStack", frames=folder)


def test_rejection_denominator(write, tmp_path, execute):
    for i, value in enumerate([1, 1, 1, 1, 100]):
        data = np.full((8, 8), float(value))
        data[0, 0] = np.nan
        if not i:
            data[0, 1] = np.nan
        data[0, 2] = [1, 2, 3, 4, 7][i]
        write(f"in/{i}.fit", data)
    for high, tail in [(3., 3.4), (2., 2.5)]:
        result, rejection = execute("TestSigmaClippingStack", frames=str(tmp_path / "in"),
                                    sigma_low=3., sigma_high=high, max_iterations=1)
        out = fits.getdata(result, memmap=False)
        fractions = fits.getdata(rejection, memmap=False)
        assert np.isnan(out[0, 0]) and np.isnan(fractions[0, 0])
        assert out[0, 2] == pytest.approx(tail)
        assert fractions[0, 1] == 0.25 and out[0, 1] == 1
        np.testing.assert_allclose(fractions[1:], 0.2)
        np.testing.assert_array_equal(out[1:], 1)


def test_selection_reference_alignment_stack(write, stars, execute, tmp_path):
    import json
    from pathlib import Path

    for index, dx in enumerate((0, 4, 4)):
        write(f"set/{index}.fit", np.roll(stars, dx, axis=1))
    write("set/3.fit", np.zeros_like(stars))
    selected, = execute("AstroPhotoExtractFiles", key="2", folder_path=str(tmp_path / "set"),
                        selection=json.dumps(["0.fit", "1.fit", "2.fit"]))
    ref, = execute("AstroPhotoExtractFile", key="3", folder_path=selected, selection="0.fit")
    aligned, masks = execute("TestStarAlignmentBatch", image=selected, reference=ref)
    for folder in (aligned, masks):
        assert sorted(p.name for p in Path(folder).iterdir()) == ["0.fit", "1.fit", "2.fit"]
    stacked, rejected = execute("TestSigmaClippingStack", key="5", frames=aligned)
    result = fits.getdata(stacked, memmap=False)
    only_reference = (fits.getdata(Path(masks) / "1.fit") == 1) & (fits.getdata(Path(masks) / "0.fit") == 0)
    assert only_reference.any()
    np.testing.assert_allclose(result[only_reference], fits.getdata(Path(aligned) / "0.fit")[only_reference])
    np.testing.assert_array_equal(fits.getdata(rejected)[only_reference], 0)
    assert np.unravel_index(result.argmax(), result.shape) == np.unravel_index(stars.argmax(), stars.shape)
