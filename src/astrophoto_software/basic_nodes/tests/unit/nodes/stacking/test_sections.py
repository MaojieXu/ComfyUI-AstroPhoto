"""Verify ordered RGB section reads, shape checks, and cancellation."""

from unittest.mock import Mock

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.stacking import sections


def test_integrate_reads_ordered_rgb_chunks(stacking_frame_writer, monkeypatch):
    """Read RGB frames in ordered row sections and invoke the combiner per block."""
    first_frame_pixels = numpy.arange(30, dtype=numpy.float32).reshape(3, 5, 2)
    second_frame_pixels = first_frame_pixels + 100.0
    frame_file_paths = stacking_frame_writer([first_frame_pixels, second_frame_pixels])
    observed_block_shapes = []
    checkpoint_progress_mock = Mock()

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

    monkeypatch.setattr(sections, "_SECTION_BUFFER_MAX_BYTES", len(frame_file_paths) * first_frame_pixels[:, :2].nbytes)
    stacked_image_pixels, source_fits_header = (
        sections.calculate_fits_sequence_stack(
            frame_file_paths, checkpoint_progress_mock, select_first_frame_block
        )
    )

    numpy.testing.assert_array_equal(stacked_image_pixels, first_frame_pixels)
    assert observed_block_shapes == [(2, 3, 2, 2), (2, 3, 2, 2), (2, 3, 1, 2)]
    assert source_fits_header["EXPTIME"] == 30
    assert checkpoint_progress_mock.call_count == 6


def test_stack_rejects_empty_sequence_before_callbacks():
    """An empty sequence cannot supply a reference grid or trigger a read."""
    checkpoint_progress_mock = Mock()
    combine_pixels_mock = Mock()
    with pytest.raises(ValueError, match="no FITS frames"):
        sections.calculate_fits_sequence_stack((), checkpoint_progress_mock, combine_pixels_mock)
    checkpoint_progress_mock.assert_not_called()
    combine_pixels_mock.assert_not_called()


def test_stack_reads_one_row_when_the_row_exceeds_the_buffer_budget(stacking_frame_writer, monkeypatch):
    """A complete frame row is the minimum unit even for a one-byte budget."""
    source_image_pixels = numpy.arange(6, dtype=numpy.float32).reshape(2, 3)
    frame_file_paths = stacking_frame_writer([source_image_pixels])
    monkeypatch.setattr(sections, "_SECTION_BUFFER_MAX_BYTES", 1)
    checkpoint_progress_mock = Mock()
    stacked_image_pixels, _ = sections.calculate_fits_sequence_stack(
        frame_file_paths, checkpoint_progress_mock, lambda source_frame_block: source_frame_block[0]
    )
    numpy.testing.assert_array_equal(stacked_image_pixels, source_image_pixels)
    assert checkpoint_progress_mock.call_count == 2


def test_integrate_rejects_mismatched_frame_shape(stacking_frame_writer):
    """Reject a frame whose image shape differs from the first frame."""
    frame_file_paths = stacking_frame_writer(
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


def test_integrate_propagates_checkpoint_cancellation(stacking_frame_writer):
    """Propagate cancellation raised by the second checkpoint callback."""
    frame_file_paths = stacking_frame_writer(
        [
            numpy.ones((2, 2), dtype=numpy.float32),
            numpy.full((2, 2), 2.0, dtype=numpy.float32),
        ],
    )
    checkpoint_progress_mock = Mock(side_effect=[None, RuntimeError("cancelled")])

    with pytest.raises(RuntimeError, match="cancelled"):
        sections.calculate_fits_sequence_stack(
            frame_file_paths,
            checkpoint_progress_mock,
            lambda source_frame_block: source_frame_block[0].copy(),
        )
    assert checkpoint_progress_mock.call_count == 2
