"""Single-image storage for the isolated native IMAGE demo."""

from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import numpy

from ....core.constants import IMAGE_TENSOR_LAYOUT
from .fits import read_media_pixels
from .models import MediaProbeFactsRecord, MediaProbeResult


def _build_npy_header(
    pixel_array_shape: tuple[int, ...],
    sample_dtype_value: numpy.dtype,
) -> bytes:
    """Build an NPY header for one contiguous image matrix.

    Args:
        pixel_array_shape: Matrix shape including the leading batch axis.
        sample_dtype_value: Exact NumPy sample dtype stored in the matrix.
    """
    npy_header_stream = BytesIO()
    numpy.lib.format.write_array_header_1_0(
        npy_header_stream,
        {
            "descr": sample_dtype_value.str,
            "fortran_order": False,
            "shape": pixel_array_shape,
        },
    )
    return npy_header_stream.getvalue()


def _write_npy_matrix(
    output_stream_handle: BinaryIO,
    image_pixel_matrix: numpy.ndarray,
) -> None:
    """Write one complete contiguous image matrix as an NPY payload.

    Args:
        output_stream_handle: Caller-owned binary stream for the NPY payload.
        image_pixel_matrix: Contiguous numeric image matrix to serialize.
    """
    if image_pixel_matrix.dtype.kind not in "uif" or not image_pixel_matrix.flags.c_contiguous:
        raise ValueError("Expected a contiguous numeric matrix")
    npy_header_bytes = _build_npy_header(
        image_pixel_matrix.shape,
        image_pixel_matrix.dtype,
    )
    converted_payload_bytes = memoryview(image_pixel_matrix).cast("B")
    if (
        output_stream_handle.write(npy_header_bytes) != len(npy_header_bytes)
        or output_stream_handle.write(converted_payload_bytes) != converted_payload_bytes.nbytes
    ):
        raise OSError("Incomplete matrix write")


def plan_matrix_import(
    media_probe_result: MediaProbeResult,
    *,
    is_single_image: bool,
) -> MediaProbeResult:
    """Adapt a single-image FITS probe into the native matrix demo plan.

    Args:
        media_probe_result: Probe result for the candidate media input.
        is_single_image: Whether the import contains exactly one image.

    Returns:
        Updated probe result for matrix import or an explicit blocker.
    """
    media_probe_facts = media_probe_result.media_probe_facts
    if (
        not is_single_image
        or not media_probe_facts
        or media_probe_result.source_file_format != "fits"
        or media_probe_facts.image_channel_count not in (1, 3)
        or not media_probe_facts.estimated_decoded_bytes
        or media_probe_facts.has_nonstandard_scaling
    ):
        return replace(
            media_probe_result,
            import_media_action="blocked",
            can_copy_fits=False,
            internal_file_format=None,
            probe_blocker_codes=("unsupported_format",),
            estimated_output_bytes=None,
        )
    pixel_array_shape = (
        1,
        media_probe_facts.image_height_pixels,
        media_probe_facts.image_width_pixels,
        media_probe_facts.image_channel_count,
    )
    npy_header_bytes = _build_npy_header(
        pixel_array_shape,
        numpy.dtype(media_probe_facts.sample_data_type).newbyteorder("<"),
    )
    return replace(
        media_probe_result,
        import_media_action="to_npy",
        internal_file_format="npy",
        can_copy_fits=False,
        pixel_value_representation="rgb" if media_probe_facts.image_channel_count == 3 else "mono",
        estimated_output_bytes=len(npy_header_bytes) + media_probe_facts.estimated_decoded_bytes,
    )


def write_image_matrix(
    media_input_stream: BinaryIO | Path,
    media_probe_result: MediaProbeResult,
    output_stream_handle: BinaryIO,
) -> MediaProbeFactsRecord:
    """Write one admitted image as a precision-preserving IMAGE matrix.

    Args:
        media_input_stream: Authorized path or caller-owned verified stream.
        media_probe_result: Probe result that admitted native matrix output.
        output_stream_handle: Caller-owned output stream for the NPY payload.

    Returns:
        Stored facts for the written matrix.
    """
    media_probe_facts = media_probe_result.media_probe_facts
    if not media_probe_facts or not media_probe_result.estimated_output_bytes or not media_probe_result.pixel_value_representation:
        raise ValueError("Missing matrix facts")
    source_pixel_array = read_media_pixels(media_input_stream, media_probe_facts)
    if (
        list(source_pixel_array.shape) != media_probe_facts.media_format_properties["array_shape"]
        or source_pixel_array.dtype.name != media_probe_facts.sample_data_type
    ):
        raise ValueError("FITS structure changed")
    channel_last_pixels = source_pixel_array[..., None] if source_pixel_array.ndim == 2 else source_pixel_array.transpose(1, 2, 0)
    image_pixel_matrix = numpy.ascontiguousarray(
        channel_last_pixels[None],
        dtype=source_pixel_array.dtype.newbyteorder("<"),
    )
    _write_npy_matrix(output_stream_handle, image_pixel_matrix)
    return replace(
        media_probe_facts,
        media_file_format="npy",
        media_file_size_bytes=media_probe_result.estimated_output_bytes,
        pixel_value_representation=media_probe_result.pixel_value_representation,
        media_format_properties={
            "array_shape": list(image_pixel_matrix.shape),
            "layout": IMAGE_TENSOR_LAYOUT,
        },
    )


def load_image_matrix(source_stream_handle: BinaryIO) -> numpy.ndarray:
    """Load and validate one native IMAGE matrix from a bounded stream.

    Args:
        source_stream_handle: Caller-owned stream containing one NPY matrix.
    """
    media_sample_data = numpy.load(source_stream_handle, allow_pickle=False)
    if (
        not isinstance(media_sample_data, numpy.ndarray)
        or media_sample_data.ndim != 4
        or media_sample_data.shape[0] != 1
        or media_sample_data.shape[-1] not in (1, 3)
        or not media_sample_data.size
        or media_sample_data.dtype.kind not in "uif"
        or not media_sample_data.flags.c_contiguous
        or source_stream_handle.read(1)
    ):
        raise ValueError("Invalid image matrix")
    return media_sample_data
