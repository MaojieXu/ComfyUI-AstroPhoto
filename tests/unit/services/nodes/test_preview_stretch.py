import imagecodecs
import numpy as np
import pytest

from astrophoto.node_sdk.samples import SampleScale
from astrophoto.services.nodes.preview.observation import encode_png
from astrophoto.services.nodes.preview.stretch import LINEAR, render_panel


@pytest.mark.parametrize("channels", [1, 3])
@pytest.mark.parametrize("top_down", [True, False])
def test_png_preserves_every_display_code(channels, top_down):
    ramp = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    codes = np.stack([ramp, ramp.T, ramp[::-1]][:channels])
    planes = (codes / 65535).astype(">f4")
    result = render_panel(planes, (LINEAR,), top_down, SampleScale(1, 0, None), (256, 256))
    expected = codes[0] if channels == 1 else np.moveaxis(codes, 0, -1)
    encoded = encode_png(result)
    assert encoded[24] == 16
    np.testing.assert_array_equal(imagecodecs.png_decode(encoded), expected if top_down else expected[::-1])


def test_resize_retains_sub_byte_contrast():
    planes = np.array([[[10, 10, 40, 40]]], dtype=np.float32) / 65535
    result = render_panel(planes, (LINEAR,), True, SampleScale(1, 0, None), (2, 1))
    assert 0 < result[0, 0] < result[0, 1] < 256
