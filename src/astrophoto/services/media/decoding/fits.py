"""FITS structure checks, conversion and pixel verification."""

from __future__ import annotations

import math
from pathlib import Path

import fitsio
import numpy as np
import rawpy
from astropy.io import fits

from .formats import RAW_FORMATS
from .models import ConversionResult, MediaDecodeError, MediaFacts
from .raster import read_raster

_BITPIX_SAMPLE_TYPES = {
    8: "uint8",
    16: "int16",
    32: "int32",
    64: "int64",
    -32: "float32",
    -64: "float64",
}
_UNSIGNED_SHIFTS = {
    16: np.uint16(1 << 15),
    32: np.uint32(1 << 31),
    64: np.uint64(1 << 63),
}


def _can_copy_primary(header: fits.Header, shape: tuple[int, ...], bitpix: int, sample: str) -> bool:
    # Only an unambiguous primary image may bypass metadata stripping.
    mandatory = ["SIMPLE", "BITPIX", "NAXIS", *(f"NAXIS{i}" for i in range(1, len(shape) + 1))]
    keys = list(header)
    if header.get("SIMPLE") is not True or keys[: len(mandatory)] != mandatory or len(set(keys)) != len(keys):
        return False
    if any(type(header[key]) is not int for key in mandatory[1:]):
        return False
    if set(keys[len(mandatory) :]) - {"EXTEND", "BZERO", "BSCALE"}:
        return False
    standard_comments = {
        "SIMPLE": "conforms to FITS standard",
        "BITPIX": "array data type",
        "NAXIS": "number of array dimensions",
    }
    if any(card.comment and card.comment != standard_comments.get(card.keyword) for card in header.cards):
        return False
    if "EXTEND" in header and type(header["EXTEND"]) is not bool:
        return False
    if header.get("BSCALE", 1) != 1:
        return False
    zero = header.get("BZERO", 0)
    return zero == 0 or (bitpix == 8 and sample == "int8") or (bitpix in (16, 32, 64) and sample == f"uint{bitpix}")


