"""Translate validated storage settings into lossless Zarr array creation options."""

from ..core.config.system import RuntimeZarrSettings


def build_zarr_array_options(
    zarr_runtime_settings: RuntimeZarrSettings,
    matrix_array_shape: tuple[int, int, int, int],
) -> dict[str, object]:
    """Build chunked, lossless Zarr v3 options for one BHWC matrix.

    Each chunk contains every channel for one frame tile. Zero-filled tiles are
    written explicitly so missing chunks remain detectable on read.

    Args:
        zarr_runtime_settings: Validated format, tile size, compression level and concurrency settings.
        matrix_array_shape: Four-dimensional BHWC shape as batch, height, width and channel count.

    Returns:
        Zarr array creation options for the matrix storage experiment.
    """
    from zarr.codecs import ZstdCodec

    _, frame_height_pixels, frame_width_pixels, matrix_channel_count = matrix_array_shape
    return {
        "zarr_format": zarr_runtime_settings.zarr_format_version,
        "chunks": (
            1,
            min(frame_height_pixels, zarr_runtime_settings.chunk_edge_pixels),
            min(frame_width_pixels, zarr_runtime_settings.chunk_edge_pixels),
            matrix_channel_count,
        ),
        "compressors": [ZstdCodec(level=zarr_runtime_settings.zstd_compression_level)],
        "config": {"write_empty_chunks": True, "read_missing_chunks": False},
        "overwrite": False,
    }
