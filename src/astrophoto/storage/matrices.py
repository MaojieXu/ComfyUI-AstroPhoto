"""Translate validated storage settings into lossless Zarr creation options."""

from ..core.config.system import RuntimeZarrSettings


def build_zarr_options(settings: RuntimeZarrSettings, shape: tuple[int, int, int, int]) -> dict[str, object]:
    """Chunk BHWC matrices by frame and tile, keeping all channels together.

    Zero tiles must exist on disk so that missing chunks can be detected.
    """
    from zarr.codecs import ZstdCodec

    _, height, width, channels = shape
    return {
        "zarr_format": settings.format,
        "chunks": (1, min(height, settings.tile), min(width, settings.tile), channels),
        "compressors": [ZstdCodec(level=settings.zstd_level)],
        "config": {"write_empty_chunks": True, "read_missing_chunks": False},
        "overwrite": False,
    }
