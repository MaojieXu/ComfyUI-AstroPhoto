"""Exercise the demo's FITS to NPY boundary with fresh files for every example."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.io import fits
from hypothesis import example, given, settings
from hypothesis import strategies as st

from astrophoto.services.media.decoding.matrix import load_matrix, matrix_probe, write_matrix
from astrophoto.services.media.decoding.probing import probe


@settings(derandomize=True, max_examples=20, deadline=None)
@example(height=2, width=5, channels=3, floating=True, start=0)
@example(height=5, width=2, channels=1, floating=False, start=65535)
@given(
    height=st.integers(2, 9),
    width=st.integers(2, 11),
    channels=st.sampled_from([1, 3]),
    floating=st.booleans(),
    start=st.integers(0, 65535),
)
def test_matrix_roundtrip_preserves_channels_axes_and_source_precision(height, width, channels, floating, start):
    ramp = (np.arange(height * width * channels) + start) % 65536
    values = (ramp.astype(np.float32) - 2) / 4 if floating else ramp.astype(np.uint16)
    expected = values.reshape(1, height, width, channels)
    source = expected[0, :, :, 0] if channels == 1 else np.moveaxis(expected[0], -1, 0)
    stream = BytesIO()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "frame.fits"
        fits.writeto(path, source)
        plan = matrix_probe(probe(path, "image"), single=True)

        facts = write_matrix(path, plan, stream)
        stream.seek(0)
        actual = load_matrix(stream)

    assert facts.size_bytes == len(stream.getbuffer())
    assert actual.dtype == expected.dtype
    np.testing.assert_array_equal(actual, expected)
