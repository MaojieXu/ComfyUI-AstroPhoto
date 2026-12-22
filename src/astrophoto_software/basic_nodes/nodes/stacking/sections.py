"""Read and integrate FITS sequences in bounded row sections."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits  # type: ignore[import-untyped]
from astropy.io.fits.header import Header  # type: ignore[import-untyped]

from astrophoto.node_sdk.fits import first_image

from ...environment import Pixels

open_fits: Callable[..., Any] = fits.open
_SECTION_BYTES = 32 << 20


def integrate(
    frames: tuple[Path, ...],
    checkpoint: Callable[[], None],
    combine: Callable[[np.ndarray], Pixels],
) -> tuple[Pixels, Header]:
    """Combine matching FITS frames in bounded row sections."""
    if not frames:
        raise ValueError("Stack found no FITS frames")

    with open_fits(frames[0], memmap=False) as hdus:
        first = first_image(hdus)
        shape = first.shape
        header = first.header.copy()

    output = np.empty(shape, dtype=np.float32)
    height, width = shape[-2:]
    planes = int(np.prod(shape[:-2])) if len(shape) > 2 else 1
    rows = max(1, _SECTION_BYTES // (len(frames) * width * 4 * planes))

    for start in range(0, height, rows):
        stop = min(start + rows, height)
        block = np.empty((len(frames), *shape[:-2], stop - start, width), dtype=np.float32)
        for index, frame in enumerate(frames):
            checkpoint()
            with open_fits(frame, memmap=False) as hdus:
                hdu = first_image(hdus)
                if hdu.shape != shape:
                    raise ValueError(f"Stack expected {shape}, got {hdu.shape} in {frame.name}")
                block[index] = hdu.section[..., start:stop, :]
        result = combine(block)
        output[..., start:stop, :] = result

    return output, header
