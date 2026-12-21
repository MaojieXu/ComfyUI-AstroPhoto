"""Exercise Image Calibration through real FITS files, batches, and previews."""

import numpy as np
import pytest


def _light_expected(image, bias, dark, flat, *, dark_contains_bias, normalization, offset):
    numerator = image - dark if dark_contains_bias else image - bias - dark
    positive = np.isfinite(flat) & (flat > 0.0)
    if normalization == "median":
        factor = np.median(flat[positive])
    elif normalization == "mean":
        factor = np.mean(flat[positive], dtype=np.float64)
    else:
        factor = 1.0
    return numerator / (flat / factor) + offset


def test_light_single_and_batch_calibration_with_optional_masters(runner):
    first = np.array(
        [
            [[10.0, 20.0], [30.0, 40.0]],
            [[15.0, 25.0], [35.0, 45.0]],
            [[5.0, 10.0], [15.0, 20.0]],
        ],
        dtype=np.float32,
    )
    second = first + np.asarray([3.0, 2.0, 1.0], dtype=np.float32)[:, None, None]
    bias = np.full_like(first, 1.0)
    dark = np.full_like(first, 2.0)
    flat = np.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[10.0, 20.0], [30.0, 40.0]],
            [[100.0, 200.0], [300.0, 400.0]],
        ],
        dtype=np.float32,
    )
    inputs = runner.publish(
        {"image": [first, second], "master_bias": bias, "master_dark": dark, "master_flat": flat},
        exposures={"image.0": 41.0, "image.1": 42.0, "master_bias": 99.0, "master_dark": 99.0, "master_flat": 99.0},
    )
    parameters = {
        "master_bias": inputs["master_bias"],
        "master_dark": inputs["master_dark"],
        "master_flat": inputs["master_flat"],
        "dark_contains_bias": False,
        "flat_normalization": "mean",
        "output_offset": 0.125,
    }

    single = runner.run("AstroPhotoImageCalibration", {"image": inputs["image"][0], **parameters})
    result, header = runner.read(runner.refs("AstroPhotoImageCalibration", single)[0], formal=True)
    expected = _light_expected(
        first,
        bias,
        dark,
        flat,
        dark_contains_bias=False,
        normalization="mean",
        offset=0.125,
    )
    np.testing.assert_allclose(result, expected, atol=2e-5)
    assert header["EXPTIME"] == 41.0
    assert header["ROWORDER"] == "TOP-DOWN"
    assert header["BUNIT"] == "adu"

    batch = runner.run(
        "AstroPhotoImageCalibrationBatch",
        {"image": inputs["image"], **parameters},
    )
    refs = runner.refs("AstroPhotoImageCalibrationBatch", batch)
    assert [ref.port for ref in refs] == ["result.0", "result.1"]
    for ref, source, exposure in zip(refs, (first, second), (41.0, 42.0), strict=True):
        data, batch_header = runner.read(ref, formal=True)
        expected = _light_expected(
            source,
            bias,
            dark,
            flat,
            dark_contains_bias=False,
            normalization="mean",
            offset=0.125,
        )
        np.testing.assert_allclose(data, expected, atol=2e-5)
        assert batch_header["EXPTIME"] == exposure
        assert data.shape == source.shape


def test_flat_calibration_preserves_negative_values_and_omits_unused_masters(runner):
    image = np.array([[-10.0, 20.0], [30.0, 40.0]], dtype=np.float32)
    bias = np.array([[1.0, 1.0], [1.0, 1.0]], dtype=np.float32)
    inputs = runner.publish({"image": image, "master_bias": bias}, exposures={"image": 12.0, "master_bias": 77.0})

    publication = runner.run(
        "AstroPhotoImageCalibration",
        {
            "image": inputs["image"],
            "master_bias": inputs["master_bias"],
            "calibration_type": "flat",
            "normalize_flat_output": True,
            "flat_normalization": "median",
        },
    )
    result, header = runner.read(runner.refs("AstroPhotoImageCalibration", publication)[0], formal=True)
    calibrated = image - bias
    positive = np.isfinite(calibrated) & (calibrated > 0.0)
    expected = calibrated / np.median(calibrated[positive])
    np.testing.assert_allclose(result, expected, atol=1e-6)
    assert result.min() < 0
    assert header["EXPTIME"] == 12.0


def test_missing_optional_master_succeeds_while_invalid_connections_and_shapes_fail(runner):
    image = np.ones((4, 4), dtype=np.float32) * 8.0
    bias = np.ones((4, 4), dtype=np.float32) * 2.0
    dark = np.ones((4, 4), dtype=np.float32)
    inputs = runner.publish(
        {
            "image": image,
            "master_bias": bias,
            "master_dark": dark,
            "wide": np.ones((4, 5), dtype=np.float32),
            "larger": np.ones((5, 5), dtype=np.float32),
        }
    )

    only_bias = runner.run("AstroPhotoImageCalibration", {"image": inputs["image"], "master_bias": inputs["master_bias"]})
    result, _ = runner.read(runner.refs("AstroPhotoImageCalibration", only_bias)[0], formal=True)
    np.testing.assert_array_equal(result, image - bias)

    with pytest.raises(ValueError, match="requires at least one calibration master"):
        runner.run("AstroPhotoImageCalibration", {"image": inputs["image"]})
    with pytest.raises(ValueError, match="does not accept master_dark"):
        runner.run(
            "AstroPhotoImageCalibration",
            {"image": inputs["image"], "master_dark": inputs["master_dark"], "calibration_type": "flat"},
        )

    with pytest.raises(ValueError, match="master_bias original dimensions"):
        runner.run("AstroPhotoImageCalibration", {"image": inputs["image"], "master_bias": inputs["wide"]})
    with pytest.raises(ValueError, match="rejects master_bias with master_dark"):
        runner.run(
            "AstroPhotoImageCalibration",
            {
                "image": inputs["image"],
                "master_bias": inputs["master_bias"],
                "master_dark": inputs["master_dark"],
            },
        )

    with pytest.raises(ValueError, match="original dimensions"):
        runner.run(
            "AstroPhotoImageCalibration",
            {"image": inputs["image"], "master_bias": inputs["larger"]},
            preview=True,
        )


def test_preview_scales_light_and_master_references_together(runner):
    image = np.full((4, 4), 10.0, dtype=np.float32)
    bias = np.full((4, 4), 1.0, dtype=np.float32)
    dark = np.full((4, 4), 2.0, dtype=np.float32)
    flat = np.full((4, 4), 2.0, dtype=np.float32)
    inputs = runner.publish({"image": image, "master_bias": bias, "master_dark": dark, "master_flat": flat})

    trial = runner.run(
        "AstroPhotoImageCalibration",
        {
            "image": inputs["image"],
            "master_bias": inputs["master_bias"],
            "master_dark": inputs["master_dark"],
            "master_flat": inputs["master_flat"],
            "dark_contains_bias": False,
        },
        preview=True,
    )
    ref = runner.refs("AstroPhotoImageCalibration", trial)[0]
    data, _ = runner.read(ref, formal=False)
    assert data.shape == (2, 2)
    np.testing.assert_allclose(data, 7.0, atol=1e-6)
