"""Compare asset JPEG and stretched uint8 matrix delivery in a browser.

Run from the repository root with .venv/Scripts/python.exe
benchmark/frontend/asset_jpeg_compare.py. Synthetic FITS fixtures and the
HTTP service are isolated from the application's data and its running host.
"""

from __future__ import annotations

import json
from io import BytesIO
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

import numpy as np
from astropy.io import fits
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from astrophoto.core.config.preview import PreviewSettings  # noqa: E402
from astrophoto.services.media.preview import _sample, _stretch  # noqa: E402

SIZES = (512, 1024, 4096)


def make_fixture(path: Path, size: int) -> None:
    rng = np.random.default_rng(size)
    pixels = rng.random((size, size), dtype=np.float32)
    pixels *= np.float32(0.15)
    pixels[size // 4 : size // 2, size // 3 : size // 2] += np.float32(0.2)
    fits.writeto(path, pixels)


def handler_for(images: dict[int, Image.Image], cached: dict[int, bytes]):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<!doctype html><title>Preview comparison</title>")
                return
            try:
                size = int(parse_qs(url.query)["size"][0])
                image = images[size]
                start = perf_counter()
                if url.path == "/cached":
                    body = cached[size]
                    headers = {"Content-Type": "image/jpeg"}
                elif url.path == "/png":
                    with BytesIO() as stream:
                        image.save(stream, "JPEG", quality=80)
                        body = stream.getvalue()
                    headers = {"Content-Type": "image/jpeg"}
                elif url.path == "/matrix":
                    body = image.tobytes()
                    headers = {"Content-Type": "application/octet-stream"}
                else:
                    self.send_error(404)
                    return
                elapsed = (perf_counter() - start) * 1000
                self.send_response(200)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Server-Ms", str(elapsed))
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)
            except (KeyError, ValueError, IndexError):
                self.send_error(400)

    return Handler


def main() -> None:
    temp_root = ROOT / ".artifact" / "temp"
    temp_root.mkdir(parents=True, exist_ok=True)
    report = ROOT / ".artifact" / "benchmark" / "asset-jpeg-matrix-comparison.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fits-preview-", dir=temp_root) as directory:
        paths = {size: Path(directory) / f"{size}.fits" for size in SIZES}
        for size, path in paths.items():
            make_fixture(path, size)
        images = {}
        for size, path in paths.items():
            settings = PreviewSettings(max_edge=size)
            with fits.open(path, memmap=True, do_not_scale_image_data=True) as hdus:
                sampled = _sample(hdus[0].data, settings.max_edge)
                del hdus[0].data
            images[size] = Image.fromarray(_stretch(sampled, settings))
        cached = {}
        for size, image in images.items():
            with BytesIO() as stream:
                image.save(stream, "JPEG", quality=80)
                cached[size] = stream.getvalue()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(images, cached))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(
                ["node", str(ROOT / "benchmark/frontend/asset_jpeg_bench.mjs"),
                 f"http://127.0.0.1:{server.server_port}", str(report)],
                cwd=ROOT, check=True,
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
    print(json.dumps({"report": str(report)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
