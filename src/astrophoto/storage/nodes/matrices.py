"""Read and write uncompressed, session-owned node image matrices."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy

from ..matrices import read_image_array
from ..media.identity import MediaFileIdentity

NODE_IMAGE_SUFFIX = ".npy"


def write_node_image_matrix(destination_image_path: Path, source_image_pixels: numpy.ndarray) -> None:
    """Write one HWC matrix without changing its sample type or pixel values.

    Args:
        destination_image_path: Exclusive path allocated within a node stage.
        source_image_pixels: Numeric image samples in height, width, channel order.
    """
    if (
        source_image_pixels.ndim != 3
        or not source_image_pixels.size
        or not all(source_image_pixels.shape)
        or source_image_pixels.dtype.kind not in "uif"
    ):
        raise ValueError("Expected a numeric HWC image")
    with destination_image_path.open("xb") as destination_image_stream:
        numpy.save(destination_image_stream, source_image_pixels, allow_pickle=False)
        destination_image_stream.flush()
        os.fsync(destination_image_stream.fileno())


def write_node_image_from_zarr(
    destination_image_path: Path,
    source_image_path: Path,
    expected_source_identity: MediaFileIdentity,
) -> None:
    """Decode a verified library frame into an independently owned node image.

    Args:
        destination_image_path: Exclusive path allocated within a node stage.
        source_image_path: Registered Zarr image directory.
        expected_source_identity: Identity recorded for the source image.
    """
    source_image_pixels = read_image_array(source_image_path, expected_source_identity)
    write_node_image_matrix(destination_image_path, source_image_pixels)


@contextmanager
def open_node_image_matrix(source_image_path: Path) -> Iterator[numpy.memmap]:
    """Borrow one read-only HWC matrix for the lifetime of its memory map.

    Args:
        source_image_path: Existing node-owned image file.

    Yields:
        Read-only memory-mapped numeric image samples.
    """
    source_image_pixels = numpy.load(source_image_path, mmap_mode="r", allow_pickle=False)
    try:
        if (
            not isinstance(source_image_pixels, numpy.memmap)
            or source_image_pixels.ndim != 3
            or not source_image_pixels.size
            or not all(source_image_pixels.shape)
            or source_image_pixels.dtype.kind not in "uif"
        ):
            raise ValueError("Invalid node image matrix")
        yield source_image_pixels
    finally:
        if isinstance(source_image_pixels, numpy.memmap) and source_image_pixels._mmap is not None:
            source_image_pixels._mmap.close()
        elif isinstance(source_image_pixels, numpy.lib.npyio.NpzFile):
            source_image_pixels.close()
