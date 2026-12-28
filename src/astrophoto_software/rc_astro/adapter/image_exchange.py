"""Exchange top-down floating point images with RC Astro only."""

from collections.abc import Callable
from pathlib import Path

import numpy
from astropy.io import fits

from astrophoto.nodes.exchange import open_resource_allocation, record_exchange_file


def write_exchange_input(input_file_path: Path, input_image_pixels: numpy.ndarray) -> tuple[int, ...]:
    """Stage an unscaled primary image without mutating borrowed pixels.

    Args:
        input_file_path: New file in the request workspace.
        input_image_pixels: Borrowed Float32 HWC matrix.
    """
    if (
        input_image_pixels.ndim != 3
        or input_image_pixels.shape[-1] not in (1, 3)
        or input_image_pixels.dtype != numpy.float32
        or not input_image_pixels.size
    ):
        raise ValueError("RC Astro requires grayscale or RGB Float32 pixels")
    input_image_header = fits.Header()
    input_image_header["ROWORDER"] = "TOP-DOWN"
    planar_image_pixels = input_image_pixels[:, :, 0] if input_image_pixels.shape[-1] == 1 else numpy.moveaxis(input_image_pixels, -1, 0)
    with open_resource_allocation("memory", input_image_pixels.nbytes):
        fits.writeto(input_file_path, numpy.array(planar_image_pixels, dtype=">f4", order="C", copy=True), input_image_header)
    record_exchange_file(input_file_path, input_file_path.stat().st_size)
    return input_image_pixels.shape


def publish_exchange_output(
    output_file_path: Path,
    destination_image_path: Path,
    expected_image_shape: tuple[int, ...],
    frame_writer_callback: Callable[[Path, numpy.ndarray], None],
) -> None:
    """Validate a primary image and pass owned native-endian pixels to SDK staging.

    Args:
        output_file_path: Confirmed private CLI output.
        destination_image_path: Unpublished SDK destination.
        expected_image_shape: Input HWC dimensions.
        frame_writer_callback: SDK stage or preview writer.
    """
    if output_file_path.is_symlink() or not output_file_path.is_file():
        raise ValueError("Missing RC Astro output")
    record_exchange_file(output_file_path, output_file_path.stat().st_size)
    with fits.open(output_file_path, memmap=True) as output_image_hdus:
        output_image_header = output_image_hdus[0].header
        row_order_name = output_image_header.get("ROWORDER")
        if row_order_name not in ("TOP-DOWN", "BOTTOM-UP") or output_image_header["BITPIX"] != -32:
            raise ValueError("Invalid RC Astro pixel encoding")
        output_image_pixels = output_image_hdus[0].data
        if output_image_pixels is None or output_image_pixels.ndim not in (2, 3):
            raise ValueError("Invalid RC Astro dimensions")
        channel_last_pixels = (
            output_image_pixels[:, :, None] if output_image_pixels.ndim == 2 else numpy.moveaxis(output_image_pixels, 0, -1)
        )
        if channel_last_pixels.shape != expected_image_shape:
            raise ValueError("RC Astro changed image geometry")
        if row_order_name == "BOTTOM-UP":
            channel_last_pixels = channel_last_pixels[::-1]
        with open_resource_allocation("memory", channel_last_pixels.nbytes):
            frame_writer_callback(destination_image_path, numpy.array(channel_last_pixels, dtype=numpy.float32, order="C", copy=True))
