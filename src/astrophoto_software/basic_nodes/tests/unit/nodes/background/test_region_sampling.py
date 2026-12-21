"""Check shared and independent region sampling plus report mapping."""

import numpy as np
import pytest
from astropy.io.fits.header import Header

from astrophoto.node_sdk import Input, NodeContext, Parameter, Region, Select, Slider, Text, Toggle
from astrophoto.node_sdk.context import Geometry
from astrophoto_software.basic_nodes.environment import write
from astrophoto_software.basic_nodes.nodes.background.region_sampling import (
    AUTO_FILTER,
    DISPERSION_REJECTION,
    DISPERSION_SIGMA,
    EXTRA_COMPONENTS,
    EXTRA_PARAMETERS,
    HIGH,
    ITERATIONS,
    LOW,
    METHOD,
    MINIMUM,
    PIXEL_CHANNEL_MODE,
    QUALITY_CHANNEL_MODE,
    STATISTIC,
    measure,
)
from astrophoto_software.basic_nodes.normalization import image_range

IMAGE = Input.image("image", label=Text("Image", "图像"))
REGIONS = Parameter.regions("sample_regions", label=Text("Regions", "区域"), relative_to=IMAGE)
TOP_DOWN = Header({"ROWORDER": "TOP-DOWN"})


def _measure(
    pixels: np.ndarray,
    regions: tuple[Region, ...],
    *,
    automatic: bool = True,
    pixel_mode: str = "linked",
    quality_mode: str = "linked",
    dispersion_rejection: bool = False,
    dispersion_sigma: float = 3.0,
    method: str = "none",
    min_fraction: float = 0.0,
    iterations: int = 3,
):
    height, width = pixels.shape[-2:]
    values = {
        AUTO_FILTER: automatic,
        STATISTIC: "median",
        METHOD: method,
        LOW: 3.0,
        HIGH: 2.5,
        ITERATIONS: iterations,
        MINIMUM: min_fraction,
        PIXEL_CHANNEL_MODE: pixel_mode,
        QUALITY_CHANNEL_MODE: quality_mode,
        DISPERSION_REJECTION: dispersion_rejection,
        DISPERSION_SIGMA: dispersion_sigma,
        REGIONS: regions,
    }
    ctx = NodeContext(
        values,
        {},
        None,
        1,
        lambda: None,
        geometry={IMAGE: Geometry((width, height), (width, height))},
    )
    centers, levels = measure(ctx, IMAGE, REGIONS, pixels, TOP_DOWN)
    return ctx, centers, levels


def test_original_sampling_uses_the_same_domain_as_working_pixels(tmp_path):
    path = tmp_path / "raw.fits"
    write(path, np.array([[0, 32768], [32768, 65535]], dtype=np.uint16))
    pixels = np.full((1, 1), 0.5, dtype=np.float32)
    ctx, _, _ = _measure(pixels, (Region(0, 0, 1, 1),), automatic=False)
    ctx.geometry[IMAGE] = Geometry((2, 2), (1, 1))
    ctx.range_sources[IMAGE] = path
    ctx.original_regions[REGIONS] = (Region(0, 0, 2, 2),)
    _, levels = measure(ctx, IMAGE, REGIONS, pixels, TOP_DOWN)
    np.testing.assert_allclose(levels, 32768 / 65535, rtol=1e-6)
    assert image_range(ctx, IMAGE, pixels, "minmax") == (0.0, 1.0)


