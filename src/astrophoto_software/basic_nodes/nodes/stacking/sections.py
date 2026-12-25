"""Read and integrate FITS sequences in bounded row sections."""

from collections.abc import Callable
from pathlib import Path

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header

from ...environment import Float32ImageArray, select_primary_image_hdu

_SECTION_BUFFER_MAX_BYTES = 32 << 20


def calculate_fits_sequence_stack(
    source_frame_paths: tuple[Path, ...],
    checkpoint_progress_callback: Callable[[], None],
    combine_pixels_callback: Callable[[numpy.ndarray], Float32ImageArray],
) -> tuple[Float32ImageArray, Header]:
    """Combine matching FITS frames in memory-bounded row sections.

    Args:
        source_frame_paths: Ordered FITS frame paths to stack.
        checkpoint_progress_callback: Callable invoked before reading each frame.
        combine_pixels_callback: Callable combining one shape-compatible frame block.

    Returns:
        Stacked Float32 image samples and a copy of the first frame header.

    Raises:
        ValueError: No frames are supplied or a frame shape differs from the first frame.
    """
    if not source_frame_paths:
        raise ValueError("Stack found no FITS frames")

    with fits.open(source_frame_paths[0], memmap=False) as opened_fits_hdus:
        primary_image_hdu = select_primary_image_hdu(opened_fits_hdus)
        image_array_shape = primary_image_hdu.shape
        source_fits_header = primary_image_hdu.header.copy()

    stacked_image_pixels = numpy.empty(image_array_shape, dtype=numpy.float32)
    image_height_pixels, image_width_pixels = image_array_shape[-2:]
    image_plane_count = (
        int(numpy.prod(image_array_shape[:-2])) if len(image_array_shape) > 2 else 1
    )
    section_row_count = max(
        1,
        _SECTION_BUFFER_MAX_BYTES
        // (
            len(source_frame_paths)
            * image_width_pixels
            * 4
            * image_plane_count
        ),
    )

    for section_start_row in range(
        0, image_height_pixels, section_row_count
    ):
        section_stop_row = min(
            section_start_row + section_row_count, image_height_pixels
        )
        section_frame_block = numpy.empty(
            (
                len(source_frame_paths),
                *image_array_shape[:-2],
                section_stop_row - section_start_row,
                image_width_pixels,
            ),
            dtype=numpy.float32,
        )
        for source_frame_index, source_frame_path in enumerate(
            source_frame_paths
        ):
            checkpoint_progress_callback()
            with fits.open(source_frame_path, memmap=False) as opened_fits_hdus:
                frame_image_hdu = select_primary_image_hdu(opened_fits_hdus)
                if frame_image_hdu.shape != image_array_shape:
                    raise ValueError(
                        f"Stack expected {image_array_shape}, got {frame_image_hdu.shape} "
                        f"in {source_frame_path.name}"
                    )
                section_frame_block[source_frame_index] = frame_image_hdu.section[
                    ..., section_start_row:section_stop_row, :
                ]
        combined_section_pixels = combine_pixels_callback(section_frame_block)
        stacked_image_pixels[
            ..., section_start_row:section_stop_row, :
        ] = combined_section_pixels

    return stacked_image_pixels, source_fits_header
