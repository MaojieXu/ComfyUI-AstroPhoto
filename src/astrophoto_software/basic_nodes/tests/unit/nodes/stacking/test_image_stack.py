"""Verify Image Stack methods, invalid handling, and node execution."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext, Preview, Select, Slider
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.stacking import sections
from astrophoto_software.basic_nodes.nodes.stacking.image_stack import FRAMES, METHOD, NODE, RESULT, SIGMA, combine


def test_mean_ignores_invalid_samples_and_leaves_empty_pixels_nan():
    block = np.array(
        [
            [[1.0, np.nan], [5.0, np.nan]],
            [[3.0, np.nan], [7.0, np.nan]],
            [[np.nan, np.nan], [9.0, np.nan]],
        ],
        dtype=np.float32,
    )
    result = combine(block, method="mean")
    assert result.dtype == np.float32
    np.testing.assert_allclose(result, [[2.0, np.nan], [7.0, np.nan]], equal_nan=True)


def test_median_ignores_invalid_samples_and_leaves_empty_pixels_nan():
    block = np.array(
        [
            [[1.0, np.nan], [1.0, np.nan]],
            [[100.0, np.nan], [2.0, np.nan]],
            [[3.0, np.nan], [100.0, np.nan]],
        ],
        dtype=np.float32,
    )
    result = combine(block, method="median")
    np.testing.assert_allclose(result, [[3.0, np.nan], [2.0, np.nan]], equal_nan=True)


def test_sigma_clipped_mean_defaults_run_five_iterations_with_median_mad_std():
    block = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 10.0, 100.0, np.nan], dtype=np.float32)
    block = block.reshape(8, 1, 1)
    block = np.concatenate([block, np.full((8, 1, 1), np.nan, dtype=np.float32)], axis=2)

    result = combine(block)
    assert result.dtype == np.float32
    np.testing.assert_allclose(result, [[2.0, np.nan]], equal_nan=True)

    unclipped = combine(block, sigma=1000.0)
    assert unclipped[0, 0] == pytest.approx(120.0 / 7.0, rel=1e-5)


def test_rejects_unknown_method_and_nonpositive_sigma():
    block = np.zeros((3, 1, 1), dtype=np.float32)
    with pytest.raises(ValueError, match="method"):
        combine(block, method="maximum")
    with pytest.raises(ValueError, match="sigma"):
        combine(block, sigma=0.0)


def test_image_stack_declares_single_result_and_minimal_parameters():
    assert NODE.node_id == "AstroPhotoImageStack"
    assert NODE.outputs == (RESULT,)
    assert [parameter.id for parameter in NODE.parameters] == ["method", "sigma"]
    assert METHOD.default == "sigma_clipped_mean"
    assert METHOD.options == ("mean", "median", "sigma_clipped_mean")
    assert SIGMA.default == 3.0
    assert NODE.category is not None
    assert (NODE.category.en, NODE.category.zh) == ("Registration & Stacking", "配准与叠加")
    controls = [component for component in NODE.components if isinstance(component, (Select, Slider))]
    assert [type(component) for component in controls] == [Select, Slider]
    assert controls[1].visible_when == (METHOD, ("sigma_clipped_mean",))
    (preview,) = [component for component in NODE.components if isinstance(component, Preview)]
    assert preview.sources == (FRAMES, RESULT)
    assert preview.default is RESULT


def test_execute_writes_median_result_in_bounded_sections(tmp_path, monkeypatch):
    frames = [
        np.array([[1.0, 10.0], [100.0, np.nan], [5.0, 6.0], [7.0, 8.0]], dtype=np.float32),
        np.array([[3.0, 20.0], [np.nan, np.nan], [5.0, 6.0], [7.0, 8.0]], dtype=np.float32),
        np.array([[5.0, 30.0], [np.nan, np.nan], [5.0, 6.0], [7.0, 8.0]], dtype=np.float32),
    ]
    paths = []
    for index, pixels in enumerate(frames):
        path = tmp_path / f"{index:02d}.fits"
        fits.writeto(path, pixels, fits.Header({"EXPTIME": 60}))
        paths.append(path)
    output = tmp_path / "stacked.fits"
    checkpoint_calls = 0

    def checkpoint():
        nonlocal checkpoint_calls
        checkpoint_calls += 1

    monkeypatch.setattr(sections, "_SECTION_BYTES", len(frames) * 2 * 4)
    ctx = NodeContext(
        {FRAMES: tuple(paths), METHOD: "median", SIGMA: 3.0},
        {RESULT: (output,)},
        BasicNodesEnvironment(),
        1,
        checkpoint,
    )

    from astrophoto_software.basic_nodes.nodes.stacking import image_stack

    image_stack.execute(ctx)

    result, header = fits.getdata(output, header=True)
    expected = np.array([[3.0, 20.0], [100.0, np.nan], [5.0, 6.0], [7.0, 8.0]], dtype=np.float32)
    assert result.dtype.kind == "f" and result.dtype.itemsize == 4
    np.testing.assert_allclose(result, expected, equal_nan=True)
    assert header["EXPTIME"] == 60 and header["BITPIX"] == -32
    assert checkpoint_calls == len(frames) * 4 + 1
