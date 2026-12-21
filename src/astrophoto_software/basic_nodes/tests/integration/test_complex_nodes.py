"""Exercise migrated pixel, color, geometry, background, filter, alignment and stack nodes."""

import json

import numpy as np
import pytest
from scipy.ndimage import maximum_filter


def _value(runner, node_id, publication, port="result"):
    ref = runner.refs(node_id, publication, port)[0]
    return (*runner.read(ref, formal=publication.kind == "output"), ref)


def test_add_and_merge_rgb(runner):
    left = np.arange(16, dtype=np.float32).reshape(4, 4)
    right = left[::-1] + 2
    wide = np.zeros((4, 5), dtype=np.float32)
    inputs = runner.publish({"left": left, "right": right, "wide": wide}, orders={"right": "BOTTOM-UP"})

    added = runner.run("AstroPhotoAdd", {"left": inputs["left"], "right": inputs["right"]})
    data, header, _ = _value(runner, "AstroPhotoAdd", added)
    np.testing.assert_array_equal(data, left + right)
    assert header["EXPTIME"] == 30

    with pytest.raises(ValueError, match="original image dimensions"):
        runner.run("AstroPhotoAdd", {"left": inputs["left"], "right": inputs["wide"]}, preview=True)

    color_inputs = runner.publish(
        {"red": left, "green": right, "blue": left + 10, "wide_green": np.zeros((5, 4), dtype=np.float32)}, orders={"green": "BOTTOM-UP"}
    )
    merged = runner.run(
        "AstroPhotoMergeRGB",
        {"red": color_inputs["red"], "green": color_inputs["green"], "blue": color_inputs["blue"]},
    )
    rgb, header, _ = _value(runner, "AstroPhotoMergeRGB", merged)
    np.testing.assert_array_equal(rgb, np.stack([left, right, left + 10]))
    assert header["CTYPE3"] == "RGB"
    assert "BAYERPAT" not in header

    with pytest.raises(ValueError, match="original channel dimensions"):
        runner.run(
            "AstroPhotoMergeRGB",
            {"red": color_inputs["red"], "green": color_inputs["wide_green"], "blue": color_inputs["blue"]},
            preview=True,
        )


def test_threshold_modes_and_parameter_display_range(runner):
    pixels = np.array([[0, 2], [5, 8]], dtype=np.float32)
    inputs = runner.publish({"image": pixels}, ranges={"image": (0.0, 10.0)})

    binary = runner.run(
        "AstroPhotoThreshold",
        {"image": inputs["image"], "level": 0.5, "mode": "binary", "inclusive": True},
    )
    binary_data, _, binary_ref = _value(runner, "AstroPhotoThreshold", binary)
    np.testing.assert_array_equal(binary_data, [[0, 0], [1, 1]])
    assert runner.results.info(binary_ref).display_range == (0.0, 1.0)

    kept = runner.run(
        "AstroPhotoThreshold",
        {"image": inputs["image"], "units": "physical", "physical_level": 5.0, "mode": "keep", "inclusive": False},
    )
    kept_data, _, kept_ref = _value(runner, "AstroPhotoThreshold", kept)
    np.testing.assert_array_equal(kept_data, [[0, 0], [0, 8]])
    assert runner.results.info(kept_ref).display_range == (0.0, 10.0)


