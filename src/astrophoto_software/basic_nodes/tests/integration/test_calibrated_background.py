"""Check the hand-off from calibration to the final per-channel fit and receipt."""

import json

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.host.nodes.views import receipt


def test_master_role_is_part_of_the_trial_key(runner):
    light = np.full((10, 10), 20, dtype=np.float32)
    refs = runner.publish({"image": light, "master": np.full_like(light, 2)})
    node = "AstroPhotoImageCalibration"
    inputs = {"image": refs["image"], "flat_normalization": "none"}
    first = runner.run(node, {**inputs, "master_bias": refs["master"]}, preview=True)
    np.testing.assert_array_equal(runner.read(first.refs[0], formal=False)[0], 18)
    second = runner.run(node, {**inputs, "master_flat": refs["master"]}, preview=True)
    assert first.refs != second.refs
    np.testing.assert_array_equal(runner.read(second.refs[0], formal=False)[0], 10)


@pytest.mark.parametrize("mode", ["linked", "independent"])
def test_calibrated_background_receipt(runner, tmp_path, mode):
    y, x = np.indices((240, 320), dtype=np.float32)
    plane = 100 + x / 4 + y / 8
    sky = np.stack([plane, plane + 10, plane + 20])
    sky[2, 100:120, 140:160] += 300
    flat = np.ones_like(sky)
    flat[:, :, :80] = 0.5
    inputs = {"image": sky * flat + 10, "master_dark": np.full_like(sky, 10), "master_flat": flat}
    for name, data in inputs.items():
        fits.writeto(tmp_path / f"{name}.fits", data, fits.Header({"ROWORDER": "TOP-DOWN"}))
    sources = runner.publish({name: fits.getdata(tmp_path / f"{name}.fits") for name in inputs})
    calibrated = runner.run("AstroPhotoImageCalibration", sources)
    np.testing.assert_array_equal(runner.read(calibrated.refs[0], formal=True)[0], sky)

    regions = [dict(x=0, y=0, width=10, height=10, enabled=False)]
    regions.extend(dict(x=i, y=j, width=20, height=20) for j in range(20, 221, 40) for i in range(20, 301, 40))
    node = "AstroPhotoBackgroundExtraction"
    args = {"image": calibrated.refs[0], "degree": 1, "model_channel_mode": mode, "sample_regions": json.dumps(regions)}
    published = runner.run(node, args)
    cached = runner.run(node, args)
    assert cached.refs == published.refs
    data = receipt(runner.entries[node], runner.results, cached, args)
    json.dumps(data, allow_nan=False)
    report = data["region_report"]
    assert len(report) == len(regions)
    assert report[0]["reason"] == "disabled"
    target = report[1 + 2 * 8 + 3]
    assert target["valid"] == [400] * 3
    assert target["accepted"] == [mode == "independent", mode == "independent", False]
    assert report[1]["accepted"] == [True] * 3
    model = runner.read(cached.refs[1], formal=True)[0]
    np.testing.assert_allclose(model, np.stack([plane, plane + 10, plane + 20]), atol=1e-4)