def test_extra_parameters_and_components_follow_contract_order():
    assert [parameter.id for parameter in EXTRA_PARAMETERS] == [
        "pixel_channel_mode",
        "quality_channel_mode",
        "dispersion_rejection",
        "dispersion_sigma",
    ]
    assert [component.bind.id for component in EXTRA_COMPONENTS] == [
        "pixel_channel_mode",
        "quality_channel_mode",
        "dispersion_rejection",
        "dispersion_sigma",
    ]
    assert PIXEL_CHANNEL_MODE.default == QUALITY_CHANNEL_MODE.default == "linked"
    assert PIXEL_CHANNEL_MODE.options == QUALITY_CHANNEL_MODE.options == ("linked", "independent")
    assert DISPERSION_REJECTION.default is False
    assert DISPERSION_SIGMA.default == 3.0
    assert isinstance(EXTRA_COMPONENTS[0], Select)
    assert isinstance(EXTRA_COMPONENTS[1], Select)
    assert isinstance(EXTRA_COMPONENTS[2], Toggle)
    assert isinstance(EXTRA_COMPONENTS[3], Slider)


def test_pixel_channel_mode_controls_shared_or_independent_masks():
    pixels = np.array(
        [
            [[1.0, 1.0], [1.0, 100.0]],
            [[10.0, 20.0], [30.0, 40.0]],
            [[7.0, 7.0], [7.0, 7.0]],
        ],
        dtype=np.float32,
    )
    region = (Region(0, 0, 2, 2),)

    linked, shared_centers, shared_levels = _measure(
        pixels,
        region,
        pixel_mode="linked",
        method="mad",
        iterations=1,
    )
    independent, separate_centers, separate_levels = _measure(
        pixels,
        region,
        pixel_mode="independent",
        method="mad",
        iterations=1,
    )

    assert linked.region_report[0]["valid"] == [3, 3, 3]
    np.testing.assert_allclose(shared_levels, [[1.0, 20.0, 7.0]])
    assert independent.region_report[0]["valid"] == [3, 4, 4]
    np.testing.assert_allclose(separate_levels, [[1.0, 25.0, 7.0]])
    np.testing.assert_array_equal(shared_centers, separate_centers)


def test_quality_channel_mode_reports_partial_channels_and_omits_all_rejected():
    pixels = np.full((3, 2, 4), 10.0, dtype=np.float32)
    pixels[0, 0, 0] = np.nan
    pixels[0, 0, 1] = np.nan
    pixels[0, 1, 0] = np.nan
    pixels[2, 0, 0] = np.nan
    pixels[2, 0, 1] = np.nan
    pixels[2, 1, 0] = np.nan
    pixels[0, :, 2:] = 5.0
    pixels[1, :, 2:] = 6.0
    pixels[2, :, 2:] = 7.0
    regions = (Region(0, 0, 2, 2), Region(2, 0, 2, 2), Region(0, 0, 2, 2, enabled=False))

    linked, _, linked_levels = _measure(
        pixels,
        regions,
        pixel_mode="independent",
        quality_mode="linked",
        min_fraction=0.5,
    )
    independent, _, independent_levels = _measure(
        pixels,
        regions,
        pixel_mode="independent",
        quality_mode="independent",
        min_fraction=0.5,
    )

    assert linked.region_report[0]["valid"] == [1, 4, 1]
    assert linked.region_report[0]["accepted"] == [False, False, False]
    assert linked.region_report[0]["reason"] == "insufficient"
    assert linked.region_report[0]["levels"] == [10.0, 10.0, 10.0]
    np.testing.assert_allclose(linked_levels, [[5.0, 6.0, 7.0]])
    assert linked_levels.shape == (1, 3)

    partial = independent.region_report[0]
    assert partial["valid"] == [1, 4, 1]
    assert partial["accepted"] == [False, True, False]
    assert partial["reason"] == "insufficient"
    assert partial["residual_sigma"] == [None, None, None]
    assert independent.region_report[1]["accepted"] == [True, True, True]
    assert independent.region_report[2]["reason"] == "disabled"
    assert independent_levels.shape == (2, 3)
    assert np.isnan(independent_levels[0, 0])
    assert independent_levels[0, 1] == 10.0
    assert np.isnan(independent_levels[0, 2])
    np.testing.assert_allclose(independent_levels[1], [5.0, 6.0, 7.0])


