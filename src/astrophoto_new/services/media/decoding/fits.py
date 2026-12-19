"""FITS structure checks, conversion and pixel verification."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
from astropy.io import fits

from ....core.paths import checked_path
from ....domain.assets import PixelRepresentation
from .formats import STATIC_FORMATS, sniff_format
from .models import ConversionResult, MediaDecodeError, MediaFacts
from .raster import decoder_version, read_raster


def inspect_fits(path: Path) -> MediaFacts:
    """Validate FITS structure and summarize the primary image without copying it."""
    source = checked_path(path)
    with fits.open(source, mode="readonly", memmap=True, lazy_load_hdus=False, checksum=True) as hdus:
        try:
            hdus.verify("exception")
        except Exception as exc:
            raise MediaDecodeError("invalid_fits_structure") from exc
        primary = hdus[0]
        if isinstance(primary, fits.CompImageHDU):
            raise MediaDecodeError("compressed_image_hdu_not_supported")
        header = primary.header
        naxis = int(header.get("NAXIS", 0))
        if naxis < 2:
            raise MediaDecodeError("fits_primary_image_missing")
        shape = tuple(int(header.get(f"NAXIS{axis}", 0)) for axis in range(naxis, 0, -1))
        if not shape or any(value <= 0 for value in shape):
            raise MediaDecodeError("invalid_image_dimensions")
        bitpix = int(header.get("BITPIX", 0))
        if bitpix not in (8, 16, 32, 64, -32, -64):
            raise MediaDecodeError("unsupported_fits_bitpix")
        payload_bytes = math.prod(shape) * (abs(bitpix) // 8)
        info = hdus.fileinfo(0)
        data_start = info.get("datLoc") if info else None
        data_span = info.get("datSpan") if info else None
        if (
            not isinstance(data_start, int)
            or not isinstance(data_span, int)
            or data_span < payload_bytes
            or data_start + data_span > source.stat().st_size
        ):
            raise MediaDecodeError("invalid_fits_payload")
        width, height, channels, representation = _fits_shape(shape, header)
        cfa = _cfa_pattern(header) if representation == "cfa" else None
        bit_depth = abs(bitpix) if bitpix else None
        bzero = header.get("BZERO", 0)
        bscale = header.get("BSCALE", 1)
        sample_type = _fits_sample_type(bitpix, bzero, bscale)
        media_properties: dict[str, object] = {
            "hdu_count": len(hdus),
            "array_shape": list(shape),
            "bitpix": bitpix,
            "bscale": bscale,
            "bzero": bzero,
        }
        extra_images = [
            index
            for index, hdu in enumerate(hdus[1:], start=1)
            if isinstance(hdu, fits.CompImageHDU) or int(hdu.header.get("NAXIS", 0)) >= 2
        ]
        if extra_images:
            media_properties["additional_image_hdus"] = extra_images
        if "AP_ICC_PROFILE" in hdus:
            profile = hdus["AP_ICC_PROFILE"].data["PROFILE"][0]
            media_properties["icc_profile_sha256"] = hashlib.sha256(bytes(profile)).hexdigest()
            media_properties["icc_profile_preserved"] = True
        return MediaFacts(
            file_format="fits",
            size_bytes=source.stat().st_size,
            width=width,
            height=height,
            channels=channels,
            pixel_representation=representation,
            cfa_pattern=cfa,
            bit_depth=bit_depth,
            sample_type=sample_type,
            media_properties=media_properties,
        )


def convert_to_fits(source: Path, destination: Path, *, max_decoded_bytes: int | None = None) -> ConversionResult:
    """Convert one supported single-image input and verify the written pixel array."""
    src = checked_path(source)
    dst = checked_path(destination)
    source_format = sniff_format(src)
    if source_format == "fits":
        raise MediaDecodeError("fits_copy_does_not_need_conversion")
    if source_format not in STATIC_FORMATS:
        raise MediaDecodeError("decoder_not_installed")

    array, facts, decoder, icc_profile = read_raster(src, source_format, max_decoded_bytes=max_decoded_bytes)
    hdu = fits.PrimaryHDU(data=array)
    hdu.header["APORIG"] = source_format
    hdu.header["APPIX"] = facts.pixel_representation
    if facts.cfa_pattern:
        hdu.header["BAYERPAT"] = facts.cfa_pattern
    if facts.width is not None:
        hdu.header["APWIDTH"] = facts.width
    if facts.height is not None:
        hdu.header["APHEIGHT"] = facts.height
    if facts.bit_depth is not None:
        hdu.header["APBITDEP"] = facts.bit_depth
    hdus = [hdu]
    if icc_profile:
        profile_column = fits.Column(name="PROFILE", format=f"{len(icc_profile)}B", array=[np.frombuffer(icc_profile, dtype=np.uint8)])
        hdus.append(fits.BinTableHDU.from_columns([profile_column], name="AP_ICC_PROFILE"))
    fits.HDUList(hdus).writeto(dst, overwrite=False, checksum=True, output_verify="exception")

    result = inspect_fits(dst)
    with fits.open(dst, mode="readonly", memmap=False, checksum=True) as output:
        if output[0].data is None or not np.array_equal(array, output[0].data, equal_nan=True):
            raise MediaDecodeError("fits_roundtrip_mismatch")
        if icc_profile:
            stored_profile = bytes(output["AP_ICC_PROFILE"].data["PROFILE"][0])
            if stored_profile != icc_profile:
                raise MediaDecodeError("icc_profile_roundtrip_mismatch")
    if (result.width, result.height, result.channels, result.pixel_representation) != (
        facts.width,
        facts.height,
        facts.channels,
        facts.pixel_representation,
    ):
        raise MediaDecodeError("fits_structure_mismatch")
    return ConversionResult(
        result,
        {
            "source_format": source_format,
            "conversion_method": "to_fits",
            "decoder_name": decoder,
            "decoder_version": decoder_version(decoder),
            "source_bit_depth": facts.bit_depth,
            "source_sample_type": facts.sample_type,
            "pixel_values_verified": True,
            "icc_profile_preserved": bool(icc_profile),
            "processing_evidence": ["decoded_pixel_array_preserved"],
            "media_properties": facts.media_properties,
        },
    )


def _fits_shape(shape: tuple[int, ...], header) -> tuple[int | None, int | None, int | None, PixelRepresentation]:
    if len(shape) == 2:
        pattern = _cfa_pattern(header)
        declared = header.get("APPIX")
        representation: PixelRepresentation = "cfa" if pattern else declared if declared in ("mono", "other") else "unknown"
        return shape[1], shape[0], 1, representation
    if len(shape) == 3 and shape[0] in (2, 3, 4):
        channels = shape[0]
        declared = header.get("APPIX")
        if declared == "rgb" and channels == 3:
            return shape[2], shape[1], channels, "rgb"
        if declared == "other":
            return shape[2], shape[1], channels, "other"
        return shape[2], shape[1], None, "unknown"
    return None, None, None, "other"


def _fits_sample_type(bitpix: int, bzero: object, bscale: object) -> str:
    if bitpix == 8:
        sample_type = "uint8"
    elif bitpix in (16, 32, 64):
        sample_type = f"uint{bitpix}" if bscale == 1 and bzero == 1 << (bitpix - 1) else f"int{bitpix}"
    elif bitpix in (-32, -64):
        sample_type = f"float{abs(bitpix)}"
    else:
        raise MediaDecodeError("unsupported_fits_bitpix")
    if bscale != 1 or (bzero not in (0, 1 << (bitpix - 1) if bitpix > 8 else 0)):
        return f"{sample_type}_scaled"
    return sample_type


def _cfa_pattern(header) -> str | None:
    value = header.get("BAYERPAT")
    if isinstance(value, str) and value.upper() in {"RGGB", "BGGR", "GRBG", "GBRG", "X-TRANS", "XTRANS"}:
        return "X-Trans" if value.upper() in {"X-TRANS", "XTRANS"} else value.upper()
    return None


def estimated_fits_size(facts: MediaFacts) -> int | None:
    if facts.width is None or facts.height is None or facts.bit_depth is None or facts.channels is None or facts.sample_type is None:
        return None
    sample_type = facts.sample_type.removesuffix("_scaled")
    try:
        sample_bytes = np.dtype(sample_type).itemsize
    except TypeError:
        return None
    return facts.width * facts.height * facts.channels * max(sample_bytes, (facts.bit_depth + 7) // 8) + 2880
