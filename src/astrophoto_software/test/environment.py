"""FITS I/O shared by the isolated arithmetic nodes."""

from pathlib import Path

from astrophoto.assets.fits import image_hdu
from astrophoto.core.errors import StorageError
from astrophoto.storage.paths import checked_path


class TestEnvironment:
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