def inspect_fits(source: Path, size: int) -> tuple[MediaFacts, bool]:
    """Validate FITS structure and summarize the primary image without copying it."""
    with fits.open(source, mode="readonly", memmap=True, lazy_load_hdus=True, checksum=False, ignore_blank=True) as hdus:
        primary = hdus[0]
        header = primary.header
        naxis = int(header.get("NAXIS", 0))
        if naxis < 2:
            raise MediaDecodeError("fits_primary_image_missing")
        if naxis > 3:
            raise MediaDecodeError("unsupported_image_dimensions")
        shape = tuple(int(header.get(f"NAXIS{axis}", 0)) for axis in range(naxis, 0, -1))
        if any(value <= 0 for value in shape):
            raise MediaDecodeError("invalid_image_dimensions")
        bitpix = int(header.get("BITPIX", 0))
        if bitpix not in (8, 16, 32, 64, -32, -64):
            raise MediaDecodeError("unsupported_fits_bitpix")
        payload_bytes = math.prod(shape) * (abs(bitpix) // 8)
        info = primary.fileinfo()
        data_start = info.get("datLoc") if info else None
        data_span = info.get("datSpan") if info else None
        if not isinstance(data_start, int) or not isinstance(data_span, int) or data_span < payload_bytes or data_start + data_span > size:
            raise MediaDecodeError("invalid_fits_payload")
        width, height, channels, representation = _fits_shape(shape)

        sample = _fits_sample_type(bitpix, header.get("BZERO", 0), header.get("BSCALE", 1))
        scaled = (
            header.get("BSCALE", 1) != 1 or "BLANK" in header or (header.get("BZERO", 0) != 0 and sample == _BITPIX_SAMPLE_TYPES[bitpix])
        )
        facts = MediaFacts(
            "fits",
            size,
            width,
            height,
            channels,
            representation,
            abs(bitpix),
            sample,
            {"array_shape": list(shape)},
            nonstandard_scaling=scaled,
        )
        copy = data_start == 2880 and size == data_start + data_span == estimated_fits_size(facts)
        return facts, copy and _can_copy_primary(header, shape, bitpix, sample)


def _fits_shape(shape):
    if len(shape) == 2:
        return shape[1], shape[0], 1, "mono"
    if len(shape) == 3:
        return shape[2], shape[1], shape[0], "unknown"
    raise MediaDecodeError("unsupported_image_dimensions")


def _native_pixels(pixels: np.ndarray, *, private_fits: bool) -> np.ndarray:
    native = pixels.dtype.newbyteorder("=")
    # Only the private primary HDU read with memmap=False may be mutated.
    flags = pixels.flags
    # Astropy reshapes a private 1-D allocation and exposes its big-endian view.
    owner = pixels if flags.owndata else pixels.base
    if (
        private_fits
        and not pixels.dtype.isnative
        and flags.writeable
        and flags.c_contiguous
        and type(owner) is np.ndarray
        and owner.flags.owndata
        and owner.flags.writeable
        and owner.nbytes == pixels.nbytes
    ):
        return pixels.byteswap(inplace=True).view(native)
    return np.ascontiguousarray(pixels, dtype=native)


def read_pixels(source: Path, facts: MediaFacts) -> np.ndarray:
    source_format = facts.file_format
    if source_format == "fits":
        # fitsio builds an index of extensions even for ext=0. Only read the primary HDU.
        with fits.open(
            source,
            memmap=False,
            lazy_load_hdus=True,
            checksum=False,
            do_not_scale_image_data=True,
            ignore_blank=True,
        ) as hdus:
            pixels = hdus[0].data
    elif source_format in RAW_FORMATS:
        with rawpy.imread(str(source)) as raw:
            visible = raw.raw_image_visible
            if visible.ndim != 2:
                raise MediaDecodeError("raw_layout_unsupported")
            pixels = visible.copy()
    else:
        pixels = read_raster(source, facts)
    raw = _native_pixels(pixels, private_fits=source_format == "fits")
    return _fits_storage_samples(raw, facts.sample_type) if source_format == "fits" else raw


def convert_to_fits(source: Path, *, facts: MediaFacts, max_decoded_bytes: int) -> tuple[ConversionResult, bytes]:
    estimate = facts.estimated_decoded_bytes
    if estimate is None or estimate > max_decoded_bytes:
        raise MediaDecodeError("decoded_memory_limit")
    pixels = read_pixels(source, facts)
    w, h, c, representation = _fits_shape(pixels.shape)
    if (w, h, c) != (facts.width, facts.height, facts.channels) or pixels.dtype.name != facts.sample_type:
        raise MediaDecodeError("fits_structure_mismatch")
    if pixels.dtype.kind not in "uif" or pixels.dtype == np.float16:
        raise MediaDecodeError("sample_type_not_supported")
    with fitsio.FITS("mem://", "rw") as output:
        if pixels.dtype.kind == "f":
            # The one-shot CFITSIO writer converts +/- infinity to NaN.
            output.create_image_hdu(dims=pixels.shape, dtype=pixels.dtype)
            output[0].write(pixels)
        else:
            output.write(pixels)
        # CFITSIO generates commentary cards even when no source header is supplied.
        output[0].delete_keys(card["name"] for card in output[0].read_header().records() if card["name"] == "COMMENT")
        payload = output.read_raw()
    # One primary image, with only structural cards and FITS block padding.
    if len(payload) != estimated_fits_size(facts):
        raise MediaDecodeError("fits_structure_mismatch")

    result = MediaFacts(
        "fits",
        len(payload),
        w,
        h,
        c,
        representation,
        pixels.dtype.itemsize * 8,
        pixels.dtype.name,
        {"array_shape": list(pixels.shape)},
    )
    return ConversionResult(result, {"source_format": facts.file_format, "conversion_method": "to_fits"}), payload


def _fits_sample_type(bitpix: int, bzero: object, bscale: object) -> str:
    raw_type = _BITPIX_SAMPLE_TYPES.get(bitpix)
    if raw_type is None:
        raise MediaDecodeError("unsupported_fits_bitpix")
    if bscale == 1:
        if bitpix == 8 and bzero == -128:
            return "int8"
        if bitpix in (16, 32, 64) and bzero == 1 << (bitpix - 1):
            return f"uint{bitpix}"
    return raw_type


def _fits_storage_samples(pixels: np.ndarray, sample_type: str | None) -> np.ndarray:
    if sample_type is None or pixels.dtype.name == sample_type:
        return pixels
    if sample_type == "int8" and pixels.dtype == np.uint8:
        return np.bitwise_xor(pixels, np.uint8(1 << 7)).view(np.int8)
    shifts = {"uint16": np.int16, "uint32": np.int32, "uint64": np.int64}
    if sample_type in shifts and pixels.dtype == np.dtype(shifts[sample_type]):
        unsigned = pixels.view(np.dtype(sample_type))
        return np.bitwise_xor(unsigned, _UNSIGNED_SHIFTS[int(sample_type[4:])])
    raise MediaDecodeError("fits_structure_mismatch")


def estimated_fits_size(facts: MediaFacts) -> int | None:
    size = facts.estimated_decoded_bytes
    return None if size is None else 2880 * (1 + (size + 2879) // 2880)