def test_color_nodes_and_batch_order(runner):
    rgb = np.stack(
        [
            np.full((4, 4), 0.1, dtype=np.float32),
            np.full((4, 4), 0.2, dtype=np.float32),
            np.full((4, 4), 0.4, dtype=np.float32),
        ]
    )
    batch = runner.publish(
        {"image": [rgb, rgb * 2]},
        exposures={"image.0": 31, "image.1": 32},
    )
    balanced = runner.run(
        "AstroPhotoColorBalanceBatch",
        {"image": batch["image"], "red_gain": 2.0, "green_gain": 0.5, "blue_gain": 1.0},
    )
    refs = runner.refs("AstroPhotoColorBalanceBatch", balanced)
    assert [ref.port for ref in refs] == ["result.0", "result.1"]
    for ref, frame, exposure in zip(refs, (1, 2), (31, 32), strict=True):
        data, header = runner.read(ref, formal=True)
        expected = rgb * frame * np.asarray([2.0, 0.5, 1.0])[:, None, None]
        np.testing.assert_allclose(data, expected)
        assert header["EXPTIME"] == exposure

    contrast = runner.run(
        "AstroPhotoContrastBatch",
        {"image": batch["image"], "contrast": 2.0, "pivot": 0.25},
    )
    refs = runner.refs("AstroPhotoContrastBatch", contrast)
    data, _ = runner.read(refs[1], formal=True)
    np.testing.assert_allclose(data, (rgb * 2 - 0.25) * 2 + 0.25)

    saturation = runner.run(
        "AstroPhotoSaturationBatch",
        {"image": batch["image"], "saturation": 0.0},
    )
    refs = runner.refs("AstroPhotoSaturationBatch", saturation)
    data, _ = runner.read(refs[0], formal=True)
    luminance = rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722
    np.testing.assert_allclose(data, np.stack([luminance] * 3))


def test_split_planes_outputs_and_batch(runner):
    first = np.arange(35, dtype=np.float32).reshape(5, 7)
    second = first + 100
    inputs = runner.publish({"frames": [first, second]})

    single = runner.run("AstroPhotoSplitPlanes", {"image": inputs["frames"][0]})
    for port, expected in zip(
        ("red", "green_1", "green_2", "blue"),
        (first[0::2, 0::2], first[0::2, 1::2], first[1::2, 0::2], first[1::2, 1::2]),
        strict=True,
    ):
        data, header, _ = _value(runner, "AstroPhotoSplitPlanes", single, port)
        np.testing.assert_array_equal(data, expected)
        assert "BAYERPAT" not in header

    batch = runner.run("AstroPhotoSplitPlanesBatch", {"image": inputs["frames"]})
    for port, expected in (
        ("red", first[0::2, 0::2]),
        ("green_1", first[0::2, 1::2]),
        ("green_2", first[1::2, 0::2]),
        ("blue", first[1::2, 1::2]),
    ):
        refs = runner.refs("AstroPhotoSplitPlanesBatch", batch, port)
        assert [ref.port for ref in refs] == [f"{port}.0", f"{port}.1"]
        data, _ = runner.read(refs[0], formal=True)
        np.testing.assert_array_equal(data, expected)


@pytest.mark.parametrize("batch", [False, True])
def test_split_preview_reports_each_full_plane_and_supports_crop(runner, batch):
    image = np.arange(35, dtype=np.float32).reshape(5, 7)
    inputs = runner.publish({"image": [image, image] if batch else image})
    node = "AstroPhotoSplitPlanesBatch" if batch else "AstroPhotoSplitPlanes"
    publication = runner.run(node, inputs, preview=True, frame=1 if batch else None)
    for port, expected in zip(("red", "green_1", "green_2", "blue"), ((4, 3), (3, 3), (4, 2), (3, 2)), strict=True):
        (ref,) = runner.refs(node, publication, port)
        assert runner.results.info(ref).original_size == expected
    (red,) = runner.refs(node, publication, "red")
    cropped = runner.run("AstroPhotoCrop", {"image": red, "area": "[0,1,4,2]"}, preview=True)
    (result,) = runner.refs("AstroPhotoCrop", cropped)
    assert runner.results.info(result).placement == (0, 1, 4, 2)


