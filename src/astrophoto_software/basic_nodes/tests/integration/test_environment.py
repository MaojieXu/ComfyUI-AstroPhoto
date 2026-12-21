"""Exercise real FITS files without a ComfyUI host."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment


def test_fits_round_trip_preserves_physical_values_and_metadata(tmp_path):
    env = BasicNodesEnvironment()
    source = tmp_path / "source.fit"
    dest = tmp_path / "output.fit"
    data = np.array([[0, 32768], [123, 65535]], dtype=np.uint16)
    fits.writeto(source, data, fits.Header({"EXPTIME": 120.0}))
    pixels, header = env.load(source)
    assert pixels.dtype == np.float32
    np.testing.assert_array_equal(pixels, data)
    header["CHECKSUM"] = "stale"
    header["DATASUM"] = "stale"
    env.save(pixels, header, dest)
    with fits.open(dest, memmap=False) as hdus:
        np.testing.assert_array_equal(hdus[0].data, data)
        assert hdus[0].header["EXPTIME"] == 120
        assert "CHECKSUM" not in hdus[0].header and "DATASUM" not in hdus[0].header


def test_integrate_checks_frame_shape_and_orientation(tmp_path, write):
    env = BasicNodesEnvironment()
    data = np.arange(24, dtype=np.float32).reshape(4, 6)
    write("frames/a.fit", data)
    write("frames/b.fit", data[::-1], "BOTTOM-UP")
    folder = tmp_path / "frames"

    def combine(block):
        np.testing.assert_array_equal(block[0], block[1])
        return block.mean(axis=0), None

    result, header = env.integrate(folder, lambda: None, combine)
    np.testing.assert_array_equal(result, data)
    assert header["ROWORDER"] == "TOP-DOWN"
    write("frames/c.fit", data[:, :-1])
    with pytest.raises(ValueError, match="c.fit"):
        env.integrate(folder, lambda: None, combine)
