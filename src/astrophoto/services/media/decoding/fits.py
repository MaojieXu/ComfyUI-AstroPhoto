"""FITS structure checks, conversion and pixel verification."""

from __future__ import annotations

import math
from pathlib import Path
from typing import BinaryIO

import fitsio
import numpy
import rawpy
from astropy.io import fits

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
_UNSIGNED_SAMPLE_SHIFTS = {
    16: numpy.uint16(1 << 15),
    32: numpy.uint32(1 << 31),
    64: numpy.uint64(1 << 63),
}


def _can_copy_primary(
    fits_header_mapping: fits.Header,
    pixel_array_shape: tuple[int, ...],
    fits_bitpix_code: int,
    storage_sample_type: str,
) -> bool:
    """Return whether the primary HDU has only structural FITS metadata.

    Args:
        fits_header_mapping: Primary HDU header metadata.
        pixel_array_shape: FITS storage-axis dimensions.
        fits_bitpix_code: FITS BITPIX storage code.
        storage_sample_type: Resolved physical sample dtype name.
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
    if "EXTEND" in fits_header_mapping and type(fits_header_mapping["EXTEND"]) is not bool:
        return False
    if fits_header_mapping.get("BSCALE", 1) != 1:
        return False
    scaling_offset_value = fits_header_mapping.get("BZERO", 0)
    return (
        scaling_offset_value == 0
        or (fits_bitpix_code == 8 and storage_sample_type == "int8")
        or (fits_bitpix_code in (16, 32, 64) and storage_sample_type == f"uint{fits_bitpix_code}")
    )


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
        if any(dimension_axis_count <= 0 for dimension_axis_count in pixel_array_shape):
            raise MediaDecodeError("invalid_image_dimensions")
        fits_bitpix_code = int(fits_header_mapping.get("BITPIX", 0))
        if fits_bitpix_code not in (8, 16, 32, 64, -32, -64):
            raise MediaDecodeError("unsupported_fits_bitpix")
        payload_size_bytes = math.prod(pixel_array_shape) * (abs(fits_bitpix_code) // 8)
        file_layout_info = primary_fits_hdu.fileinfo()
        payload_start_offset = file_layout_info.get("datLoc") if file_layout_info else None
        payload_byte_span = file_layout_info.get("datSpan") if file_layout_info else None
        if (
            not isinstance(payload_start_offset, int)
            or not isinstance(payload_byte_span, int)
            or payload_byte_span < payload_size_bytes
            or payload_start_offset + payload_byte_span > file_size_bytes
        ):
            raise MediaDecodeError("invalid_fits_payload")
        (
            image_width_pixels,
            image_height_pixels,
            image_channel_count,
            pixel_value_representation,
        ) = _parse_fits_shape(pixel_array_shape)

        storage_sample_type = _resolve_fits_sample_type(
            fits_bitpix_code,
            fits_header_mapping.get("BZERO", 0),
            fits_header_mapping.get("BSCALE", 1),
        )
        has_scaled_samples = (
            fits_header_mapping.get("BSCALE", 1) != 1
            or "BLANK" in fits_header_mapping
            or (fits_header_mapping.get("BZERO", 0) != 0 and storage_sample_type == _BITPIX_SAMPLE_TYPES[fits_bitpix_code])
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
            has_nonstandard_scaling=has_scaled_samples,
        )
        can_copy_primary_fits = (
            payload_start_offset == 2880
            and file_size_bytes == payload_start_offset + payload_byte_span == estimate_fits_output_bytes(media_probe_facts)
        )
        return media_probe_facts, can_copy_primary_fits and _can_copy_primary(
            fits_header_mapping,
            pixel_array_shape,
            fits_bitpix_code,
            storage_sample_type,
        )


def _parse_fits_shape(pixel_array_shape: tuple[int, ...]):
    """Convert a FITS storage axis shape into display width, height and channels.

    Args:
        pixel_array_shape: FITS storage-axis dimensions in file order.
    """
    if len(pixel_array_shape) == 2:
        return pixel_array_shape[1], pixel_array_shape[0], 1, "mono"
    if len(pixel_array_shape) == 3:
        return pixel_array_shape[2], pixel_array_shape[1], pixel_array_shape[0], "unknown"
    raise MediaDecodeError("unsupported_image_dimensions")


def _build_native_pixels(source_pixel_array: numpy.ndarray, *, is_private_fits_array: bool) -> numpy.ndarray:
    """Return a mutable native-endian view only for an owned decoder buffer.

    Args:
        source_pixel_array: Array returned by the media decoder.
        is_private_fits_array: Whether Astropy allocated the array privately.
    """
    native_pixel_array = source_pixel_array.dtype.newbyteorder("=")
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
        return source_pixel_array.byteswap(inplace=True).view(native_pixel_array)
    return numpy.ascontiguousarray(source_pixel_array, dtype=native_pixel_array)


def read_media_pixels(
    source_file_path: Path | BinaryIO,
    media_probe_facts: MediaProbeFactsRecord,
) -> numpy.ndarray:
    """Read exact storage samples from a path or an already verified stream.

    Args:
        source_file_path: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts captured by the preview probe.

    Returns:
        A contiguous native-endian array in channel-first layout.
    """
    source_file_format = media_probe_facts.media_file_format
    if source_file_format == "fits":
        # fitsio builds an index of extensions even for ext=0. Only read the primary HDU.
        fits_hdu_list = fits.open(
            source_file_path,
            memmap=False,
            lazy_load_hdus=True,
            checksum=False,
            do_not_scale_image_data=True,
            ignore_blank=True,
        )
        try:
            source_pixel_array = fits_hdu_list[0].data
        finally:
            fits_hdu_list.close(closed=isinstance(source_file_path, Path))
    elif source_file_format in CAMERA_RAW_FORMATS:
        raw_input_source = str(source_file_path) if isinstance(source_file_path, Path) else source_file_path
        with rawpy.imread(raw_input_source) as raw_media_input:
            visible_raw_image = raw_media_input.raw_image_visible
            if visible_raw_image.ndim != 2:
                raise MediaDecodeError("raw_layout_unsupported")
            source_pixel_array = visible_raw_image.copy()
    else:
        source_pixel_array = read_raster_pixels(source_file_path, media_probe_facts)
    native_pixel_array = _build_native_pixels(
        source_pixel_array,
        is_private_fits_array=source_file_format == "fits",
    )
    if source_file_format == "fits":
        return _restore_fits_storage_samples(native_pixel_array, media_probe_facts.sample_data_type)
    return native_pixel_array


def convert_to_fits(
    media_input_stream: BinaryIO | Path,
    *,
    media_probe_facts: MediaProbeFactsRecord,
    max_decoded_bytes: int,
) -> tuple[MediaConversionResult, bytes]:
    """Convert an authorized path or verified stream into one precision-preserving FITS image.

    Args:
        media_input_stream: Authorized path or caller-owned binary stream.
        media_probe_facts: Facts admitted during the preview probe.
        max_decoded_bytes: Maximum decoded pixel bytes allowed for this conversion.

    Returns:
        Conversion metadata and the encoded FITS payload.
    """
    decoded_size_estimate = media_probe_facts.estimated_decoded_bytes
    if decoded_size_estimate is None or decoded_size_estimate > max_decoded_bytes:
        raise MediaDecodeError("decoded_memory_limit")
    source_pixel_array = read_media_pixels(media_input_stream, media_probe_facts)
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
    if len(converted_payload_bytes) != estimate_fits_output_bytes(media_probe_facts):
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
    scaling_bzero_value: object,
    scaling_bscale_value: object,
) -> str:
    """Resolve the physical sample type from FITS BITPIX and scaling cards.

    Args:
        fits_bitpix_code: FITS BITPIX storage code.
        scaling_bzero_value: FITS BZERO card value.
        scaling_bscale_value: FITS BSCALE card value.
    """
    raw_sample_type = _BITPIX_SAMPLE_TYPES.get(fits_bitpix_code)
    if raw_sample_type is None:
        raise MediaDecodeError("unsupported_fits_bitpix")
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
    """Restore unsigned FITS storage values without applying scientific scaling.

    Args:
        source_pixel_array: Native-endian samples read without FITS scaling.
        storage_sample_type: Resolved physical sample dtype name.
    """
    if storage_sample_type is None or source_pixel_array.dtype.name == storage_sample_type:
        return source_pixel_array
    if storage_sample_type == "int8" and source_pixel_array.dtype == numpy.uint8:
        return numpy.bitwise_xor(source_pixel_array, numpy.uint8(1 << 7)).view(numpy.int8)
    unsigned_dtype_offsets = {"uint16": numpy.int16, "uint32": numpy.int32, "uint64": numpy.int64}
    if storage_sample_type in unsigned_dtype_offsets and source_pixel_array.dtype == numpy.dtype(
        unsigned_dtype_offsets[storage_sample_type]
    ):
        unsigned_pixel_view = source_pixel_array.view(numpy.dtype(storage_sample_type))
        return numpy.bitwise_xor(
            unsigned_pixel_view,
            _UNSIGNED_SAMPLE_SHIFTS[int(storage_sample_type[4:])],
        )
    raise MediaDecodeError("fits_structure_mismatch")


def estimate_fits_output_bytes(media_probe_facts: MediaProbeFactsRecord) -> int | None:
    """Estimate the one-image FITS payload size including 2880-byte blocks.

    Args:
        media_probe_facts: Media facts whose decoded footprint is estimated.
    """
    decoded_size_bytes = media_probe_facts.estimated_decoded_bytes
    return None if decoded_size_bytes is None else 2880 * (1 + (decoded_size_bytes + 2879) // 2880)
