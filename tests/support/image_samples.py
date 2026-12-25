"""Small, offline binary fixtures shared by import and host tests."""

import struct
import zlib
from pathlib import Path

import numpy
import tifffile


def _encode_png_chunk(
    png_chunk_type_bytes: bytes,
    png_chunk_payload_bytes: bytes,
) -> bytes:
    """Encode one length-prefixed PNG chunk with its CRC.

    Args:
        png_chunk_type_bytes: Four-byte PNG chunk type identifier.
        png_chunk_payload_bytes: Payload bytes stored inside the chunk.
    """
    return (
        struct.pack(">I", len(png_chunk_payload_bytes))
        + png_chunk_type_bytes
        + png_chunk_payload_bytes
        + struct.pack(
            ">I",
            zlib.crc32(png_chunk_type_bytes + png_chunk_payload_bytes),
        )
    )


def write_sixteen_bit_png(
    png_output_path: Path,
    png_color_type: int,
    unsigned_pixel_values: numpy.ndarray,
    transparency_chunk_bytes: bytes | None = None,
) -> None:
    """Write a fixture RGB or grayscale 16-bit PNG image.

    Args:
        png_output_path: Destination PNG file path.
        png_color_type: PNG color type identifier.
        unsigned_pixel_values: Unsigned sixteen-bit image samples.
        transparency_chunk_bytes: Optional PNG transparency chunk payload.
    """
    image_height_pixels, image_width_pixels = unsigned_pixel_values.shape[:2]
    png_header_payload = struct.pack(
        ">IIBBBBB",
        image_width_pixels,
        image_height_pixels,
        16,
        png_color_type,
        0,
        0,
        0,
    )
    encoded_png_scanlines = b"".join(
        b"\0" + source_pixel_row.astype(">u2").tobytes()
        for source_pixel_row in unsigned_pixel_values
    )
    png_chunk_body = _encode_png_chunk(b"IHDR", png_header_payload)
    if transparency_chunk_bytes is not None:
        png_chunk_body += _encode_png_chunk(b"tRNS", transparency_chunk_bytes)
    png_output_path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + png_chunk_body
        + _encode_png_chunk(
            b"IDAT",
            zlib.compress(encoded_png_scanlines, 9),
        )
        + _encode_png_chunk(b"IEND", b"")
    )


def write_palette_alpha_tiff(
    tiff_output_path: Path,
    tiff_colormap_values: numpy.ndarray,
) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Write a palette-color TIFF with an alpha channel and return its samples.

    Args:
        tiff_output_path: Destination TIFF file path.
        tiff_colormap_values: Gradients stored in the TIFF color-map tag.
    """
    image_width_pixels = image_height_pixels = 2
    palette_index_values = numpy.array([[0, 1], [2, 3]], dtype=numpy.uint8)
    alpha_channel_values = numpy.array([[255, 128], [64, 32]], dtype=numpy.uint8)
    palette_pixel_bytes = numpy.dstack(
        (palette_index_values, alpha_channel_values)
    ).tobytes()
    ifd_byte_offset = 8
    pixel_bytes_offset = ifd_byte_offset + 2 + 12 * 12 + 4
    colormap_bytes_offset = pixel_bytes_offset + len(palette_pixel_bytes)
    ifd_entry_records = [
        (256, 4, 1, image_width_pixels),
        (257, 4, 1, image_height_pixels),
        (258, 3, 2, struct.pack("<HH", 8, 8)),
        (259, 3, 1, 1),
        (262, 3, 1, 3),
        (273, 4, 1, pixel_bytes_offset),
        (277, 3, 1, 2),
        (278, 4, 1, image_height_pixels),
        (279, 4, 1, len(palette_pixel_bytes)),
        (284, 3, 1, 1),
        (
            320,
            3 if tiff_colormap_values.itemsize == 2 else 4,
            tiff_colormap_values.size,
            colormap_bytes_offset,
        ),
        (338, 3, 1, 2),
    ]
    tiff_file_body = bytearray(
        b"II"
        + struct.pack("<HI", 42, ifd_byte_offset)
        + struct.pack("<H", len(ifd_entry_records))
    )
    for (
        entry_tag_identifier,
        entry_field_type,
        entry_value_count,
        entry_field_value,
    ) in ifd_entry_records:
        if isinstance(entry_field_value, bytes):
            encoded_entry_field = entry_field_value
        elif entry_field_type == 3 and entry_value_count == 1:
            encoded_entry_field = struct.pack("<HH", entry_field_value, 0)
        else:
            encoded_entry_field = struct.pack("<I", entry_field_value)
        tiff_file_body += (
            struct.pack(
                "<HHI",
                entry_tag_identifier,
                entry_field_type,
                entry_value_count,
            )
            + encoded_entry_field
        )
    tiff_output_path.write_bytes(
        bytes(tiff_file_body)
        + struct.pack("<I", 0)
        + palette_pixel_bytes
        + tiff_colormap_values.tobytes()
    )
    return palette_index_values, alpha_channel_values


def write_camera_raw_dng(dng_output_path: Path) -> numpy.ndarray:
    """Write a deterministic camera-raw DNG fixture and return its samples.

    Args:
        dng_output_path: Destination DNG file path.
    """
    synthetic_dng_pixels = numpy.random.default_rng(42).integers(
        0,
        16384,
        (256, 384),
        dtype=numpy.uint16,
    )
    tifffile.imwrite(
        dng_output_path,
        synthetic_dng_pixels,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "QA camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (
                50721,
                "2i",
                9,
                tuple(
                    pair_component_value
                    for diagonal_matrix_value in (1, 0, 0, 0, 1, 0, 0, 0, 1)
                    for pair_component_value in (diagonal_matrix_value, 1)
                ),
                False,
            ),
            (50778, "H", 1, 21, False),
        ],
    )
    return synthetic_dng_pixels


def write_partial_apng(apng_output_path: Path) -> None:
    """Write an RGB16 poster followed by one offset APNG frame.

    Args:
        apng_output_path: Destination APNG file path.
    """
    png_header_payload = struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0)
    compressed_poster_data = zlib.compress(b"\0" + b"\xff" * 12)
    compressed_frame_payload = zlib.compress(
        struct.pack(">BHHH", 0, 1, 257, 65535)
    )
    apng_output_path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _encode_png_chunk(b"IHDR", png_header_payload)
        + _encode_png_chunk(b"acTL", struct.pack(">II", 1, 0))
        + _encode_png_chunk(b"IDAT", compressed_poster_data)
        + _encode_png_chunk(
            b"fcTL",
            struct.pack(">IIIIIHHBB", 0, 1, 1, 1, 0, 1, 10, 0, 0),
        )
        + _encode_png_chunk(
            b"fdAT",
            struct.pack(">I", 1) + compressed_frame_payload,
        )
        + _encode_png_chunk(b"IEND", b"")
    )