def test_spatial_nodes_use_display_coordinates_on_bottom_up_fits(runner):
    display = np.arange(80, dtype=np.float32).reshape(8, 10)
    stored = display[::-1]
    inputs = runner.publish(
        {"image": stored, "frames": [stored, stored + 1]},
        orders={"image": "BOTTOM-UP", "frames.0": "BOTTOM-UP", "frames.1": "BOTTOM-UP"},
    )

    cropped = runner.run("AstroPhotoCrop", {"image": inputs["image"], "area": "[2,1,4,3]"})
    data, header, ref = _value(runner, "AstroPhotoCrop", cropped)
    np.testing.assert_array_equal(data[::-1], display[1:4, 2:6])
    assert header["ROWORDER"] == "BOTTOM-UP"
    assert "BAYERPAT" not in header
    assert runner.results.info(ref).placement == (2, 1, 4, 3)

    points = ((1, 0), (3, 4))
    subtracted = runner.run(
        "AstroPhotoSubtractPointMean",
        {"image": inputs["image"], "sample_points": json.dumps(points)},
    )
    data, _, _ = _value(runner, "AstroPhotoSubtractPointMean", subtracted)
    level = display[[0, 4], [1, 3]].mean()
    np.testing.assert_allclose(data[::-1], display - level)

    region = runner.run(
        "AstroPhotoSubtractRegionMean",
        {"image": inputs["image"], "background_reference": "[1,2,3,2]"},
    )
    data, _, _ = _value(runner, "AstroPhotoSubtractRegionMean", region)
    expected = display - display[2:4, 1:4].mean()
    np.testing.assert_allclose(data[::-1], expected)

    batch = runner.run(
        "AstroPhotoCropBatch",
        {"image": inputs["frames"], "area": "[2,1,4,3]"},
    )
    refs = runner.refs("AstroPhotoCropBatch", batch)
    assert len(refs) == 2
    for index, ref in enumerate(refs):
        data, _ = runner.read(ref, formal=True)
        np.testing.assert_array_equal(data[::-1], (display + index)[1:4, 2:6])


def test_background_extraction_outputs_and_batch(runner):
    y, x = np.mgrid[-1:1:32j, -1:1:32j]
    sky = 0.3 + 0.05 * x + 0.02 * y + 0.01 * x * y
    image = np.stack([sky, sky + 0.2, sky * 2]).astype(np.float32)
    inputs = runner.publish({"image": image, "frames": [image, image * 0.5]})
    regions = [{"x": px, "y": py, "width": 1, "height": 1} for py in (4, 12, 20, 28) for px in (4, 12, 20, 28)]
    settings = {
        "sample_regions": json.dumps(regions),
        "degree": 2,
        "rejection_sigma": 2.5,
        "strength": 0.5,
        "preserve_background": False,
    }

    corrected = runner.run("AstroPhotoBackgroundExtraction", {"image": inputs["image"], **settings})
    result, _, _ = _value(runner, "AstroPhotoBackgroundExtraction", corrected, "result")
    background, _, _ = _value(runner, "AstroPhotoBackgroundExtraction", corrected, "background")
    np.testing.assert_allclose(background, image, atol=1e-4)
    np.testing.assert_allclose(result, image * 0.5, atol=1e-4)

    batch = runner.run("AstroPhotoBackgroundExtractionBatch", {"image": inputs["frames"], **settings})
    for port in ("result", "background"):
        refs = runner.refs("AstroPhotoBackgroundExtractionBatch", batch, port)
        assert len(refs) == 2
        data, _ = runner.read(refs[1], formal=True)
        expected = image * 0.5 if port == "background" else image * 0.25
        np.testing.assert_allclose(data, expected, atol=1e-4)

    divided = runner.run(
        "AstroPhotoBackgroundExtraction",
        {"image": inputs["image"], **settings, "correction": "division", "strength": 1.0, "offset": 0.1},
    )
    divided_result, _, _ = _value(runner, "AstroPhotoBackgroundExtraction", divided, "result")
    divided_background, _, _ = _value(runner, "AstroPhotoBackgroundExtraction", divided, "background")
    level = np.median(divided_background, axis=(-2, -1), keepdims=True)
    expected_division = image * ((1.0 - 1.0) + 1.0 * level / divided_background) + 0.1
    np.testing.assert_allclose(divided_result, expected_division, atol=1e-4)


