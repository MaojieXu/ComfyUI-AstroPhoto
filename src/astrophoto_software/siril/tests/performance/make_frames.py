"""Independent seeded mono FITS for the browser benchmark."""

import sys
from pathlib import Path

import numpy as np
from astropy.io import fits

folder = Path(sys.argv[1]) / "frames"
folder.mkdir(parents=True)
for i in range(13):
    shape = (512, 512) if i < 10 else (7750, 8000)
    data = np.random.default_rng(i).standard_normal(shape, dtype=np.float32)
    data *= 0.008
    data += 0.1
    data[::97, ::101] = 0.9
    fits.writeto(folder / f"{i}.fits", data)
