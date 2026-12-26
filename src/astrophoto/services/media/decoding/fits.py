"""FITS structure checks, conversion and pixel verification."""

from __future__ import annotations

import math
from pathlib import Path
from typing import BinaryIO, overload

import fitsio
import numpy
import rawpy
from astropy.io import fits

from ....core.constants import FITS_BLOCK_SIZE_BYTES
from ....domain.assets import PixelRepresentationKind
from .formats import CAMERA_RAW_FORMATS
from .models import MediaConversionResult, MediaDecodeError, MediaProbeFactsRecord
from .raster import read_raster_pixels

_BITPIX_SAMPLE_TYPES = {
    8: "uint8",
    16: "int16",
    32: "int32",
    64: "int64",
    -32: "float32",
    -64: "float64",
}
_UNSIGNED_SAMPLE_ENCODINGS = {
    "uint16": (numpy.int16, numpy.uint16(1 << 15)),
    "uint32": (numpy.int32, numpy.uint32(1 << 31)),
    "uint64": (numpy.int64, numpy.uint64(1 << 63)),
}


def _has_only_structural_cards(
    fits_header_mapping: fits.Header,
    pixel_array_shape: tuple[int, ...],
) -> bool:
    """Check card order, types and comments independently of sample scaling.

    Args:
        fits_header_mapping: Primary HDU header metadata.
        pixel_array_shape: NumPy shape with FITS axis 1 last.
    """
    mandatory_header_keys = [
        "SIMPLE",
        "BITPIX",
        "NAXIS",
        *(f"NAXIS{axis_dimension_index}" for axis_dimension_index in range(1, len(pixel_array_shape) + 1)),
    ]
    fits_header_keys = list(fits_header_mapping)
    if (
        fits_header_mapping.get("SIMPLE") is not True
        or fits_header_keys[: len(mandatory_header_keys)] != mandatory_header_keys
        or len(set(fits_header_keys)) != len(fits_header_keys)
    ):
        return False
    if any(type(fits_header_mapping[header_card_name]) is not int for header_card_name in mandatory_header_keys[1:]):
        return False
    if set(fits_header_keys[len(mandatory_header_keys) :]) - {"EXTEND", "BZERO", "BSCALE"}:
        return False
    standard_header_comments = {
        "SIMPLE": "conforms to FITS standard",
        "BITPIX": "array data type",
        "NAXIS": "number of array dimensions",
    }
    if any(
        header_card_record.comment and header_card_record.comment != standard_header_comments.get(header_card_record.keyword)
        for header_card_record in fits_header_mapping.cards
    ):
        return False
    return "EXTEND" not in fits_header_mapping or type(fits_header_mapping["EXTEND"]) is bool


