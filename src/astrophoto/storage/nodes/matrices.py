"""Read and write uncompressed, session-owned node image matrices."""

import io
import math
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

import numpy

from ...core.resource_lifecycle import register_runtime_resource, resolve_borrowed_resource_id
from ..matrices import inspect_image_array
from ..media.identity import MediaFileIdentity, assert_file_identity

NODE_IMAGE_SUFFIX = ".npy"


def _write_matrix_header(matrix_header_stream: BinaryIO, image_array_shape: tuple[int, ...], image_sample_dtype: numpy.dtype) -> None:
    """Write the same HWC header for space accounting and mapped output.

    Args:
        matrix_header_stream: Destination at byte zero.
        image_array_shape: Height, width and channels.
        image_sample_dtype: Native source sample representation.
    """
    numpy.lib.format.write_array_header_1_0(matrix_header_stream, {
        "descr": image_sample_dtype.str, "fortran_order": False, "shape": tuple(map(int, image_array_shape)),
    })


def measure_matrix_bytes(image_array_shape: tuple[int, ...], image_sample_dtype: numpy.dtype) -> int:
    """Measure exactly the uncompressed, interleaved array and its NPY header.

    Args:
        image_array_shape: Height, width and channels in working order.
        image_sample_dtype: Preserved numeric sample representation.
    """
    with io.BytesIO() as matrix_header_stream:
        _write_matrix_header(matrix_header_stream, image_array_shape, image_sample_dtype)
        return matrix_header_stream.tell() + math.prod(map(int, image_array_shape)) * image_sample_dtype.itemsize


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
    from zarr.core.buffer.cpu import NDBuffer

    stored_image_array = inspect_image_array(source_image_path, expected_source_identity)
    with destination_image_path.open("xb+") as destination_image_stream:
        _write_matrix_header(destination_image_stream, stored_image_array.shape, stored_image_array.dtype)
        destination_image_stream.flush()
        mapped_image_pixels = numpy.memmap(
            destination_image_stream, dtype=stored_image_array.dtype, mode="r+",
            offset=destination_image_stream.tell(), shape=stored_image_array.shape,
        )
        image_mapping_registration = register_runtime_resource("mmap", mapped_image_pixels.nbytes)
        try:
            stored_image_array.get_basic_selection(Ellipsis, out=NDBuffer.from_numpy_array(mapped_image_pixels))
            assert_file_identity(source_image_path, expected_source_identity)
            mapped_image_pixels.flush()
        finally:
            try:
                mapped_image_pixels._mmap.close()
            except (BufferError, OSError):
                image_mapping_registration.record_resource_change("cleanup_failed")
                raise
            image_mapping_registration.record_resource_change("unmap")
        os.fsync(destination_image_stream.fileno())


@contextmanager
def open_node_image_matrix(source_image_path: Path) -> Iterator[numpy.memmap]:
    """Borrow one read-only HWC matrix for the lifetime of its memory map.

    Args:
        source_image_path: Existing node-owned image file.

    Yields:
        Read-only memory-mapped numeric image samples.
    """
    with source_image_path.open("rb") as source_image_stream, open_node_image_stream(source_image_stream) as mapped_image_pixels:
        yield mapped_image_pixels


@contextmanager
def open_node_image_stream(source_image_stream: BinaryIO) -> Iterator[numpy.memmap]:
    """Map pixels on the caller's open handle without resolving its path again.

    Args:
        source_image_stream: Node NPY stream positioned at its header.

    Yields:
        Numeric HWC samples valid only inside this scope.
    """
    image_array_shape, image_sample_dtype, is_fortran_ordered = read_node_image_header(source_image_stream)
    mapped_image_pixels = numpy.memmap(
        source_image_stream, dtype=image_sample_dtype, mode="r", offset=source_image_stream.tell(),
        shape=image_array_shape, order="F" if is_fortran_ordered else "C",
    )
    image_mapping_registration = register_runtime_resource(
        "mmap", mapped_image_pixels.nbytes, parent_resource_id=resolve_borrowed_resource_id(getattr(source_image_stream, "name", None))
    )
    try:
        with image_mapping_registration.open_resource_borrow():
            yield mapped_image_pixels
    finally:
        try:
            mapped_image_pixels._mmap.close()
        except (BufferError, OSError):
            image_mapping_registration.record_resource_change("cleanup_failed")
            raise
        image_mapping_registration.record_resource_change("unmap")


def read_node_image_header(source_image_stream: BinaryIO) -> tuple[tuple[int, ...], numpy.dtype, bool]:
    """Validate NPY metadata and payload length without mapping any pixels.

    Args:
        source_image_stream: Open node file positioned at its header.

    Returns:
        HWC shape, sample type and Fortran order flag, leaving the stream at pixel data.
    """
    header_format_version = numpy.lib.format.read_magic(source_image_stream)
    if header_format_version == (1, 0):
        read_header_callback = numpy.lib.format.read_array_header_1_0
    elif header_format_version == (2, 0):
        read_header_callback = numpy.lib.format.read_array_header_2_0
    else:
        raise ValueError("Unsupported node image header")
    image_array_shape, is_fortran_ordered, image_sample_dtype = read_header_callback(source_image_stream)
    pixel_data_offset = source_image_stream.tell()
    if (
        len(image_array_shape) != 3
        or min(image_array_shape) <= 0
        or image_sample_dtype.kind not in "uif"
        or pixel_data_offset + math.prod(image_array_shape) * image_sample_dtype.itemsize > os.fstat(source_image_stream.fileno()).st_size
    ):
        raise ValueError("Invalid node image matrix")
    return image_array_shape, image_sample_dtype, is_fortran_ordered
