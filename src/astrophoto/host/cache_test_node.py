"""Small file producer and consumer, registered only on the development host."""

from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
from astropy.io import fits
from comfy_api.latest import io
from numpy.typing import NDArray

from ..app import Application
from ..services.node_results import Kind, NodeResult

write_fits: Callable[[Path, NDArray[np.float32]], None] = fits.writeto
read_fits: Callable[[Path], NDArray[np.float32]] = fits.getdata
ImageRef = io.Custom("ASTROPHOTO_IMAGE")


def scope_input() -> io.Int.Input:
    return io.Int.Input("astrophoto_canvas_id", default=0, socketless=True)


class AstroPhotoCacheTest(io.ComfyNode):
    app: ClassVar[Application[object]]

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="AstroPhotoCacheTest",
            display_name="AstroPhoto Cache Test",
            description="Pass through text and produce a small FITS image and text file for session cache testing.",
            category="AstroPhoto",
            search_aliases=["AstroPhotoCacheTest", "缓存测试"],
            inputs=[
                io.String.Input("value", default="AstroPhoto", socketless=True),
                io.Combo.Input("mode", options=["output", "preview", "fail"]),
                scope_input(),
            ],
            hidden=[io.Hidden.unique_id],
            outputs=[io.String.Output(), ImageRef.Output(display_name="image")],
            is_output_node=True,
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs: Any) -> int:
        value: str = kwargs["value"]
        mode: str = kwargs["mode"]
        astrophoto_canvas_id: int = kwargs["astrophoto_canvas_id"]
        results = cls.app.node_cache.results
        node = cls.hidden.unique_id.replace(":", ".")
        if mode == "preview":
            current = results.view(astrophoto_canvas_id, node, value, "image", node_type="AstroPhotoCacheTest", formal_only=True)
            if current:
                return -current.generation
        return results.fingerprint(
            astrophoto_canvas_id, node, "preview" if mode == "preview" else "output", (mode, value), node_type="AstroPhotoCacheTest"
        )

    @classmethod
    def execute(cls, **kwargs: Any) -> io.NodeOutput:
        value: str = kwargs["value"]
        mode: str = kwargs["mode"]
        astrophoto_canvas_id: int = kwargs["astrophoto_canvas_id"]
        results = cls.app.node_cache.results
        node = cls.hidden.unique_id.replace(":", ".")
        kind: Kind = "preview" if mode == "preview" else "output"
        if kind == "preview":
            current = results.view(astrophoto_canvas_id, node, value, "image", node_type="AstroPhotoCacheTest", formal_only=True)
            if current:
                return io.NodeOutput(value, current, ui={"generation": [current.generation], "kind": ["output"]})
        edge = max(1, 32 // results.settings.preview_compute_factor) if kind == "preview" else 32
        data = value.encode("utf-8")
        with results.begin(astrophoto_canvas_id, node, kind, value, 8640 + len(data), node_type="AstroPhotoCacheTest") as run:
            run.work.output("text", "value.txt").write_bytes(data)
            if mode == "fail":
                raise RuntimeError("Requested test failure")
            if run.cancelled.is_set():
                raise RuntimeError("Test node removed")
            write_fits(run.work.output("image", "image.fits"), np.full((edge, edge), len(data), dtype=np.float32))
        return io.NodeOutput(value, run.ref("image"), ui={"generation": [run.generation], "kind": [kind]})


class AstroPhotoCacheRead(io.ComfyNode):
    app: ClassVar[Application[object]]

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="AstroPhotoCacheRead",
            display_name="AstroPhoto Cache Reader",
            description="Read a test image by reference and report generation, dimensions and pixel value.",
            category="AstroPhoto",
            is_output_node=True,
            inputs=[ImageRef.Input("image"), scope_input()],
            outputs=[io.String.Output()],
        )

    @classmethod
    def execute(cls, **kwargs: Any) -> io.NodeOutput:
        image: NodeResult = kwargs["image"]
        if image.canvas_id != kwargs["astrophoto_canvas_id"]:
            raise ValueError("Result belongs to another canvas")
        with cls.app.node_cache.results.acquire(image, formal=False) as path:
            pixels = read_fits(path)
            text = f"{image.generation}: {pixels.shape[1]}x{pixels.shape[0]} = {pixels[0, 0]}"
        return io.NodeOutput(text, ui={"text": [text]})
