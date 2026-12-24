"""Round-trip the proposed matrix defaults in an isolated local store."""

import numpy as np
import pytest
import zarr

from astrophoto.core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS
from astrophoto.storage.matrices import build_zarr_options


@pytest.mark.parametrize("dtype", [np.uint16, np.float32])
def test_zarr_storage_settings(tmp_path, dtype):
    path = tmp_path / "sample.zarr"
    pixels = np.zeros((2, 513, 515, 1), dtype=dtype)
    pixels[1, 511, 511:513, 0] = (0, 65535) if dtype == np.uint16 else (-0.125, 1.5)
    previous = zarr.config.get("async.concurrency")
    with zarr.config.set({"async.concurrency": RUNTIME_DEFAULT_ZARR_SETTINGS.concurrency}):
        array = zarr.create_array(
            store=path, shape=pixels.shape, dtype=dtype, **build_zarr_options(RUNTIME_DEFAULT_ZARR_SETTINGS, pixels.shape)
        )
        array[:] = pixels
        assert array.nchunks_initialized == array.nchunks == 8
        opened = zarr.open_array(store=path, mode="r", config={"read_missing_chunks": False})
        assert opened.dtype == pixels.dtype
        np.testing.assert_array_equal(opened[:], pixels)
        np.testing.assert_array_equal(opened[1:2, 510:, 510:], pixels[1:2, 510:, 510:])
        stored = opened.nbytes_stored()
        assert 0 < stored < pixels.nbytes
    assert zarr.config.get("async.concurrency") == previous


@pytest.mark.parametrize("dtype", [np.uint16, np.float32])
def test_zarr_missing_zero_chunk_cannot_silently_return_fill_values(tmp_path, dtype):
    path = tmp_path / "missing.zarr"
    pixels = np.zeros((1, 8, 12, 1), dtype=dtype)
    array = zarr.create_array(
        store=path, shape=pixels.shape, dtype=dtype, **build_zarr_options(RUNTIME_DEFAULT_ZARR_SETTINGS, pixels.shape)
    )
    array[:] = pixels
    (path / "c/0/0/0/0").unlink()

    opened = zarr.open_array(store=path, mode="r", config={"read_missing_chunks": False})
    with pytest.raises(zarr.errors.ChunkNotFoundError):
        opened[:]
