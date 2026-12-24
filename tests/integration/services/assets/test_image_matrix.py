from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.services.media.decoding.matrix import load_matrix, matrix_probe, write_matrix
from astrophoto.services.media.decoding.probing import probe
from astrophoto.services.media.preview import render_matrix_preview
from astrophoto.storage.media.staging import _BudgetedWriter


def test_matrix_budget_and_short_write(tmp_path):
    path = tmp_path / "source.fit"
    fits.writeto(path, np.arange(48, dtype=np.float32).reshape(6, 8))
    plan = matrix_probe(probe(path, "image"), single=True)
    with pytest.raises(ValueError, match="byte budget"):
        write_matrix(path, plan, _BudgetedWriter(BytesIO(), plan.estimated_output_bytes - 1))

    class ShortWriter(BytesIO):
        def write(self, value):
            if isinstance(value, memoryview):
                assert value.format == "B" and value.nbytes == 192
                return super().write(value[:-1])
            return super().write(value)

    with pytest.raises(OSError, match="Incomplete stage write"):
        write_matrix(path, plan, _BudgetedWriter(ShortWriter(), plan.estimated_output_bytes))


def test_private_primary_swaps_once_without_a_second_image(tmp_path, monkeypatch):
    from astrophoto.services.media.decoding import fits as decoder

    data = np.array([[-1.5, 2.5, np.nan], [-np.inf, np.inf, -0.0]], dtype=np.float32)
    path = tmp_path / "primary.fit"
    fits.writeto(path, data)
    convert = decoder._native_pixels
    shared = []

    def observe(pixels, **options):
        raw = convert(pixels, **options)
        shared.append(np.shares_memory(pixels, raw))
        return raw

    monkeypatch.setattr(decoder, "_native_pixels", observe)
    buf = BytesIO()
    write_matrix(path, matrix_probe(probe(path, "image"), single=True), buf)
    buf.seek(0)
    stored = load_matrix(buf)[0, :, :, 0]
    np.testing.assert_array_equal(stored.view(np.uint32), data.view(np.uint32))
    np.testing.assert_array_equal(fits.getdata(path), data)
    assert shared == [True]


@pytest.mark.parametrize("case", ["view", "readonly", "other"])
def test_native_conversion_leaves_borrowed_storage_untouched(case):
    from astrophoto.services.media.decoding.fits import _native_pixels

    owner = np.array([1, 256, -300], dtype=np.dtype("int16").newbyteorder("S"))
    if case == "readonly":
        owner.flags.writeable = False
    result = _native_pixels(owner[1:] if case == "view" else owner, private_fits=case != "other")
    assert result.dtype.isnative
    np.testing.assert_array_equal(result, [256, -300] if case == "view" else [1, 256, -300])
    np.testing.assert_array_equal(owner, [1, 256, -300])


@pytest.mark.parametrize("shape,dtype", [((6, 8), "uint16"), ((3, 6, 8), "float32"), ((1, 6, 8), "int16")])
def test_matrix_preserves_primary(tmp_path, shape, dtype):
    path = tmp_path / "primary.fit"
    data = np.arange(np.prod(shape)).reshape(shape).astype(dtype)
    data[..., -1, -1] = 65535 if dtype == "uint16" else -1
    fits.HDUList([fits.PrimaryHDU(data), fits.ImageHDU(np.ones((2, 2), np.uint8))]).writeto(path)
    plan = matrix_probe(probe(path, "image"), single=True)
    assert plan.action == "to_npy"
    buf = BytesIO()
    facts = write_matrix(path, plan, buf)
    assert facts.size_bytes == buf.tell()
    expected = BytesIO()
    np.save(expected, np.ascontiguousarray(data.reshape(-1, 6, 8).transpose(1, 2, 0)[None]), allow_pickle=False)
    assert buf.getvalue() == expected.getvalue()
    buf.seek(0)
    stored = load_matrix(buf)
    assert stored.dtype == dtype
    np.testing.assert_array_equal(stored[0].transpose(2, 0, 1), data.reshape(-1, 6, 8))
    buf.seek(0)
    frame = render_matrix_preview(buf, RuntimePreviewSettings())
    assert (frame.width, frame.height) == (8, 6)


def test_scaled_fits_requires_explicit_conversion_policy(tmp_path):
    path = tmp_path / "scaled.fit"
    hdu = fits.PrimaryHDU(np.ones((8, 8), dtype=np.int16))
    hdu.header["BSCALE"] = 0.125
    hdu.writeto(path)
    assert matrix_probe(probe(path, "image"), single=True).action == "blocked"


def test_no_copy_or_truncation(tmp_path):
    for count in (1, 2, 4):
        path = tmp_path / f"{count}.fit"
        fits.writeto(path, np.zeros((count, 5, 8), np.float32))
        source = probe(path, "image")
        assert matrix_probe(source, single=True).action == ("to_npy" if count == 1 else "blocked")
        assert matrix_probe(source, single=False).action == "blocked"
