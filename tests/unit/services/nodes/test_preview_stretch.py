import numpy as np
import pytest

from astrophoto.node_sdk.samples import SampleScale
from astrophoto.services.nodes.preview import stretch
from astrophoto.services.nodes.preview.stretch import ChannelStretch, LINEAR, render_plane


def plane_for(curve: ChannelStretch, byteorder: str) -> np.ndarray:
    rng = np.random.default_rng(20261222)
    data = rng.standard_normal((67, 129), dtype=np.float32) * 0.25 + np.float32(0.35)
    data[0, :8] = np.array(
        [
            np.nan,
            np.inf,
            -np.inf,
            np.float32(3.4028235e38),
            np.float32(-3.4028235e38),
            np.float32(-0.0),
            np.float32(curve.black),
            np.float32(curve.white),
        ],
        dtype=np.float32,
    )
    data[1] = np.linspace(curve.black, curve.white, data.shape[1], dtype=np.float32)
    return data.astype(byteorder + "f4")


ELIGIBLE = (
    LINEAR,
    ChannelStretch(0.22255219221115113, 1.0, 0.439182964973442),
    ChannelStretch(0.1, 1.25, 0.6),
)


@pytest.mark.parametrize("curve", ELIGIBLE)
@pytest.mark.parametrize("byteorder", ["<", ">"])
@pytest.mark.parametrize("top_down", [False, True])
def test_float32_preview_matches_exact_curve_including_rounding_boundaries(monkeypatch, curve, byteorder, top_down):
    assert stretch._fast_curve_margin(curve) is not None
    plane = plane_for(curve, byteorder)
    samples = SampleScale(1.0, 0.0, None)
    expected = np.asarray(stretch._render_plane_exact(plane, curve, top_down, samples, float32=False)).tobytes()

    def fail_exact(*_args, **_kwargs):
        pytest.fail("eligible float32 input did not use the fast preview path")

    monkeypatch.setattr(stretch, "_render_plane_exact", fail_exact)
    actual = np.asarray(render_plane(plane, curve, top_down, samples)).tobytes()
    assert actual == expected


@pytest.mark.parametrize(
    ("samples", "curve", "float32"),
    [
        (SampleScale(0.5, 0.0, None), LINEAR, False),
        (SampleScale(1.0, 0.0, 3), LINEAR, False),
        (SampleScale(1.0, 0.0, None), ChannelStretch(0.0, 1.0, 0.01), False),
        (SampleScale(1.0, 0.0, None), LINEAR, True),
    ],
)
def test_preview_keeps_exact_path_for_unsupported_float32_domains(monkeypatch, samples, curve, float32):
    plane = plane_for(curve, ">")

    def fail_fast(*_args, **_kwargs):
        pytest.fail("unsupported domain entered the fast preview path")

    monkeypatch.setattr(stretch, "_render_plane_fast", fail_fast)
    actual = np.asarray(render_plane(plane, curve, False, samples, float32=float32))
    expected = np.asarray(stretch._render_plane_exact(plane, curve, False, samples, float32=float32))
    np.testing.assert_array_equal(actual, expected)