def test_background_neutralization_and_independent_sampling(runner):
    pixels = np.empty((3, 12, 14), dtype=np.float32)
    pixels[:] = np.asarray([1.0, 2.0, 3.0], dtype=np.float32)[:, None, None]
    bases = ((1.0, 2.0, 3.0), (4.0, 8.0, 12.0), (20.0, 10.0, 6.0))
    for x, base in zip((0, 4, 8), bases, strict=True):
        block = np.broadcast_to(np.asarray(base, dtype=np.float32)[:, None, None], (3, 2, 2)).copy()
        block[:, 0, 0] += 10.0
        pixels[:, 0:2, x : x + 2] = block
    regions = json.dumps([{"x": x, "y": 0, "width": 2, "height": 2} for x in (0, 4, 8)])
    inputs = runner.publish(
        {"image": pixels, "frames": [pixels, pixels + 2.0]},
        exposures={"frames.0": 41.0, "frames.1": 42.0},
    )
    common = {
        "sample_regions": regions,
        "pixel_method": "none",
        "target": "custom",
        "custom_target": 0.0,
    }

    median_boxes = runner.run(
        "AstroPhotoBackgroundNeutralization",
        {"image": inputs["image"], **common, "sample_statistic": "median", "aggregate": "mean"},
    )
    result, header, _ = _value(runner, "AstroPhotoBackgroundNeutralization", median_boxes)
    expected = pixels - np.asarray([25.0 / 3.0, 20.0 / 3.0, 7.0], dtype=np.float32)[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-5)
    assert header["EXPTIME"] == 30

    mean_boxes = runner.run(
        "AstroPhotoBackgroundNeutralization",
        {"image": inputs["image"], **common, "sample_statistic": "mean", "aggregate": "median"},
    )
    result, _, _ = _value(runner, "AstroPhotoBackgroundNeutralization", mean_boxes)
    expected = pixels - np.asarray([6.5, 10.5, 8.5], dtype=np.float32)[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-5)

    batch = runner.run(
        "AstroPhotoBackgroundNeutralizationBatch",
        {"image": inputs["frames"], **common, "target": "median"},
    )
    refs = runner.refs("AstroPhotoBackgroundNeutralizationBatch", batch)
    assert [ref.port for ref in refs] == ["result.0", "result.1"]
    correction = np.asarray([2.0, -2.0, 0.0], dtype=np.float32)[:, None, None]
    for expected_exposure, ref, shift in zip((41.0, 42.0), refs, (0.0, 2.0), strict=True):
        data, batch_header = runner.read(ref, formal=True)
        assert data.shape == pixels.shape
        assert batch_header["EXPTIME"] == expected_exposure
        np.testing.assert_allclose(data, pixels + shift + correction, atol=1e-4)

    mono = runner.publish({"image": np.ones((8, 8), dtype=np.float32)})
    with pytest.raises(ValueError, match="RGB image"):
        runner.run(
            "AstroPhotoBackgroundNeutralization",
            {"image": mono["image"], "sample_regions": json.dumps([{"x": 0, "y": 0, "width": 2, "height": 2}])},
        )


@pytest.mark.parametrize(
    "node_id",
    ["AstroPhotoGaussianDenoise", "AstroPhotoMedianDenoise", "AstroPhotoBilateralDenoise", "AstroPhotoUnsharpMask"],
)
def test_filters_preserve_gaps_and_channel_independence(runner, node_id):
    sky = np.full((16, 16), 0.2, dtype=np.float32)
    rgb = np.stack([sky, np.full_like(sky, 0.5), sky * 2])
    rgb[0, 3, 4] = np.nan
    inputs = runner.publish({"image": rgb})
    publication = runner.run(node_id, {"image": inputs["image"]})
    result, header, _ = _value(runner, node_id, publication)
    np.testing.assert_array_equal(np.isnan(result), np.isnan(rgb))
    np.testing.assert_allclose(result[1, np.isfinite(result[1])], 0.5, atol=1e-6)
    assert header["EXPTIME"] == 30


def test_gaussian_batch_preserves_frame_order(runner):
    first = np.full((16, 16), 0.2, dtype=np.float32)
    second = np.full((16, 16), 0.8, dtype=np.float32)
    inputs = runner.publish({"image": [first, second]})
    publication = runner.run("AstroPhotoGaussianDenoiseBatch", {"image": inputs["image"], "strength": 0.0})
    refs = runner.refs("AstroPhotoGaussianDenoiseBatch", publication)
    assert [ref.port for ref in refs] == ["result.0", "result.1"]
    first_output, _ = runner.read(refs[0], formal=True)
    second_output, _ = runner.read(refs[1], formal=True)
    np.testing.assert_allclose(first_output, first)
    np.testing.assert_allclose(second_output, second)


