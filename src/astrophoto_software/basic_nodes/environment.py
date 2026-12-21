"""Read managed FITS images and write generated float32 results."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from astropy.io.fits.hdu.hdulist import fitsopen
from numpy.typing import NDArray

Pixels = NDArray[np.float32]
read: Callable[..., tuple[Pixels, Header]] = fits.getdata
write: Callable[..., None] = fits.writeto


class BasicNodesEnvironment:
    def load(self, source: Path) -> tuple[Pixels, Header]:
        data, header = read(source, header=True)
        return np.asarray(data, dtype=np.float32), header

    def save(self, pixels: Pixels, header: Header, destination: Path) -> None:
        remove: Callable[..., None] = header.remove
        for key in ("CHECKSUM", "DATASUM", "BSCALE", "BZERO", "BLANK"):
            remove(key, ignore_missing=True)
        write(destination, np.asarray(pixels, dtype=np.float32), header=header)

    def integrate(
        self,
        folder: Path,
        checkpoint: Callable[[], None],
        combine: Callable[[Pixels], tuple[Pixels, Pixels | None]],
        *,
        rejection: bool = False,
    ) -> tuple[Pixels | tuple[Pixels, Pixels], Header]:
        """Read bounded FITS sections and align their row order to the first frame."""
        open_fits: Callable[..., Any] = fitsopen
        frames = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".fits", ".fit", ".fts"} and p.is_file())
        if not frames:
            raise ValueError(f"Stack found no FITS frames in {folder}")
        with open_fits(frames[0], memmap=False) as hdus:
            first = hdus[0]
            shape = first.shape
            header = first.header.copy()
        for key in ("BSCALE", "BZERO", "BLANK"):
            header.pop(key, None)
        output = np.empty(shape, dtype=np.float32)
        rejected = np.empty_like(output) if rejection else None
        top = str(header.get("ROWORDER", "")).upper() == "TOP-DOWN"
        height, width = shape[-2:]
        rows = max(1, (32 << 20) // (len(frames) * width * 4 * (3 if output.ndim == 3 else 1)))
        for start in range(0, height, rows):
            stop = min(start + rows, height)
            block = np.empty((len(frames), *shape[:-2], stop - start, width), dtype=np.float32)
            for index, frame in enumerate(frames):
                checkpoint()
                with open_fits(frame, memmap=False) as hdus:
                    hdu = hdus[0]
                    if hdu.shape != shape:
                        raise ValueError(f"Stack expected {shape}, got {hdu.shape} in {frame.name}")
                    flip = (str(hdu.header.get("ROWORDER", "")).upper() == "TOP-DOWN") != top
                    region = slice(height - stop, height - start) if flip else slice(start, stop)
                    pixels = hdu.section[..., region, :]
                    block[index] = pixels[..., ::-1, :] if flip else pixels
            result, fraction = combine(block)
            output[..., start:stop, :] = result
            if rejected is not None:
                rejected[..., start:stop, :] = fraction
        return (output if rejected is None else (output, rejected)), header
