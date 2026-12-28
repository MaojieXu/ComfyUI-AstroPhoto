"""Exchange monochrome NPY sources and one interleaved Float32 result."""

import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from pathlib import Path

import numpy

RGB_CHANNEL_COUNT = 3
PIXEL_BLOCK_ROWS = 128
EXCHANGE_PIXEL_DTYPE = numpy.dtype("<f4")


def _describe_channel_source(
    channel_input_path: Path,
    channel_port_identifier: str,
    frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
    input_resource_stack: ExitStack,
    exchange_directory_path: Path,
) -> tuple[int, int, dict[str, object]]:
    """Borrow compatible matrices directly and normalize other SDK formats one at a time.

    Args:
        channel_input_path: Leased source file or library view.
        channel_port_identifier: Port shown in a geometry error.
        frame_scope_callback: Borrow converted pixels for one temporary write.
        input_resource_stack: Owner of any temporary converted sources.
        exchange_directory_path: Node-owned stage containing temporary normalized channels.

    Returns:
        Height, width and the pixel location consumed by PJSR.
    """
    if channel_input_path.suffix.lower() == ".npy":
        with channel_input_path.open("rb") as source_header_stream:
            if numpy.lib.format.read_magic(source_header_stream) == (1, 0):
                source_pixel_shape, is_fortran_ordered, source_pixel_dtype = numpy.lib.format.read_array_header_1_0(source_header_stream)
                if len(source_pixel_shape) != 3 or source_pixel_shape[2] != 1:
                    raise ValueError(f"Expected a monochrome image for {channel_port_identifier}")
                if source_pixel_dtype == EXCHANGE_PIXEL_DTYPE and not is_fortran_ordered:
                    return (
                        source_pixel_shape[0],
                        source_pixel_shape[1],
                        {"path": channel_input_path.as_posix(), "offset": source_header_stream.tell()},
                    )

    with frame_scope_callback(channel_input_path) as converted_image_pixels:
        if converted_image_pixels.ndim != 3 or converted_image_pixels.shape[2] != 1:
            raise ValueError(f"Expected a monochrome image for {channel_port_identifier}")
        image_height_pixels, image_width_pixels, _ = converted_image_pixels.shape
        converted_input_path = Path(input_resource_stack.enter_context(
            tempfile.TemporaryDirectory(prefix="exchange-", dir=exchange_directory_path)
        )) / "input.npy"
        with converted_input_path.open("xb") as converted_image_stream:
            numpy.lib.format.write_array_header_1_0(
                converted_image_stream, {"descr": EXCHANGE_PIXEL_DTYPE.str, "fortran_order": False, "shape": converted_image_pixels.shape}
            )
            input_offset_bytes = converted_image_stream.tell()
            for first_row_index in range(0, image_height_pixels, PIXEL_BLOCK_ROWS):
                numpy.ascontiguousarray(
                    converted_image_pixels[first_row_index:first_row_index + PIXEL_BLOCK_ROWS], dtype=EXCHANGE_PIXEL_DTYPE
                ).tofile(converted_image_stream)
    return (
        image_height_pixels,
        image_width_pixels,
        {
            "path": converted_input_path.as_posix(),
            "offset": input_offset_bytes,
        },
    )


@contextmanager
def prepare_rgb_exchange(
    frame_paths_by_port: dict[str, Path],
    output_image_path: Path,
    frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
    operation_cancellation_callback: Callable[[], None],
) -> Iterator[dict[str, object]]:
    """Reserve a fresh stage file and verify full output before the SDK can publish it.

    Args:
        frame_paths_by_port: Connected monochrome images from the SDK.
        output_image_path: Exclusive destination in the current stage.
        frame_scope_callback: Borrow pixels for non-native source layouts.
        operation_cancellation_callback: Checkpoint between input conversions.

    Yields:
        The channel descriptors and output layout for one request.

    Raises:
        ValueError: Input sizes differ or the output was not completely written.
    """
    with ExitStack() as input_resource_stack:
        sources_by_port = {}
        expected_input_dimensions = None
        for channel_port_identifier, channel_input_path in frame_paths_by_port.items():
            operation_cancellation_callback()
            image_height_pixels, image_width_pixels, channel_source_location = _describe_channel_source(
                channel_input_path, channel_port_identifier, frame_scope_callback, input_resource_stack, output_image_path.parent
            )
            if expected_input_dimensions is not None and expected_input_dimensions != (image_height_pixels, image_width_pixels):
                raise ValueError(f"Image dimensions differ for {channel_port_identifier}")
            expected_input_dimensions = (image_height_pixels, image_width_pixels)
            sources_by_port[channel_port_identifier] = channel_source_location

        if expected_input_dimensions is None:
            raise ValueError("PixInsight requires at least one connected monochrome channel")
        output_pixel_shape = (*expected_input_dimensions, RGB_CHANNEL_COUNT)
        with output_image_path.open("xb") as output_header_stream:
            numpy.lib.format.write_array_header_1_0(
                output_header_stream, {"descr": EXCHANGE_PIXEL_DTYPE.str, "fortran_order": False, "shape": output_pixel_shape}
            )
            output_offset_bytes = output_header_stream.tell()

        yield {
            "sources": sources_by_port,
            "width": output_pixel_shape[1],
            "height": output_pixel_shape[0],
            "rows": PIXEL_BLOCK_ROWS,
            "output": {"path": output_image_path.as_posix(), "offset": output_offset_bytes},
        }
        expected_output_bytes = (
            output_offset_bytes + output_pixel_shape[0] * output_pixel_shape[1] * RGB_CHANNEL_COUNT * EXCHANGE_PIXEL_DTYPE.itemsize
        )
        with output_image_path.open("r+b") as output_image_stream:
            if os.fstat(output_image_stream.fileno()).st_size != expected_output_bytes:
                raise ValueError("Incomplete PixInsight RGB image")
            os.fsync(output_image_stream.fileno())
