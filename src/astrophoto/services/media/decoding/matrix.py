"""Single-image storage for the isolated native IMAGE demo."""

from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import numpy as np

from ....core.constants import IMAGE_TENSOR_LAYOUT
from .fits import read_pixels
from .models import MediaFacts, ProbeResult


def _header(shape: tuple[int, ...], dtype: np.dtype) -> bytes:
    header = BytesIO()
    np.lib.format.write_array_header_1_0(header, {"descr": dtype.str, "fortran_order": False, "shape": shape})
    return header.getvalue()


def _write_npy(output: BinaryIO, matrix: np.ndarray) -> None:
    if matrix.dtype.kind not in "uif" or not matrix.flags.c_contiguous:
        raise ValueError("Expected a contiguous numeric matrix")
    header = _header(matrix.shape, matrix.dtype)
    payload = memoryview(matrix).cast("B")
    if output.write(header) != len(header) or output.write(payload) != payload.nbytes:
        raise OSError("Incomplete matrix write")


def matrix_probe(probe: ProbeResult, *, single: bool) -> ProbeResult:
    facts = probe.facts
    if (
        not single
        or not facts
        or probe.source_format != "fits"
        or facts.channels not in (1, 3)
        or not facts.estimated_decoded_bytes
        or facts.nonstandard_scaling
    ):
        return replace(
            probe,
            action="blocked",
            can_copy_fits=False,
            internal_format=None,
            blockers=("unsupported_format",),
            estimated_output_bytes=None,
        )
    shape = (1, facts.height, facts.width, facts.channels)
    header = _header(shape, np.dtype(facts.sample_type).newbyteorder("<"))
    return replace(
        probe,
        action="to_npy",
        internal_format="npy",
        can_copy_fits=False,
        pixel_representation="rgb" if facts.channels == 3 else "mono",
        estimated_output_bytes=len(header) + facts.estimated_decoded_bytes,
    )


def write_matrix(source: Path, probe: ProbeResult, output: BinaryIO) -> MediaFacts:
    """Preserve the source precision when writing a batch of one in IMAGE axis order."""
    facts = probe.facts
    if not facts or not probe.estimated_output_bytes or not probe.pixel_representation:
        raise ValueError("Missing matrix facts")
    raw = read_pixels(source, facts)
    if list(raw.shape) != facts.media_properties["array_shape"] or raw.dtype.name != facts.sample_type:
        raise ValueError("FITS structure changed")
    hwc = raw[..., None] if raw.ndim == 2 else raw.transpose(1, 2, 0)
    matrix = np.ascontiguousarray(hwc[None], dtype=raw.dtype.newbyteorder("<"))
    _write_npy(output, matrix)
    return replace(
        facts,
        file_format="npy",
        size_bytes=probe.estimated_output_bytes,
        pixel_representation=probe.pixel_representation,
        media_properties={"array_shape": list(matrix.shape), "layout": IMAGE_TENSOR_LAYOUT},
    )


def load_matrix(stream: BinaryIO) -> np.ndarray:
    data = np.load(stream, allow_pickle=False)
    if (
        not isinstance(data, np.ndarray)
        or data.ndim != 4
        or data.shape[0] != 1
        or data.shape[-1] not in (1, 3)
        or not data.size
        or data.dtype.kind not in "uif"
        or not data.flags.c_contiguous
        or stream.read(1)
    ):
        raise ValueError("Invalid image matrix")
    return data
