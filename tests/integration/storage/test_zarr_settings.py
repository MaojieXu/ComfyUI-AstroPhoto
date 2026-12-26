"""Verify Zarr array preparation with grayscale and RGB, non-default settings, missing chunks and exact pixels."""

from pathlib import Path

import numpy
import pytest
import zarr
from zarr.codecs import ZstdCodec

from astrophoto.core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS, RuntimeZarrSettings
from astrophoto.storage.matrices import build_zarr_array_options


def _write_zarr_matrix(zarr_store_path: Path, source_pixel_values: numpy.ndarray, zarr_array_options: dict[str, object]) -> zarr.Array:
    """Create the store with the original sample type and write every tile.

    Args:
        zarr_store_path: Empty location for the isolated array.
        source_pixel_values: BHWC pixels to verify after reopening.
        zarr_array_options: Creation options produced by the storage layer.
    """
    created_zarr_array = zarr.create_array(
        store=zarr_store_path, shape=source_pixel_values.shape, dtype=source_pixel_values.dtype, **zarr_array_options
    )
    created_zarr_array[:] = source_pixel_values
    return created_zarr_array


@pytest.mark.parametrize(
    ("bhwc_matrix_shape", "expected_chunk_shape"),
    [((8, 5, 19, 3), (1, 5, 16, 3)), ((3, 19, 5, 1), (1, 16, 5, 1))],
)
def test_zarr_tiles_clip_each_spatial_axis_independently(bhwc_matrix_shape, expected_chunk_shape):
    assert build_zarr_array_options(RuntimeZarrSettings(tile=16), bhwc_matrix_shape)["chunks"] == expected_chunk_shape


@pytest.mark.parametrize("matrix_pixel_dtype", [numpy.uint16, numpy.float32])
def test_zarr_rgb_non_default_settings_preserve_exact_pixels(tmp_path: Path, matrix_pixel_dtype: type[numpy.uint16 | numpy.float32]):
    runtime_zarr_settings = RuntimeZarrSettings(tile=16, zstd_level=7, concurrency=2)
    matrix_array_shape = (2, 37, 41, 3)
    zarr_store_path = tmp_path / "rgb-matrix.zarr"
    expected_chunk_shape = (1, 16, 16, 3)
    zarr_array_options = build_zarr_array_options(runtime_zarr_settings, matrix_array_shape)
    linear_pixel_values = numpy.arange(numpy.prod(matrix_array_shape), dtype=numpy.int64)
    if matrix_pixel_dtype is numpy.uint16:
        expected_pixel_values = ((linear_pixel_values * 257) % 65536).astype(numpy.uint16).reshape(matrix_array_shape)
    else:
        expected_pixel_values = (((linear_pixel_values % 4096).astype(numpy.float32) - 127.5) / 32.0).reshape(matrix_array_shape)

    assert zarr_array_options["zarr_format"] == 3
    assert zarr_array_options["chunks"] == expected_chunk_shape
    assert zarr_array_options["compressors"] == [ZstdCodec(level=7)]
    assert zarr_array_options["config"] == {"write_empty_chunks": True, "read_missing_chunks": False}
    previous_concurrency_limit = zarr.config.get("async.concurrency")
    with zarr.config.set({"async.concurrency": runtime_zarr_settings.concurrent_operation_count}):
        created_zarr_array = _write_zarr_matrix(zarr_store_path, expected_pixel_values, zarr_array_options)
        assert created_zarr_array.chunks == expected_chunk_shape
        assert created_zarr_array.nchunks_initialized == created_zarr_array.nchunks == 18
        opened_zarr_array = zarr.open_array(store=zarr_store_path, mode="r", config={"read_missing_chunks": False})
        assert opened_zarr_array.dtype == expected_pixel_values.dtype
        loaded_pixel_values = opened_zarr_array[:]
        assert loaded_pixel_values.tobytes() == expected_pixel_values.tobytes()
        assert opened_zarr_array.compressors == (ZstdCodec(level=7),)
        assert opened_zarr_array.nbytes_stored() > 0
    assert zarr.config.get("async.concurrency") == previous_concurrency_limit


@pytest.mark.parametrize("matrix_pixel_dtype", [numpy.uint16, numpy.float32])
def test_zarr_rgb_missing_zero_chunk_raises_not_found(tmp_path: Path, matrix_pixel_dtype: type[numpy.uint16 | numpy.float32]):
    runtime_zarr_settings = RuntimeZarrSettings(tile=16, zstd_level=7, concurrency=2)
    matrix_array_shape = (2, 18, 18, 3)
    zarr_store_path = tmp_path / "rgb-missing.zarr"
    expected_pixel_values = numpy.zeros(matrix_array_shape, dtype=matrix_pixel_dtype)
    expected_pixel_values[1, 17, 17, :] = 65535 if matrix_pixel_dtype is numpy.uint16 else -0.125
    with zarr.config.set({"async.concurrency": runtime_zarr_settings.concurrent_operation_count}):
        created_zarr_array = _write_zarr_matrix(
            zarr_store_path, expected_pixel_values, build_zarr_array_options(runtime_zarr_settings, matrix_array_shape)
        )
        assert created_zarr_array.nchunks_initialized == created_zarr_array.nchunks == 8
    missing_chunk_path = zarr_store_path / "c" / "0" / "0" / "0" / "0"
    missing_chunk_path.unlink()

    opened_zarr_array = zarr.open_array(store=zarr_store_path, mode="r", config={"read_missing_chunks": False})
    with pytest.raises(zarr.errors.ChunkNotFoundError):
        opened_zarr_array[0:1, 0:16, 0:16, :]
    numpy.testing.assert_array_equal(
        opened_zarr_array[1:2, 16:18, 16:18, :],
        expected_pixel_values[1:2, 16:18, 16:18, :],
    )


@pytest.mark.parametrize("matrix_pixel_dtype", [numpy.uint16, numpy.float32])
def test_zarr_default_grayscale_tiles_preserve_boundary_values(tmp_path: Path, matrix_pixel_dtype: type[numpy.uint16 | numpy.float32]):
    zarr_store_path = tmp_path / "mono.zarr"
    expected_pixel_values = numpy.zeros((2, 513, 515, 1), dtype=matrix_pixel_dtype)
    expected_pixel_values[1, 511, 511:513, 0] = (0, 65535) if matrix_pixel_dtype is numpy.uint16 else (-0.125, 1.5)
    zarr_array_options = build_zarr_array_options(RUNTIME_DEFAULT_ZARR_SETTINGS, expected_pixel_values.shape)

    _write_zarr_matrix(zarr_store_path, expected_pixel_values, zarr_array_options)
    opened_zarr_array = zarr.open_array(store=zarr_store_path, mode="r", config={"read_missing_chunks": False})

    assert opened_zarr_array.dtype == expected_pixel_values.dtype
    assert zarr_array_options["overwrite"] is False
    assert opened_zarr_array.nchunks_initialized == opened_zarr_array.nchunks == 8
    assert 0 < opened_zarr_array.nbytes_stored() < expected_pixel_values.nbytes
    numpy.testing.assert_array_equal(opened_zarr_array[:], expected_pixel_values)
    numpy.testing.assert_array_equal(opened_zarr_array[1:2, 510:, 510:], expected_pixel_values[1:2, 510:, 510:])
