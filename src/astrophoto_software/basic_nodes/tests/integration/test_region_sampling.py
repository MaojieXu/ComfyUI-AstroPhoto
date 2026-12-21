"""Exercise region selection through registered FITS nodes."""

import json

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.background.region_sampling import grid


def test_grid_clamps_small_axes_and_rounds_half_up():
    cells = grid(99, 7, 3)
    assert [(r.x, r.y, r.width, r.height) for r in cells[::4]] == [(0, 0, 32, 2), (34, 3, 32, 2), (67, 5, 32, 2)]


@pytest.mark.parametrize("order", ["TOP-DOWN", "BOTTOM-UP"])
def test_preview_measures_original_window_with_local_override(runner, order):
    pixels = np.full((3, 25, 31), 20, dtype=np.float32)
    pixels[:, 1, 1] = 500
    pixels[:, 1, 10] = 500
    frame = pixels if order == "TOP-DOWN" else pixels[:, ::-1]
    source = runner.publish({"image": frame}, orders={"image": order})
    regions = [
        dict(x=1, y=1, width=5, height=5),
        dict(x=10, y=1, width=5, height=5, override={"method": "none"}),
        dict(x=1, y=10, width=5, height=5),
        dict(x=10, y=10, width=5, height=5, enabled=False),
    ]
    params = {**source, "sample_regions": json.dumps(regions)}
    for preview in (True, False):
        publication = runner.run("AstroPhotoBackgroundNeutralization", params, preview=preview)
        cached = runner.run("AstroPhotoBackgroundNeutralization", params, preview=preview)
        assert cached.refs == publication.refs
        info = runner.results.info(cached.refs[0])
        assert info.sampling_size == (31, 25)
        assert list(info.region_report) == [
            {
                "index": 0,
                "total": 25,
                "valid": [24, 24, 24],
                "levels": [20.0, 20.0, 20.0],
                "dispersion": [0.0, 0.0, 0.0],
                "residual_sigma": [None, None, None],
                "accepted": [True, True, True],
                "reason": "accepted",
            },
            {
                "index": 1,
                "total": 25,
                "valid": [25, 25, 25],
                "levels": [20.0, 20.0, 20.0],
                "dispersion": [0.0, 0.0, 0.0],
                "residual_sigma": [None, None, None],
                "accepted": [True, True, True],
                "reason": "accepted",
            },
            {
                "index": 2,
                "total": 25,
                "valid": [25, 25, 25],
                "levels": [20.0, 20.0, 20.0],
                "dispersion": [0.0, 0.0, 0.0],
                "residual_sigma": [None, None, None],
                "accepted": [True, True, True],
                "reason": "accepted",
            },
            {
                "index": 3,
                "total": 0,
                "valid": [0, 0, 0],
                "levels": [None, None, None],
                "dispersion": [None, None, None],
                "residual_sigma": [None, None, None],
                "accepted": [False, False, False],
                "reason": "disabled",
            },
        ]


def test_manual_clear_does_not_restore_automatic_grid(runner):
    source = runner.publish({"image": np.ones((40, 50), dtype=np.float32)})
    with pytest.raises(ValueError, match="Select at least one"):
        runner.run("AstroPhotoBackgroundExtraction", {**source, "sample_regions": "[]"})


@pytest.mark.parametrize("preview", [True, False])
def test_manual_boxes_survive_model_rejection_until_enabled(runner, preview):
    y, x = np.indices((100, 100))
    pixels = (10 + x * 0.025 + y * 0.01).astype(np.float32)
    pixels[40:60, 40:60] += 100
    regions = [dict(x=i, y=j, width=20, height=20) for j in range(0, 100, 20) for i in range(0, 100, 20)]
    params = {**runner.publish({"image": pixels}), "sample_regions": json.dumps(regions), "degree": 1, "pixel_method": "none"}
    node = "AstroPhotoBackgroundExtraction"

    def report(**options):
        publication = runner.run(node, {**params, **options}, preview=preview)
        return runner.results.info(publication.refs[0]).region_report[12]

    assert report()["accepted"] == [True]
    assert report(auto_filter=True)["accepted"] == [False]
    assert report(auto_filter=True, model_rejection=False)["accepted"] == [True]
    regions[12]["enabled"] = False
    assert report(sample_regions=json.dumps(regions))["reason"] == "disabled"


def test_detect_frame_after_formal_batch(runner):
    first = np.ones((60, 60), dtype=np.float32)
    second = first * 7
    node = "AstroPhotoBackgroundExtractionBatch"
    params = {**runner.publish({"image": [first, second]}), "auto_filter": True, "grid_size": 3}
    full = runner.run(node, params)
    assert not runner.results.info(full.refs[0]).region_report
    preview = runner.run(node, params, preview=True, frame=1)
    reports = runner.results.info(preview.refs[0]).region_report
    assert reports[0]["levels"] == [7.0]
    assert all(row["accepted"] == [True] for row in reports)
    assert runner.run(node, params).refs == full.refs