def inspect_fits_structure(source_file_path: Path, file_size_bytes: int) -> tuple[MediaProbeFactsRecord, bool]:
    """Validate primary FITS structure and summarize its samples without copying data.

    Args:
        source_file_path: Authorized FITS file to inspect.
        file_size_bytes: Expected total size of the source file.

    Returns:
        Primary-image facts and whether its bytes may be copied unchanged.
    """
    with fits.open(
        source_file_path,
        mode="readonly",
        memmap=True,
        lazy_load_hdus=True,
        checksum=False,
        ignore_blank=True,
    ) as fits_hdu_list:
        primary_fits_hdu = fits_hdu_list[0]
        fits_header_mapping = primary_fits_hdu.header
        fits_axis_count = int(fits_header_mapping.get("NAXIS", 0))
        if fits_axis_count < 2:
            raise MediaDecodeError("fits_primary_image_missing")
        if fits_axis_count > 3:
            raise MediaDecodeError("unsupported_image_dimensions")
        pixel_array_shape = tuple(
            int(fits_header_mapping.get(f"NAXIS{axis_dimension_index}", 0)) for axis_dimension_index in range(fits_axis_count, 0, -1)
        )
        if any(axis_element_count <= 0 for axis_element_count in pixel_array_shape):
            raise MediaDecodeError("invalid_image_dimensions")
        fits_bitpix_code = int(fits_header_mapping.get("BITPIX", 0))
        raw_sample_type = _BITPIX_SAMPLE_TYPES.get(fits_bitpix_code)
        if raw_sample_type is None:
            raise MediaDecodeError("unsupported_fits_bitpix")
        payload_size_bytes = math.prod(pixel_array_shape) * (abs(fits_bitpix_code) // 8)
        file_layout_info = primary_fits_hdu.fileinfo()
        payload_offset_bytes = file_layout_info.get("datLoc") if file_layout_info else None
        padded_payload_size_bytes = file_layout_info.get("datSpan") if file_layout_info else None
        if (
            not isinstance(payload_offset_bytes, int)
            or not isinstance(padded_payload_size_bytes, int)
            or padded_payload_size_bytes < payload_size_bytes
            or payload_offset_bytes + padded_payload_size_bytes > file_size_bytes
        ):
            raise MediaDecodeError("invalid_fits_payload")
        (
            image_width_pixels,
            image_height_pixels,
            image_channel_count,
            pixel_value_representation,
        ) = _parse_fits_shape(pixel_array_shape)

        scaling_bzero_value = fits_header_mapping.get("BZERO", 0)
        scaling_bscale_value = fits_header_mapping.get("BSCALE", 1)
        storage_sample_type = _resolve_fits_sample_type(fits_bitpix_code, raw_sample_type, scaling_bzero_value, scaling_bscale_value)
        has_nonstandard_scaling = (
            scaling_bscale_value != 1
            or "BLANK" in fits_header_mapping
            or (scaling_bzero_value != 0 and storage_sample_type == raw_sample_type)
        )
        media_probe_facts = MediaProbeFactsRecord(
            "fits",
            file_size_bytes,
            image_width_pixels,
            image_height_pixels,
            image_channel_count,
            pixel_value_representation,
            abs(fits_bitpix_code),
            storage_sample_type,
            {"array_shape": list(pixel_array_shape)},
            has_nonstandard_scaling=has_nonstandard_scaling,
        )
        can_copy_primary_fits = (
            payload_offset_bytes == FITS_BLOCK_SIZE_BYTES
            and file_size_bytes == payload_offset_bytes + padded_payload_size_bytes == estimate_fits_output_bytes(payload_size_bytes)
            and _has_only_structural_cards(fits_header_mapping, pixel_array_shape)
            and not has_nonstandard_scaling
        )
        return media_probe_facts, can_copy_primary_fits


def _parse_fits_shape(pixel_array_shape: tuple[int, ...]) -> tuple[int, int, int, PixelRepresentationKind]:
    """Read width, height and plane count without assuming that three planes are RGB.

    Args:
        pixel_array_shape: Height and width, optionally preceded by a plane count.
    """
    if len(pixel_array_shape) == 2:
        return pixel_array_shape[1], pixel_array_shape[0], 1, "mono"
    if len(pixel_array_shape) == 3:
        return pixel_array_shape[2], pixel_array_shape[1], pixel_array_shape[0], "unknown"
    raise MediaDecodeError("unsupported_image_dimensions")


def _build_native_pixels(source_pixel_array: numpy.ndarray, *, is_private_fits_array: bool) -> numpy.ndarray:
    """Return contiguous native-endian samples, swapping only private FITS storage in place.

    Args:
        source_pixel_array: Array returned by the media decoder.
        is_private_fits_array: Whether Astropy allocated the array privately.
    """
    native_sample_dtype = source_pixel_array.dtype.newbyteorder("=")
    # Only the private primary HDU read with memmap=False may be mutated.
    array_memory_flags = source_pixel_array.flags
    # Astropy reshapes a private 1-D allocation and exposes its big-endian view.
    pixel_array_owner = source_pixel_array if array_memory_flags.owndata else source_pixel_array.base
    if (
        is_private_fits_array
        and not source_pixel_array.dtype.isnative
        and array_memory_flags.writeable
        and array_memory_flags.c_contiguous
        and type(pixel_array_owner) is numpy.ndarray
        and pixel_array_owner.flags.owndata
        and pixel_array_owner.flags.writeable
        and pixel_array_owner.nbytes == source_pixel_array.nbytes
    ):
        return source_pixel_array.byteswap(inplace=True).view(native_sample_dtype)
    return numpy.ascontiguousarray(source_pixel_array, dtype=native_sample_dtype)


def read_media_pixels(
    media_path_or_stream: Path | BinaryIO,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Read exact storage samples from a path or an already verified stream.

    Args:
        media_path_or_stream: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts captured by the preview probe.

    Returns:
        A contiguous native-endian image with any channel or plane axis first.
    """
    source_file_format = media_probe_facts.media_file_format
    if source_file_format == "fits":
        # fitsio builds an index of extensions even for ext=0. Only read the primary HDU.
        fits_hdu_list = fits.open(
            media_path_or_stream,
            memmap=False,
            lazy_load_hdus=True,
            checksum=False,
            do_not_scale_image_data=True,
            ignore_blank=True,
        )
        try:
            source_pixel_array = fits_hdu_list[0].data
        finally:
            fits_hdu_list.close(closed=isinstance(media_path_or_stream, Path))
    elif source_file_format in CAMERA_RAW_FORMATS:
        raw_input_source = str(media_path_or_stream) if isinstance(media_path_or_stream, Path) else media_path_or_stream
        with rawpy.imread(raw_input_source) as raw_media_input:
            visible_raw_image = raw_media_input.raw_image_visible
            if visible_raw_image.ndim != 2:
                raise MediaDecodeError("raw_layout_unsupported")
            source_pixel_array = visible_raw_image.copy()
    else:
        source_pixel_array = read_raster_pixels(media_path_or_stream, media_probe_facts)
    native_pixel_array = _build_native_pixels(
        source_pixel_array,
        is_private_fits_array=source_file_format == "fits",
    )
    if source_file_format == "fits":
        return _restore_fits_storage_samples(native_pixel_array, media_probe_facts.sample_data_type)
    return native_pixel_array


def convert_to_fits(
    media_path_or_stream: BinaryIO | Path,
    *,
    media_probe_facts: MediaProbeFactsRecord,
    max_decoded_bytes: int,
) -> tuple[MediaConversionResult, bytes]:
    """Convert an authorized path or verified stream into one precision-preserving FITS image.

    Args:
        media_path_or_stream: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts admitted during the preview probe.
        max_decoded_bytes: Maximum decoded pixel bytes allowed for this conversion.

    Returns:
        Conversion metadata and the encoded FITS payload.
    """
    estimated_decoded_bytes = media_probe_facts.estimated_decoded_bytes
    if estimated_decoded_bytes is None or estimated_decoded_bytes > max_decoded_bytes:
        raise MediaDecodeError("decoded_memory_limit")
    source_pixel_array = read_media_pixels(media_path_or_stream, media_probe_facts)
    (
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        pixel_value_representation,
    ) = _parse_fits_shape(source_pixel_array.shape)
    if (image_width_pixels, image_height_pixels, image_channel_count) != (
        media_probe_facts.image_width_pixels,
        media_probe_facts.image_height_pixels,
        media_probe_facts.image_channel_count,
    ) or source_pixel_array.dtype.name != media_probe_facts.sample_data_type:
        raise MediaDecodeError("fits_structure_mismatch")
    if source_pixel_array.dtype.kind not in "uif" or source_pixel_array.dtype == numpy.float16:
        raise MediaDecodeError("sample_type_not_supported")
    with fitsio.FITS("mem://", "rw") as output_stream_handle:
        if source_pixel_array.dtype.kind == "f":
            # The one-shot CFITSIO writer converts +/- infinity to NaN.
            output_stream_handle.create_image_hdu(
                dims=source_pixel_array.shape,
                dtype=source_pixel_array.dtype,
            )
            output_stream_handle[0].write(source_pixel_array)
        else:
            output_stream_handle.write(source_pixel_array)
        # CFITSIO generates commentary cards even when no source header is supplied.
        output_stream_handle[0].delete_keys(
            header_card_record["name"]
            for header_card_record in output_stream_handle[0].read_header().records()
            if header_card_record["name"] == "COMMENT"
        )
        converted_payload_bytes = output_stream_handle.read_raw()
    # One primary image, with only structural cards and FITS block padding.
    if len(converted_payload_bytes) != estimate_fits_output_bytes(estimated_decoded_bytes):
        raise MediaDecodeError("fits_structure_mismatch")

    converted_media_facts = MediaProbeFactsRecord(
        "fits",
        len(converted_payload_bytes),
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        pixel_value_representation,
        source_pixel_array.dtype.itemsize * 8,
        source_pixel_array.dtype.name,
        {"array_shape": list(source_pixel_array.shape)},
    )
    return (
        MediaConversionResult(
            converted_media_facts,
            {
                "source_format": media_probe_facts.media_file_format,
                "conversion_method": "to_fits",
            },
        ),
        converted_payload_bytes,
    )


def _resolve_fits_sample_type(
    fits_bitpix_code: int,
    raw_sample_type: str,
    scaling_bzero_value: object,
    scaling_bscale_value: object,
) -> str:
    """Interpret standard FITS integer offsets while ignoring scientific scaling.

    Args:
        fits_bitpix_code: FITS BITPIX storage code.
        raw_sample_type: Storage dtype already selected from the validated BITPIX code.
        scaling_bzero_value: FITS BZERO card value.
        scaling_bscale_value: FITS BSCALE card value.
    """
    if scaling_bscale_value == 1:
        if fits_bitpix_code == 8 and scaling_bzero_value == -128:
            return "int8"
        if fits_bitpix_code in (16, 32, 64) and scaling_bzero_value == 1 << (fits_bitpix_code - 1):
            return f"uint{fits_bitpix_code}"
    return raw_sample_type


def _restore_fits_storage_samples(
    source_pixel_array: numpy.ndarray,
    storage_sample_type: str | None,
) -> numpy.ndarray:
    """Restore signed bytes or wider unsigned integers without scientific scaling.

    Args:
        source_pixel_array: Native-endian samples read without FITS scaling.
        storage_sample_type: Expected dtype after standard integer offset restoration.
    """
    if storage_sample_type is None or source_pixel_array.dtype.name == storage_sample_type:
        return source_pixel_array
    if storage_sample_type == "int8" and source_pixel_array.dtype == numpy.uint8:
        return numpy.bitwise_xor(source_pixel_array, numpy.uint8(1 << 7)).view(numpy.int8)
    unsigned_sample_encoding = _UNSIGNED_SAMPLE_ENCODINGS.get(storage_sample_type)
    if unsigned_sample_encoding is not None:
        signed_storage_dtype, sign_bit_mask = unsigned_sample_encoding
        if source_pixel_array.dtype == numpy.dtype(signed_storage_dtype):
            unsigned_pixel_view = source_pixel_array.view(numpy.dtype(storage_sample_type))
            return numpy.bitwise_xor(unsigned_pixel_view, sign_bit_mask)
    raise MediaDecodeError("fits_structure_mismatch")


@overload
def estimate_fits_output_bytes(decoded_size_bytes: int) -> int:
    """Estimate FITS bytes for a known payload size."""
    ...


@overload
def estimate_fits_output_bytes(decoded_size_bytes: None) -> None:
    """Preserve an unknown payload size."""
    ...


def estimate_fits_output_bytes(decoded_size_bytes: int | None) -> int | None:
    """Account for one structural header block and a whole number of data blocks.

    Args:
        decoded_size_bytes: Unpadded pixel payload size, or None when unknown.
    """
    if decoded_size_bytes is None:
        return None
    payload_block_count = (decoded_size_bytes + FITS_BLOCK_SIZE_BYTES - 1) // FITS_BLOCK_SIZE_BYTES
    return FITS_BLOCK_SIZE_BYTES * (1 + payload_block_count)
