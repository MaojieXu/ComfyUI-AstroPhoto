"""Encode independent HWC images and read registered Zarr v3 arrays."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy

from ..core.config.system import RuntimeZarrSettings
from .media.identity import ZARR_IMAGE_FILENAMES, MediaFileIdentity, assert_file_identity

if TYPE_CHECKING:
    import zarr

ZARR_IMAGE_SUFFIX = ".zarr"


@cache
def is_archive_available() -> bool:
    """Register the standard Pcodec serializer once in every reading or writing process."""
    try:
        from imagecodecs import PCODEC
        from imagecodecs.zarr import Pcodec, register_codecs
        from zarr.registry import get_codec_class

        if PCODEC.available:
            register_codecs(["pcodec"])
            return get_codec_class("imagecodecs_pcodec") is Pcodec
    except (ImportError, AttributeError, KeyError, ValueError, OSError):
        return False
    return False


def encode_image_array(
    source_pixel_array: numpy.ndarray, runtime_zarr_settings: RuntimeZarrSettings, *, is_archive_frame: bool = False
) -> dict[str, memoryview]:
    """Produce a standard array descriptor and one independently readable lossless chunk.

    Args:
        source_pixel_array: Native grayscale or plane-first RGB samples.
        runtime_zarr_settings: Compression policy for this new array.
        is_archive_frame: Select Pco instead of the import codec.
    """
    import zarr
    from zarr.codecs import BloscCodec
    from zarr.core.chunk_key_encodings import DefaultChunkKeyEncoding
    from zarr.storage import MemoryStore

    image_pixel_matrix = source_pixel_array[..., None] if source_pixel_array.ndim == 2 else numpy.moveaxis(source_pixel_array, 0, -1)
    if image_pixel_matrix.ndim != 3 or not image_pixel_matrix.size or image_pixel_matrix.dtype.kind not in "uif":
        raise ValueError("Expected a nonempty numeric image")
    image_serializer_codec = "auto"
    if is_archive_frame:
        if not is_archive_available():
            raise ValueError("Pco serializer unavailable")
        from imagecodecs.zarr import Pcodec

        image_serializer_codec = Pcodec(level=runtime_zarr_settings.runtime_archive_settings.compression_level_value)
    encoded_image_parts = {}
    zarr.create_array(
        store=MemoryStore(encoded_image_parts),
        data=numpy.ascontiguousarray(image_pixel_matrix),
        zarr_format=3,
        chunks=image_pixel_matrix.shape,
        chunk_key_encoding=DefaultChunkKeyEncoding(separator="."),
        serializer=image_serializer_codec,
        compressors=[]
        if is_archive_frame
        else [
            BloscCodec(
                cname=runtime_zarr_settings.compression_codec_name,
                clevel=runtime_zarr_settings.compression_level_value,
                shuffle=runtime_zarr_settings.compression_shuffle_mode,
                typesize=image_pixel_matrix.dtype.itemsize,
            )
        ],
        config={"write_empty_chunks": True, "read_missing_chunks": False},
    )
    if encoded_image_parts.keys() != set(ZARR_IMAGE_FILENAMES):
        raise ValueError("Unexpected Zarr image layout")
    return {
        image_part_name: memoryview(image_part_buffer.as_numpy_array())
        for image_part_name, image_part_buffer in encoded_image_parts.items()
    }


def inspect_image_array(image_directory_path: Path, expected_file_identity: MediaFileIdentity) -> zarr.Array:
    """Open one verified HWC array without reading the chunk.

    Args:
        image_directory_path: Registered array directory.
        expected_file_identity: Recorded directory, descriptor and chunk identities.
    """
    import zarr

    if not expected_file_identity.image_part_identities:
        raise ValueError("Missing image member identities")
    assert_file_identity(image_directory_path, expected_file_identity)
    is_archive_available()
    stored_image_array = zarr.open_array(store=image_directory_path, mode="r", zarr_format=3, config={"read_missing_chunks": False})
    if (
        stored_image_array.ndim != 3
        or not all(stored_image_array.shape)
        or stored_image_array.chunks != stored_image_array.shape
        or stored_image_array.dtype.kind not in "uif"
    ):
        raise ValueError("Invalid image layout")
    return stored_image_array


def read_image_array(image_directory_path: Path, expected_file_identity: MediaFileIdentity) -> numpy.ndarray:
    """Decode one image in its native sample type and verify the read.

    Args:
        image_directory_path: Registered image store.
        expected_file_identity: Identity captured at registration.
    """
    image_pixel_matrix = inspect_image_array(image_directory_path, expected_file_identity)[:]
    assert_file_identity(image_directory_path, expected_file_identity)
    return image_pixel_matrix


def write_staged_frame(target_image_path: Path, frame_pixel_matrix: numpy.ndarray, *, runtime_zarr_settings: RuntimeZarrSettings) -> None:
    """Encode a private HWC result in a new stage directory.

    Args:
        target_image_path: Unpublished node output.
        frame_pixel_matrix: Native floating point HWC pixels.
        runtime_zarr_settings: Active compression settings.
    """
    if frame_pixel_matrix.dtype != numpy.float32 or frame_pixel_matrix.ndim != 3 or frame_pixel_matrix.shape[-1] not in (1, 3):
        raise ValueError("Expected a Float32 gray or RGB image")
    encoded_image_parts = encode_image_array(numpy.moveaxis(frame_pixel_matrix, -1, 0), runtime_zarr_settings)
    target_image_path.mkdir()
    for image_part_name, image_part_buffer in encoded_image_parts.items():
        with (target_image_path / image_part_name).open("xb") as image_part_stream:
            image_part_stream.write(image_part_buffer)
