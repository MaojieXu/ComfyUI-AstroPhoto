"""Verify ordered RGB section reads, shape checks, and cancellation."""

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.nodes.stacking import sections


def _write_stacking_frames(temporary_directory_path, frame_pixel_values):
    """Write synthetic Float32 FITS frames and return their file paths.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated FITS files.
        frame_pixel_values: Frame pixel arrays converted to Float32 for FITS storage.

    Returns:
        Tuple of written frame file paths in input order.
    """
    frame_file_paths = []
    for source_frame_index, source_frame_pixels in enumerate(frame_pixel_values):
        frame_file_path = temporary_directory_path / f"{source_frame_index:02d}.fits"
        fits.writeto(
            frame_file_path,
            numpy.asarray(source_frame_pixels, dtype=numpy.float32),
            fits.Header({"EXPTIME": 30}),
        )
        frame_file_paths.append(frame_file_path)
    return tuple(frame_file_paths)


def test_integrate_reads_ordered_rgb_chunks(tmp_path, monkeypatch):
    """Read RGB frames in ordered row sections and invoke the combiner per block."""
    first_frame_pixels = numpy.arange(30, dtype=numpy.float32).reshape(3, 5, 2)
    second_frame_pixels = (first_frame_pixels + 100.0).astype(numpy.float32)
    frame_file_paths = _write_stacking_frames(
        tmp_path, [first_frame_pixels, second_frame_pixels]
    )
    observed_block_shapes = []
    checkpoint_call_count = 0

    def record_checkpoint_call():
        """Count checkpoint callbacks requested during section stacking."""
        nonlocal checkpoint_call_count
        checkpoint_call_count += 1

    def select_first_frame_block(source_frame_block):
        """Record the block shape, verify the offset, and return the first frame.

        Args:
            source_frame_block: Frame block prepared by the section integrator.
        """
        observed_block_shapes.append(source_frame_block.shape)
        assert numpy.array_equal(
            source_frame_block[1], source_frame_block[0] + 100.0
        )
        return source_frame_block[0].copy()

    monkeypatch.setattr(sections, "_SECTION_BUFFER_MAX_BYTES", 2 * 2 * 4 * 3 * 2)
    stacked_image_pixels, source_fits_header = (
        sections.calculate_fits_sequence_stack(
            frame_file_paths, record_checkpoint_call, select_first_frame_block
        )
    )

    numpy.testing.assert_array_equal(stacked_image_pixels, first_frame_pixels)
    assert observed_block_shapes == [(2, 3, 2, 2), (2, 3, 2, 2), (2, 3, 1, 2)]
    assert source_fits_header["EXPTIME"] == 30
    assert checkpoint_call_count == 6


def test_integrate_rejects_mismatched_frame_shape(tmp_path):
    """Reject a frame whose image shape differs from the first frame."""
    frame_file_paths = _write_stacking_frames(
        tmp_path,
        [
            numpy.zeros((2, 2), dtype=numpy.float32),
            numpy.zeros((3, 2), dtype=numpy.float32),
        ],
    )
    with pytest.raises(ValueError, match="Stack expected"):
        sections.calculate_fits_sequence_stack(
            frame_file_paths,
            lambda: None,
            lambda source_frame_block: source_frame_block[0].copy(),
        )


def test_integrate_propagates_checkpoint_cancellation(tmp_path):
    """Propagate cancellation raised by the second checkpoint callback."""
    frame_file_paths = _write_stacking_frames(
        tmp_path,
        [
            numpy.ones((2, 2), dtype=numpy.float32),
            numpy.full((2, 2), 2.0, dtype=numpy.float32),
        ],
    )
    checkpoint_call_count = 0

    def cancel_on_second_checkpoint():
        """Raise cancellation on the second checkpoint callback."""
        nonlocal checkpoint_call_count
        checkpoint_call_count += 1
        if checkpoint_call_count == 2:
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        sections.calculate_fits_sequence_stack(
            frame_file_paths,
            cancel_on_second_checkpoint,
            lambda source_frame_block: source_frame_block[0].copy(),
        )
    assert checkpoint_call_count == 2