@pytest.mark.parametrize(
    "node_id",
    [
        "AstroPhotoColorBalanceBatch",
        "AstroPhotoContrastBatch",
        "AstroPhotoSaturationBatch",
        "AstroPhotoSplitPlanesBatch",
        "AstroPhotoCropBatch",
        "AstroPhotoBackgroundExtractionBatch",
        "AstroPhotoBackgroundNeutralizationBatch",
        "AstroPhotoSubtractPointMeanBatch",
        "AstroPhotoSubtractRegionMeanBatch",
        "AstroPhotoGaussianDenoiseBatch",
        "AstroPhotoMedianDenoiseBatch",
        "AstroPhotoBilateralDenoiseBatch",
        "AstroPhotoUnsharpMaskBatch",
    ],
)
def test_migrated_batch_variants_preserve_frame_order(runner, node_id):
    if node_id == "AstroPhotoSplitPlanesBatch":
        frames = [np.arange(391, dtype=np.float32).reshape(17, 23), np.arange(391, dtype=np.float32).reshape(17, 23) + 500]
        parameters = {}
    else:
        y, x = np.mgrid[-1:1:32j, -1:1:32j]
        plane = (0.2 + 0.03 * x - 0.02 * y).astype(np.float32)
        frames = [np.stack([plane, plane * 2, plane * 3]), np.stack([plane, plane * 2, plane * 3]) * 2]
        parameters = {}
        if node_id == "AstroPhotoBackgroundExtractionBatch":
            parameters = {"grid_size": 4, "degree": 1}
        elif node_id == "AstroPhotoBackgroundNeutralizationBatch":
            parameters = {
                "sample_regions": json.dumps(
                    [{"x": 2, "y": 2, "width": 8, "height": 8}, {"x": 20, "y": 20, "width": 8, "height": 8}]
                )
            }
        elif node_id == "AstroPhotoCropBatch":
            parameters = {"area": "[4,4,8,6]"}
        elif node_id == "AstroPhotoSubtractPointMeanBatch":
            parameters = {"sample_points": "[[2,2],[20,20]]"}
        elif node_id == "AstroPhotoSubtractRegionMeanBatch":
            parameters = {"background_reference": "[4,4,8,8]"}
    inputs = runner.publish(
        {"image": frames},
        exposures={"image.0": 41.0, "image.1": 42.0},
    )
    publication = runner.run(node_id, {"image": inputs["image"], **parameters})
    entry = runner.entries[node_id]
    for port in entry.outputs:
        refs = runner.refs(node_id, publication, port.id)
        assert [ref.port for ref in refs] == [f"{port.id}.0", f"{port.id}.1"]
        expected_shape = (
            {"red": (9, 12), "green_1": (9, 11), "green_2": (8, 12), "blue": (8, 11)}[port.id]
            if node_id == "AstroPhotoSplitPlanesBatch"
            else frames[0].shape[:-2] + (6, 8)
            if node_id == "AstroPhotoCropBatch"
            else frames[0].shape
        )
        for expected_exposure, ref in zip((41.0, 42.0), refs, strict=True):
            data, header = runner.read(ref, formal=True)
            assert data.shape == expected_shape
            assert header["EXPTIME"] == expected_exposure


def test_alignment_preview_uses_reference_dimensions(runner, stars):
    reference = np.pad(stars, ((0, 5), (0, 7)))
    inputs = runner.publish({"image": stars, "reference": reference})
    node = "AstroPhotoStarAlignment"
    trial = runner.run(node, inputs, preview=True)
    for port in ("result", "mask"):
        (ref,) = runner.refs(node, trial, port)
        assert runner.results.info(ref).original_size == reference.shape[::-1]
        assert runner.read(ref, formal=False)[0].shape == (130, 132)


