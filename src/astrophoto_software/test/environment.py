"""FITS I/O shared by the isolated arithmetic nodes."""

from pathlib import Path

from astrophoto.assets.fits import image_hdu
from astrophoto.core.errors import StorageError
from astrophoto.storage.paths import checked_path


class TestEnvironment:
    def integrate(self, folder, checkpoint, combine, *, rejection=False):
        """Read bounded FITS sections and align their row order to the first frame."""
        import numpy as np
        from astropy.io import fits
        from astrophoto.assets.fits import SUFFIXES

        frames = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in SUFFIXES and p.is_file())
        if not frames:
            raise ValueError(f"Stack found no FITS frames in {folder}")
        with fits.open(checked_path(str(frames[0])), memmap=False) as hdus:
            _, first = image_hdu(hdus)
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
            block = np.empty((len(frames), *shape[:-2], stop-start, width), dtype=np.float32)
            for index, frame in enumerate(frames):
                checkpoint()
                with fits.open(checked_path(str(frame)), memmap=False) as hdus:
                    _, hdu = image_hdu(hdus)
                    if hdu.shape != shape:
                        raise ValueError(f"Stack expected {shape}, got {hdu.shape} in {frame.name}")
                    flip = (str(hdu.header.get("ROWORDER", "")).upper() == "TOP-DOWN") != top
                    region = slice(height-stop, height-start) if flip else slice(start, stop)
                    pixels = hdu.section[..., region, :]
                    block[index] = pixels[..., ::-1, :] if flip else pixels
            result, fraction = combine(block)
            output[..., start:stop, :] = result
            if rejected is not None:
                rejected[..., start:stop, :] = fraction
        return (output if rejected is None else (output, rejected)), header

    """Open each input independently and close all handles before publication."""

    def load(self, source: str):
        """Return physical floating-point pixels and an independent FITS header."""
        from astropy.io import fits

        try:
            with fits.open(checked_path(source), memmap=False) as hdus:
                _, image = image_hdu(hdus)
                pixels = image.data.astype("float32", copy=False)
                return pixels, image.header.copy()
        except (ValueError, OSError) as exc:
            if isinstance(exc, OSError) and exc.errno is not None:
                raise
            raise StorageError("FITS_INVALID", f"Cannot decode {Path(source).name}: {exc}") from exc

    def save(self, pixels, header, destination: str) -> None:
        """Write only to the fresh target allocated by Core."""
        from astropy.io import fits

        fits.writeto(Path(destination), pixels, header=header, checksum=True)
