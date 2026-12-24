"""Measure cached FITS observation and PNG encoding on an NGC7000-sized frame."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from astropy.io import fits
from PIL import Image

from astrophoto.schemas.node_preview import CropPreview, FullPreview, InspectPreview
from astrophoto.services.nodes.preview.frames import open_fits_image
from astrophoto.services.nodes.preview.observation import ObservedPreviewFrameRecord, _render_observed_preview, encode_preview_png
from astrophoto.services.nodes.results import PublishedNodeReference, PublishedResultMetadata


def run(tmp_path: Path) -> None:
    path = tmp_path / "benchmark.fits"
    size = (6652, 5008)
    data = np.broadcast_to(np.linspace(0, 1, size[0], dtype=np.float32), size[::-1])
    fits.writeto(path, data)
    with open_fits_image(path) as hdu:
        frame = ObservedPreviewFrameRecord(PublishedNodeReference(1, "1", 1, "result"), "preview", PublishedResultMetadata(), hdu)
        for request in (
            FullPreview(canvas_id=1, node_id=1),
            CropPreview(canvas_id=1, node_id=1),
            InspectPreview(canvas_id=1, node_id=1, layout="grid_3x3"),
        ):
            render_ms = []
            encode_ms = []
            for _ in range(3):
                start = perf_counter()
                image, _ = _render_observed_preview([frame], request)
                rendered = perf_counter()
                output = BytesIO(encode_preview_png(image))
                render_ms.append((rendered - start) * 1000)
                encode_ms.append((perf_counter() - rendered) * 1000)
            byte_count = output.getbuffer().nbytes
            with Image.open(output) as png:
                assert png.size == image.shape[1::-1]
            assert byte_count > 0
            print(
                f"{type(request).__name__}: {image.shape[1::-1]}, render={np.median(render_ms):.2f} ms, "
                f"encode={np.median(encode_ms):.2f} ms, {byte_count} bytes"
            )


if __name__ == "__main__":
    with TemporaryDirectory(prefix="astrophoto-preview-") as directory:
        run(Path(directory))