def test_star_alignment_preserves_reference_grid_and_exposure(runner, stars):
    moving = np.roll(stars, 4, axis=1)
    inputs = runner.publish(
        {"image": [moving, moving], "reference": stars},
        orders={"image.0": "BOTTOM-UP", "image.1": "BOTTOM-UP", "reference": "TOP-DOWN"},
        exposures={"image.0": 90, "image.1": 90, "reference": 30},
    )

    aligned = runner.run(
        "AstroPhotoStarAlignment",
        {"image": inputs["image"][0], "reference": inputs["reference"]},
    )
    result, header, _ = _value(runner, "AstroPhotoStarAlignment", aligned, "result")
    mask_data, mask_header, _ = _value(runner, "AstroPhotoStarAlignment", aligned, "mask")
    assert header["ROWORDER"] == "TOP-DOWN" and header["EXPTIME"] == 90
    assert "BUNIT" not in mask_header
    assert mask_data.shape == stars.shape and set(np.unique(mask_data)) == {0, 1}
    np.testing.assert_array_equal(np.isnan(result), mask_data == 1)
    expected_y, expected_x = np.unravel_index(np.argmax(stars), stars.shape)
    near = (slice(max(0, expected_y - 2), expected_y + 3), slice(max(0, expected_x - 2), expected_x + 3))
    assert np.nanmax(result[near]) == np.nanmax(result)
    filled = np.where(np.isfinite(result), result, -np.inf)
    assert np.argwhere((maximum_filter(filled, 9) == filled) & (result > 0.15)).size >= 2

    batch = runner.run(
        "AstroPhotoStarAlignmentBatch",
        {"image": inputs["image"], "reference": inputs["reference"]},
    )
    result_refs = runner.refs("AstroPhotoStarAlignmentBatch", batch, "result")
    mask_refs = runner.refs("AstroPhotoStarAlignmentBatch", batch, "mask")
    assert [ref.port for ref in result_refs] == ["result.0", "result.1"]
    assert [ref.port for ref in mask_refs] == ["mask.0", "mask.1"]
    for ref in result_refs:
        data, data_header = runner.read(ref, formal=True)
        assert data.shape == stars.shape and data_header["EXPTIME"] == 90


def test_average_median_and_sigma_stacks(runner):
    first = np.full((6, 6), 1.0, dtype=np.float32)
    second = np.full((6, 6), 3.0, dtype=np.float32)
    third = np.full((6, 6), 9.0, dtype=np.float32)
    first[0, 0] = np.nan
    sigma_frames = [np.full((6, 6), value, dtype=np.float32) for value in (1, 1, 1, 1, 100)]
    for frame in sigma_frames:
        frame[0, 0] = np.nan
    inputs = runner.publish({"frames": [first, second, third], "sigma_frames": sigma_frames})

    average = runner.run("AstroPhotoAverage", {"frames": inputs["frames"]})
    data, _, _ = _value(runner, "AstroPhotoAverage", average)
    expected = np.full_like(data, (1 + 3 + 9) / 3)
    expected[0, 0] = np.nan
    np.testing.assert_allclose(data, expected, equal_nan=True)

    median = runner.run("AstroPhotoMedianStack", {"frames": inputs["frames"]})
    data, _, _ = _value(runner, "AstroPhotoMedianStack", median)
    expected = np.full_like(data, 3.0)
    expected[0, 0] = 6.0
    np.testing.assert_allclose(data, expected)

    sigma = runner.run(
        "AstroPhotoSigmaClippingStack",
        {"frames": inputs["sigma_frames"], "sigma_low": 3.0, "sigma_high": 3.0, "max_iterations": 5},
    )
    result, _, _ = _value(runner, "AstroPhotoSigmaClippingStack", sigma, "result")
    rejected, rejection_header, _ = _value(runner, "AstroPhotoSigmaClippingStack", sigma, "rejection_map")
    assert np.isnan(result[0, 0]) and np.isnan(rejected[0, 0])
    np.testing.assert_allclose(result[1:], 1.0)
    np.testing.assert_allclose(rejected[1:], 0.2)
    assert "BUNIT" not in rejection_header
