"""Adapt a bundle to native ComfyUI V3 nodes and a prompt-only preview target."""

from base64 import b64encode
from collections.abc import Callable
from pathlib import Path
from io import BytesIO
from typing import Any, cast

import numpy as np
from astropy.io import fits
from comfy_api.latest import io
from PIL import Image

from ..app import Application
from ..node_sdk import Parameter, Registration
from ..services import Services
from ..services.node_execution import execute_node
from ..services.node_results import NodeResult


def _widget(field: Parameter[Any]) -> io.Input:
    options: dict[str, Any] = {"display_name": field.label.en, "default": field.default, "socketless": True}
    if field.description:
        options["tooltip"] = field.description.en
    if field.options:
        return io.Combo.Input(field.id, options=list(field.options), **options)
    if isinstance(field.default, bool):
        return io.Boolean.Input(field.id, **options)
    if field.min is not None and field.max is not None:
        options["display_mode"] = io.NumberDisplay.slider
    numeric = io.Int if isinstance(field.default, int) else io.Float
    options.update(min=field.min, max=field.max, step=field.step)
    return numeric.Input(field.id, **options)


def build_node(app: Application[object], entry: Registration) -> type[io.ComfyNode]:
    definition = entry.node
    ports = entry.outputs
    preview = definition.preview
    choices = [definition.outputs.index(p) for p in preview.ports] if preview else list(range(len(ports)))
    if preview:
        choices.sort(key=lambda i: definition.outputs[i] is not preview.default)

    class DeclaredNode(io.ComfyNode):
        @classmethod
        def define_schema(cls) -> io.Schema:
            inputs: list[io.Input] = [io.Custom("ASTROPHOTO_" + p.kind.upper()).Input(p.id, display_name=p.label.en) for p in entry.inputs]
            inputs.extend(_widget(p) for p in definition.parameters)
            inputs.extend(
                [
                    io.Int.Input("astrophoto_canvas_id", default=0, socketless=True),
                    io.Boolean.Input(
                        "astrophoto_preview", default=False, optional=True, socketless=True, extra_dict={"astrophoto_ports": choices}
                    ),
                ]
            )
            return io.Schema(
                node_id=definition.node_id,
                display_name=definition.title.en,
                category="AstroPhoto/SDK",
                description=definition.description.en,
                inputs=inputs,
                hidden=[io.Hidden.unique_id],
                search_aliases=[definition.title.zh],
                outputs=[io.Custom("ASTROPHOTO_" + p.kind.upper()).Output(id=p.id, display_name=p.label.en) for p in ports],
            )

        @classmethod
        def fingerprint_inputs(cls, **kwargs: Any) -> int:
            params = tuple(kwargs.get(p.id, p.default) for p in definition.parameters)
            return app.node_cache.results.fingerprint(
                kwargs["astrophoto_canvas_id"],
                cls.hidden.unique_id.replace(":", "."),
                "preview" if kwargs.get("astrophoto_preview") else "output",
                params,
                node_type=definition.node_id,
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            from comfy.model_management import throw_exception_if_processing_interrupted

            with app.storage.acquire() as binding:
                result = execute_node(
                    entry,
                    app.node_cache.results,
                    kwargs["astrophoto_canvas_id"],
                    cls.hidden.unique_id.replace(":", "."),
                    kwargs,
                    kwargs.get("astrophoto_preview", False),
                    throw_exception_if_processing_interrupted,
                    cast(Services, binding.services).media,
                )
            return io.NodeOutput(
                *(result.output(port) for port in ports), ui={"generation": [result.refs[0].generation], "kind": [result.kind]}
            )

    DeclaredNode.__name__ = definition.node_id
    return DeclaredNode


def preview_target(app: Application[object]) -> type[io.ComfyNode]:
    class PreviewTarget(io.ComfyNode):
        @classmethod
        def define_schema(cls) -> io.Schema:
            return io.Schema(
                node_id="AstroPhotoPreviewTarget",
                category="examples",
                is_dev_only=True,
                is_output_node=True,
                inputs=[io.AnyType.Input("image"), io.Int.Input("canvas_id", socketless=True, default=0)],
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            image = kwargs["image"]
            ref: NodeResult = image[0] if isinstance(image, tuple) else image
            if not isinstance(ref, NodeResult) or ref.canvas_id != kwargs["canvas_id"]:
                raise ValueError("Invalid preview reference")
            results = app.node_cache.results
            with results.acquire(ref, formal=False) as path:
                read: Callable[[Path], Any] = fits.getdata
                pixels = read(path)
                height, width = pixels.shape[-2:]
                stride = max(1, (max(width, height) - 1) // results.settings.preview_display_edge + 1)
                view = np.asarray(pixels[..., ::stride, ::stride], dtype=np.float32)
                if view.ndim == 3:
                    view = np.moveaxis(view[:3], 0, -1) if len(view) >= 3 else view[0]
                low, high = np.nanpercentile(view, [0.5, 99.8])
                if high > low:
                    view = (view - low) * (255 / (high - low))
                stream = BytesIO()
                Image.fromarray(np.nan_to_num(view).clip(0, 255).astype(np.uint8)).save(stream, "PNG")
                return io.NodeOutput(
                    ui={
                        "png": [b64encode(stream.getvalue()).decode("ascii")],
                        "generation": [ref.generation],
                        "size": [f"{width}×{height}"],
                        "kind": ["output" if results.is_formal(ref) else "preview"],
                    }
                )

    return PreviewTarget
