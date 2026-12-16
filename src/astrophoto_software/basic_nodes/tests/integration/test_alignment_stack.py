"""Measure known star displacements and rejection on finite samples only."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError


def test_registration_preserves_exposure_and_uses_reference_grid(stars, execute, write):
    src = write("src.fit", np.roll(stars, 4, axis=1)[::-1], "BOTTOM-UP", 90)
    ref = write("ref.fit", stars)
    result, mask = execute("AstroPhotoStarAlignment", image=src, reference=ref)
    header = fits.getheader(result)
    assert header["EXPTIME"] == 90 and header["ROWORDER"] == "TOP-DOWN"
    assert "BUNIT" not in fits.getheader(mask)


def test_unmatchable(write, stars, execute):
    blank = write("blank.fit", np.zeros_like(stars))
    with pytest.raises(StorageError, match="matching stars"):
        execute("AstroPhotoStarAlignment", image=blank, reference=blank)
    with pytest.raises(StorageError, match="channel counts"):
        execute("AstroPhotoStarAlignment", image=blank, reference=write("rgb.fit", np.stack([stars] * 3)))


@pytest.mark.parametrize("values, expected", [([1, 3, 9], 3), ([1, 3, 5, 9], 4)])
def test_median(values, expected, write, tmp_path, execute):
    for i, value in enumerate(values):
        data = np.full((8, 8), float(value))
        data[0, 0] = np.nan
        if not i:
            data[0, 1] = np.nan
        write(f"in/{i}.fit", data if i % 2 else data[::-1], "TOP-DOWN" if i % 2 else "BOTTOM-UP")
    folder = str(tmp_path / "in")
    path, = execute("AstroPhotoMedianStack", frames=folder)
    out = fits.getdata(path, memmap=False)
    assert np.isnan(out[-1, 0]) and out[-1, 1] == np.median(values[1:])
    assert (out[:-1] == expected).all()
    write("in/z.fit", np.ones((9, 8)))
    with pytest.raises(StorageError):
        execute("AstroPhotoMedianStack", frames=folder)


def test_rejection_denominator(write, tmp_path, execute):
    for i, value in enumerate([1, 1, 1, 1, 100]):
        data = np.full((8, 8), float(value))
        data[0, 0] = np.nan
        if not i:
            data[0, 1] = np.nan
        data[0, 2] = [1, 2, 3, 4, 7][i]
        write(f"in/{i}.fit", data)
    for high, tail in [(3., 3.4), (2., 2.5)]:
        result, rejection = execute("AstroPhotoSigmaClippingStack", frames=str(tmp_path / "in"),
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
    aligned, masks = execute("AstroPhotoStarAlignmentBatch", image=selected, reference=ref)
    for folder in (aligned, masks):
        assert sorted(p.name for p in Path(folder).iterdir()) == ["0.fit", "1.fit", "2.fit"]
    stacked, rejected = execute("AstroPhotoSigmaClippingStack", key="5", frames=aligned)
    result = fits.getdata(stacked, memmap=False)
    only_reference = (fits.getdata(Path(masks) / "1.fit") == 1) & (fits.getdata(Path(masks) / "0.fit") == 0)
    assert only_reference.any()
    np.testing.assert_allclose(result[only_reference], fits.getdata(Path(aligned) / "0.fit")[only_reference])
    np.testing.assert_array_equal(fits.getdata(rejected)[only_reference], 0)
    assert np.unravel_index(result.argmax(), result.shape) == np.unravel_index(stars.argmax(), stars.shape)
