import gc

import numpy as np
import pytest
import tifffile

from astrophoto_software.siril.adapter.image_bridge import ImageBridge, _map_output


@pytest.mark.parametrize("channels", [1, 3])
def test_reuse_by_publication(tmp_path, channels, monkeypatch):
    path = tmp_path / "input.xisf"
    bridge = ImageBridge()
    x = np.arange(35 * channels, dtype=np.float32).reshape(1, 5, 7, channels)
    key = (1, "source", 1, "image")
    assert not bridge._prepare_input(path, x, key)
    with monkeypatch.context() as m:

        def forbidden(*args, **kwargs):
            pytest.fail("Cache hit must not access input file or pixel data")

        m.setattr(type(path), "open", forbidden)
        m.setattr(type(path), "stat", forbidden)
        assert bridge._prepare_input(path, None, key)
    y = x + 10
    updated = (1, "source", 2, "image")
    assert not bridge._prepare_input(path, y, updated)
    np.testing.assert_array_equal(np.fromfile(path, dtype="<f4", offset=4096), y[0].transpose(2, 0, 1).ravel())
    bridge.close()
    assert not bridge._prepare_input(path, y, updated)
    assert not bridge._prepare_input(path, y, None)
    assert not bridge._prepare_input(path, x, None)


@pytest.mark.parametrize("channels", [1, 3])
def test_mapping_outlives_session(tmp_path, channels):
    session = tmp_path / "session"
    session.mkdir()
    x = np.arange(35 * channels, dtype=np.float32).reshape(1, 5, 7, channels)
    outputs = []
    for i in range(2):
        path = session / f"result{i}.tif"
        tifffile.imwrite(path, (x + i).squeeze(), photometric="rgb" if channels == 3 else "minisblack")
        outputs.append(_map_output(path, x.shape))
    session.rmdir()
    np.testing.assert_array_equal(outputs[0], x)
    outputs[1].fill(-3)
    old = outputs[0][0]
    outputs.clear()
    np.testing.assert_array_equal(old, x[0])
    del old
    gc.collect()
    assert list(tmp_path.iterdir()) == []


def test_reject_integer(tmp_path):
    path = tmp_path / "bad.tif"
    tifffile.imwrite(path, np.zeros((5, 7), np.uint16))
    with pytest.raises(ValueError):
        _map_output(path, (1, 5, 7, 1))
