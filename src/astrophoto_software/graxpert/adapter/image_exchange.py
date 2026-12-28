"""Stage native GraXpert FITS files in the assigned cache workspace."""

from collections.abc import Callable
from pathlib import Path

import numpy
from astropy.io import fits

from astrophoto.nodes.exchange import open_resource_allocation, record_exchange_file


def write_exchange_input(input_file_path: Path, input_image_pixels: numpy.ndarray) -> tuple[int, ...]:
    """Write normalized HWC pixels as contiguous big-endian FITS strips.

    Args:
        input_file_path: Private FITS destination.
        input_image_pixels: Borrowed SDK frame.
    """
    if (
        input_image_pixels.ndim != 3
        or input_image_pixels.shape[-1] not in (1, 3)
        or input_image_pixels.dtype != numpy.float32
        or not input_image_pixels.size
    ):
        raise ValueError("GraXpert requires grayscale or RGB Float32 pixels")
    image_height_pixels, image_width_pixels, image_channel_count = input_image_pixels.shape
    input_image_header = fits.Header()
    input_image_header["SIMPLE"] = True
    input_image_header["BITPIX"] = -32
    input_image_header["NAXIS"] = 2 if image_channel_count == 1 else 3
    input_image_header["NAXIS1"] = image_width_pixels
    input_image_header["NAXIS2"] = image_height_pixels
    if image_channel_count == 3:
        input_image_header["NAXIS3"] = image_channel_count
    input_image_header["ROWORDER"] = "TOP-DOWN"
    strip_height_pixels = min(image_height_pixels, 128)
    with input_file_path.open("xb") as input_file_stream, open_resource_allocation("memory", strip_height_pixels * image_width_pixels * 5):
        input_file_stream.write(input_image_header.tostring().encode("ascii"))
        for image_channel_pixels in numpy.moveaxis(input_image_pixels, -1, 0):
            for strip_row_offset in range(0, image_height_pixels, strip_height_pixels):
                image_strip_pixels = image_channel_pixels[strip_row_offset : strip_row_offset + strip_height_pixels]
                if not (image_strip_pixels.min() >= 0 and image_strip_pixels.max() <= 1):
                    raise ValueError("GraXpert requires finite pixels in [0, 1]")
                input_file_stream.write(numpy.ascontiguousarray(image_strip_pixels, dtype=">f4"))
        input_file_stream.write(bytes(-input_file_stream.tell() % 2880))
    record_exchange_file(input_file_path, input_file_path.stat().st_size)
    return input_image_pixels.shape


def publish_exchange_output(
    output_file_path: Path,
    destination_image_path: Path,
    expected_image_shape: tuple[int, ...],
    frame_writer_callback: Callable[[Path, numpy.ndarray], None],
) -> None:
    """Validate an output and write it into the unpublished frame stage.

    Args:
        output_file_path: Expected private result.
        destination_image_path: SDK staging path.
        expected_image_shape: Exact HWC dimensions of the input.
        frame_writer_callback: Existing SDK cache writer.
    """
    if output_file_path.is_symlink() or not output_file_path.is_file():
        raise ValueError("GraXpert did not produce the requested image")
    record_exchange_file(output_file_path, output_file_path.stat().st_size)
    with fits.open(output_file_path, memmap=True) as output_image_hdus:
        output_image_header = output_image_hdus[0].header
        if (
            output_image_header["BITPIX"] != -32
            or output_image_header.get("ROWORDER", "TOP-DOWN") != "TOP-DOWN"
            or output_image_header.get("BSCALE", 1) != 1
            or output_image_header.get("BZERO", 0) != 0
        ):
            raise ValueError("Unexpected GraXpert FITS encoding")
        output_image_pixels = output_image_hdus[0].data
        if output_image_pixels is None or output_image_pixels.ndim not in (2, 3):
            raise ValueError("Invalid GraXpert output")
        channel_last_pixels = (
            output_image_pixels[:, :, None] if output_image_pixels.ndim == 2 else numpy.moveaxis(output_image_pixels, 0, -1)
        )
        if channel_last_pixels.shape != expected_image_shape:
            raise ValueError("GraXpert changed image geometry")
        if not numpy.isfinite(channel_last_pixels.min()) or not numpy.isfinite(channel_last_pixels.max()):
            raise ValueError("Invalid GraXpert pixels")
        with open_resource_allocation("memory", channel_last_pixels.nbytes):
            frame_writer_callback(destination_image_path, numpy.ascontiguousarray(channel_last_pixels, dtype=numpy.float32))