def _dispersion_image():
    pixels = np.full((3, 2, 10), 10.0, dtype=np.float32)
    pixels[1, :, 0:2] = 20.0
    pixels[1, :, 2:4] = 20.0
    pixels[1, :, 4:6] = [[0.0, 0.0], [20.0, 20.0]]
    pixels[1, :, 6:8] = [[0.0, 0.0], [20.0, 20.0]]
    pixels[1, :, 8:10] = [[0.0, 0.0], [300.0, 300.0]]
    return pixels


def test_dispersion_rejection_uses_cross_box_robust_threshold():
    pixels = _dispersion_image()
    regions = tuple(Region(x, 0, 2, 2) for x in range(0, 10, 2))

    disabled, _, disabled_levels = _measure(pixels, regions)
    assert disabled_levels.shape == (5, 3)
    assert all(report["reason"] == "accepted" for report in disabled.region_report)

    linked, _, linked_levels = _measure(
        pixels,
        regions,
        dispersion_rejection=True,
    )
    assert linked.region_report[4]["accepted"] == [False, False, False]
    assert linked.region_report[4]["reason"] == "dispersion"
    assert linked_levels.shape == (4, 3)

    relaxed, _, relaxed_levels = _measure(
        pixels,
        regions,
        dispersion_rejection=True,
        dispersion_sigma=10.0,
    )
    assert relaxed.region_report[4]["accepted"] == [True, True, True]
    assert relaxed_levels.shape == (5, 3)

    independent, _, independent_levels = _measure(
        pixels,
        regions,
        quality_mode="independent",
        dispersion_rejection=True,
    )
    report = independent.region_report[4]
    assert report["accepted"] == [True, False, True]
    assert report["reason"] == "dispersion"
    assert report["levels"] == [10.0, 150.0, 10.0]
    assert independent_levels.shape == (5, 3)
    assert np.isnan(independent_levels[4, 1])


def test_all_rejected_regions_raise_after_writing_reports():
    pixels = np.full((3, 2, 2), np.nan, dtype=np.float32)
    height, width = pixels.shape[-2:]
    values = {
        STATISTIC: "median",
        AUTO_FILTER: False,
        METHOD: "none",
        LOW: 3.0,
        HIGH: 2.5,
        ITERATIONS: 0,
        MINIMUM: 0.5,
        PIXEL_CHANNEL_MODE: "independent",
        QUALITY_CHANNEL_MODE: "independent",
        DISPERSION_REJECTION: False,
        DISPERSION_SIGMA: 3.0,
        REGIONS: (Region(0, 0, 2, 2),),
    }
    ctx = NodeContext(
        values,
        {},
        None,
        1,
        lambda: None,
        geometry={IMAGE: Geometry((width, height), (width, height))},
    )

    with pytest.raises(ValueError, match="No usable background regions"):
        measure(ctx, IMAGE, REGIONS, pixels, TOP_DOWN)

    assert ctx.region_report == [
        {
            "index": 0,
            "total": 4,
            "valid": [0, 0, 0],
            "levels": [None, None, None],
            "dispersion": [None, None, None],
            "residual_sigma": [None, None, None],
            "accepted": [False, False, False],
            "reason": "insufficient",
        }
    ]


def test_manual_filter_keeps_low_fraction_and_rejects_pixels_independently():
    assert AUTO_FILTER.default is False
    pixels = np.ones((3, 6), dtype=np.float32)
    pixels[0, 0] = 100
    regions = (Region(0, 0, 3, 3), Region(3, 0, 3, 3))
    for automatic in (False, True):
        ctx, _, levels = _measure(pixels, regions, automatic=automatic, method="mad", min_fraction=1.0)
        assert ctx.region_report[0]["valid"] == [8]
        assert ctx.region_report[0]["accepted"] == [not automatic]
        assert len(levels) == (1 if automatic else 2)
    pixels[:, :3] = np.nan
    ctx, _, _ = _measure(pixels, regions, automatic=False)
    assert ctx.region_report[0]["accepted"] == [False]
