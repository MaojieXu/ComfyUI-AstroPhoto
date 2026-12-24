"""Publish native tensors and keep generation references only in the observer."""

from typing import Any

import numpy as np
import torch
from comfy_api.latest import io

from ...services.media.decoding.matrix import load_matrix
from ...services.nodes.execution import Publication
from ...services.nodes.resources import matrix_source
from ...services.nodes.results import ImageTrial, ResultInfo
from ...storage.media.reading import open_verified_source
from .views import receipt


def source_signature(media, value):
    version, member, source = matrix_source(media, value)
    source.read_path()
    return version, member, source


def execute_image(app, services, entry, canvas, node, trial, kwargs: dict[str, Any], prompt, cancel):
    """Publish one native IMAGE under the validated host contract and writer lease."""
    results = services.cache.results
    kind = "preview" if trial else "output"
    definition = entry.node
    port = entry.outputs[0]
    supplied = kwargs.copy()
    parent = None
    recipe = None
    bounds = (0.0, 1.0)
    with results.image_writer(canvas, node, kind, definition.node_id) as (cancelled, publish):

        def checkpoint():
            cancel()
            if cancelled.is_set():
                raise RuntimeError("Image computation cancelled")

        checkpoint()
        if definition.resource == "matrix":
            signature = source_signature(services.media, kwargs["source"])
            source = signature[-1]
            with open_verified_source(source.path, source.identity) as stream:
                raw = load_matrix(stream)
            if source_signature(services.media, kwargs["source"]) != signature:
                raise RuntimeError("Source changed")
            pixels = raw.astype(app.settings.runtime_system_settings.image.dtype, copy=False)
            if raw.dtype in (np.uint8, np.uint16):
                pixels /= np.iinfo(raw.dtype).max
            elif raw.dtype.kind in "ui":
                limits = np.iinfo(raw.dtype)
                bounds = (float(limits.min), float(limits.max))
        else:
            tensor = kwargs["image"]
            if not isinstance(tensor, torch.Tensor) or tensor.ndim != 4 or tensor.shape[0] != 1 or tensor.shape[-1] not in (1, 3):
                raise ValueError("Expected one gray or RGB IMAGE")
            upstream, slot = prompt[node]["inputs"]["image"]
            if prompt[upstream]["class_type"] in app.node_types:
                parent = results.image_ref(canvas, str(upstream), slot, tensor, formal=not trial)
                supplied["image"] = parent
            elif trial:
                raise ValueError("Unsupported trial source")
            program = app.software.program(entry.bundle)
            params = {p.id: kwargs.get(p.id, p.default) for p in definition.parameters}
            if parent is not None:
                recipe = ImageTrial(entry, parent, params)
            pixels = definition.image_backend(
                program.path,
                tensor.detach().to(device="cpu", dtype=torch.float32).numpy(),
                source_key=parent,
                cancel=checkpoint,
                **params,
            )
            if not program.current() or pixels.shape != tuple(tensor.shape) or pixels.dtype != np.float32:
                raise RuntimeError("Program or output changed")
        output = torch.from_numpy(pixels)
        checkpoint()
        info = ResultInfo(original_size=(pixels.shape[2], pixels.shape[1]), display_range=bounds)
        ref = publish(port.id, output, info, parent, trial=recipe)
        data = receipt(entry, results, Publication(kind, (ref,)), supplied)
        return io.NodeOutput(output, ui={"astrophoto_result": [data]})
