"""Read managed FITS images and write generated float32 results."""

from collections.abc import Iterable
from pathlib import Path

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import NodeExecutionContext, NodeInputPort, RectangleGeometryValue

type Float32ImageArray = NDArray[numpy.float32]
type FitsImageHduAlias = fits.PrimaryHDU | fits.ImageHDU | fits.CompImageHDU


def select_supported_image_hdu(opened_fits_hdus: Iterable[object]) -> FitsImageHduAlias:
    """Select the first supported non-empty FITS image HDU.

    Args:
        opened_fits_hdus: Opened FITS HDU sequence to inspect.

    Returns:
        First mono or RGB image HDU.
    """
    for opened_image_hdu in opened_fits_hdus:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def translate_display_rectangle(
    display_rectangle_bounds: RectangleGeometryValue | None,
    image_height_pixels: int,
    fits_header_values: Header,
) -> RectangleGeometryValue | None:
    """Translate a displayed selection into FITS storage row coordinates.

    Args:
        display_rectangle_bounds: Displayed rectangle or None.
        image_height_pixels: Image height in pixels.
        fits_header_values: FITS header carrying the optional ROWORDER card.

    Returns:
        Rectangle in storage row coordinates.
    """
    if display_rectangle_bounds is None or str(fits_header_values.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return display_rectangle_bounds
    (
        horizontal_start_pixels,
        vertical_start_pixels,
        rectangle_width_pixels,
        rectangle_height_pixels,
    ) = display_rectangle_bounds
    return (
        horizontal_start_pixels,
        image_height_pixels - vertical_start_pixels - rectangle_height_pixels,
        rectangle_width_pixels,
        rectangle_height_pixels,
    )


def has_rgb_planes(source_image_pixels: Float32ImageArray) -> bool:
    """Return whether a working image has exactly three channel-first planes."""
    return source_image_pixels.ndim == 3 and source_image_pixels.shape[0] == 3


def validate_finite_pixels(pixel_sample_values: Float32ImageArray) -> None:
    """Reject image samples that contain non-finite values.

    Args:
        pixel_sample_values: Float32 image samples to validate.

    Raises:
        ValueError: The image contains NaN or infinite sample values.
    """
    if not numpy.isfinite(pixel_sample_values).all():
        raise ValueError("This operation requires finite pixels. Crop invalid borders or correct the source first.")


def validate_debayered_header(fits_header_values: Header) -> None:
    """Reject a Bayer mosaic before color operations require reconstructed pixels.

    Args:
        fits_header_values: FITS header inspected for the Bayer pattern card.

    Raises:
        ValueError: The header identifies an undebayered Bayer mosaic.
    """
    if str(fits_header_values.get("BAYERPAT", "")).strip():
        raise ValueError("Process the Bayer mosaic with Debayer first.")


def load_non_mosaic_image(
    node_execution_context: NodeExecutionContext, source_image_port: NodeInputPort[Path]
) -> tuple[Float32ImageArray, Header]:
    """Load a working image for a node that rejects unprocessed Bayer mosaics.

    Args:
        node_execution_context: Execution with the active Basic Nodes environment.
        source_image_port: Required image input to read.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[source_image_port]
    )
    validate_debayered_header(source_fits_header)
    return source_image_pixels, source_fits_header


def load_spatial_filter_input(
    node_execution_context: NodeExecutionContext, source_image_port: NodeInputPort[Path]
) -> tuple[Float32ImageArray, Header]:
    """Reject mosaics and non-finite samples before a filter mixes nearby pixels.

    Args:
        node_execution_context: Execution with the active Basic Nodes environment.
        source_image_port: Required working image for the spatial filter.
    """
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, source_image_port)
    validate_finite_pixels(source_image_pixels)
    return source_image_pixels, source_fits_header


class BasicNodesEnvironment:
    """Load working FITS images and publish generated float32 results."""

    def load_working_image(self, source_image_path: Path) -> tuple[Float32ImageArray, Header]:
        """Load the first supported image as float32, with FITS scaling applied by Astropy.

        Args:
            source_image_path: Working FITS image path to read.

        Returns:
            Float32 image samples and an independent copy of their FITS header.
        """
        with fits.open(source_image_path, memmap=False) as opened_fits_hdus:
            selected_image_hdu = select_supported_image_hdu(opened_fits_hdus)
            return (
                numpy.asarray(selected_image_hdu.data, dtype=numpy.float32),
                selected_image_hdu.header.copy(),
            )

    def create_grid_header(
        self,
        source_fits_header: Header,
        *,
        reference_fits_header: Header | None = None,
    ) -> Header:
        """Keep acquisition facts on a new grid without claiming the original spatial calibration.

        Args:
            source_fits_header: Header supplying acquisition metadata.
            reference_fits_header: Optional header whose row order governs the output grid.

        Returns:
            New header containing retained acquisition cards and the effective row order.
        """
        generated_grid_header = Header()
        for header_keyword_name in ("EXPTIME", "EXPOSURE", "DATE-OBS", "FILTER", "GAIN", "BUNIT", "INSTRUME", "OBJECT", "CTYPE3"):
            if header_keyword_name in source_fits_header:
                generated_grid_header[header_keyword_name] = source_fits_header[header_keyword_name]
        row_order_source_header = reference_fits_header if reference_fits_header is not None else source_fits_header
        if "ROWORDER" in row_order_source_header:
            generated_grid_header["ROWORDER"] = row_order_source_header["ROWORDER"]
        return generated_grid_header

    def save_float32_result(
        self,
        result_image_pixels: Float32ImageArray,
        fits_header_values: Header,
        destination_file_path: Path,
    ) -> None:
        """Write generated float32 image samples as an unscaled FITS result.

        Args:
            result_image_pixels: Float32 samples produced by the node algorithm.
            fits_header_values: Header sanitized in place before writing the result.
            destination_file_path: Destination FITS path for the generated result.
        """
        for header_keyword_name in ("CHECKSUM", "DATASUM", "BSCALE", "BZERO", "BLANK"):
            fits_header_values.remove(header_keyword_name, ignore_missing=True)
        fits.writeto(
            destination_file_path,
            numpy.asarray(result_image_pixels, dtype=numpy.float32),
            header=fits_header_values,
        )
