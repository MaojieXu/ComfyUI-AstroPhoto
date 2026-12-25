"""Independent seeded mono FITS for the browser benchmark."""

import sys
from pathlib import Path

import numpy
from astropy.io import fits

frames_directory_path = Path(sys.argv[1]) / "frames"
frames_directory_path.mkdir(parents=True)
for synthetic_frame_index in range(13):
    synthetic_frame_shape = (
        (512, 512) if synthetic_frame_index < 10 else (7750, 8000)
    )
    synthetic_frame_pixels = numpy.random.default_rng(
        synthetic_frame_index
    ).standard_normal(synthetic_frame_shape, dtype=numpy.float32)
    synthetic_frame_pixels *= 0.008
    synthetic_frame_pixels += 0.1
    synthetic_frame_pixels[::97, ::101] = 0.9
    fits.writeto(
        frames_directory_path / f"{synthetic_frame_index}.fits",
        synthetic_frame_pixels,
    )
