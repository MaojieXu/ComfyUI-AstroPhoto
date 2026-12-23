"""Compare transient IMAGE computations against the exact published input and output."""

from collections.abc import Callable
from math import ceil, sqrt

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ....schemas.node_preview import CompareParameters
from ...software import Software
from ..results import ImageTrial, NodeResult, NodeResults
from .display import _TARGETS, _display_scale, _overview, _planes
from .frames import MatrixFrame
from .observation import encode_png, fit
from .search import candidates
from .stretch import LINEAR, render_panel, statistics

type Values = dict[str, float | int | bool]


class InvalidVariant(ValueError):
    def __init__(self, index: int, field: str):
        self.index = index
        self.field = field
        super().__init__("INVALID_PARAMETER")


def _variants(trial: ImageTrial, changes: list[Values]) -> list[Values]:
    fields = {p.id: p for p in trial.entry.node.parameters}
    variants = []
    for index, patch in enumerate(changes, 1):
        for key, value in patch.items():
            p = fields.get(key)
            if p is None or not (type(value) is type(p.default) or (type(p.default) is float and type(value) is int)):
                raise InvalidVariant(index, key)
            if (p.min is not None and value < p.min) or (p.max is not None and value > p.max):
                raise InvalidVariant(index, key)
        variants.append(trial.parameters | patch)
    return variants


def compare_parameters(
    results: NodeResults, software: Software, ref: NodeResult, request: CompareParameters, stopping: Callable[[], bool]
) -> tuple[bytes, dict]:
    trial = results.image_trial(ref)
    offset = 0
    baseline = trial.parameters
    winner = None
    changes = request.variants
    if request.search is not None:
        if not {"shadowsclip", "targetbg"} <= trial.parameters.keys():
            raise ValueError("PREVIEW_UNSUPPORTED")
        history = candidates(request.search, trial.parameters["shadowsclip"], trial.parameters["targetbg"])
        offset, changes = len(history) - 10, history[-10:]
        ranking = request.search.finalists or request.search.leaders
        if ranking:
            winner = ranking[0]
            baseline = _variants(trial, [history[winner - 1]])[0]
    assert changes is not None
    variants = _variants(trial, changes)
    bundle = trial.entry.bundle
    backend = trial.entry.node.image_backend
    if backend is None or not software.enabled(bundle):
        raise ValueError("PREVIEW_UNSUPPORTED")
    program = software.program(bundle)
    if program is None:
        raise ValueError("PREVIEW_UNSUPPORTED")

    def checkpoint():
        if stopping() or results.image_trial(ref) is not trial:
            raise RuntimeError("Preview changed")

    with results.observe_image(trial.source) as (original, _, source_info), results.observe_image(ref) as (current, _, info):
        if not isinstance(original, MatrixFrame) or not isinstance(current, MatrixFrame):
            raise ValueError("PREVIEW_UNSUPPORTED")
        planes = _planes(original)
        pixels = planes.transpose(1, 2, 0)[None]
        height, width = pixels.shape[1:3]
        size = fit((width, height), request.max_edge)
        target = _TARGETS.get(request.stretch)
        shared = None

        def panel(data, bounds):
            nonlocal shared
            samples = _display_scale(original.header, bounds)
            curves = shared or ((LINEAR,) if target is None else statistics(data, samples, request.linked, target))
            if request.stretch_scope == "shared":
                shared = curves
            image = render_panel(data, curves, True, samples, (width, height), byte_pixels=True)
            if size != (width, height):
                image = _overview(image, *size)
            return Image.fromarray(image).convert("RGB")

        def compute(params):
            checkpoint()
            if not software.enabled(bundle) or software.program(bundle) != program:
                raise RuntimeError("Software changed")
            output = backend(program.path, pixels, source_key=trial.source, cancel=checkpoint, **params)
            if not program.current() or output.shape != pixels.shape or output.dtype != np.float32:
                raise RuntimeError("Program or output changed")
            return panel(output[0].transpose(2, 0, 1), info.display_range)

        # Keep only display tiles. A mapped full-size result can be released before the next run.
        tiles = [panel(planes, source_info.display_range)]
        # Replay the selected reference from the same upstream pixels, never from the last output.
        tiles.append(compute(baseline) if winner else panel(_planes(current), info.display_range))
        known = {tuple(sorted(baseline.items())): tiles[1]}
        for params in variants:
            key = tuple(sorted(params.items()))
            if key not in known:
                known[key] = compute(params)
            tiles.append(known[key])
        checkpoint()

    changed = [key for key in trial.parameters if any(key in patch for patch in changes)]
    current_label = f"Current (#{winner})" if winner else "Current"
    labels = ["Original", current_label, *(f"#{offset + i}" for i in range(1, len(variants) + 1))]
    columns = ceil(sqrt(len(tiles)))
    gap = 6
    font = ImageFont.load_default(size=14)
    cell = max(size[0], 110, *(ceil(font.getlength(f"{k} = {p[k]}")) + 10 for p in [baseline, *variants] for k in changed))
    title = 25 + len(changed) * 17
    stride = size[1] + title + gap
    sheet = Image.new("RGB", (columns * (cell + gap) + gap, ceil(len(tiles) / columns) * stride + gap), "#10151c")
    draw = ImageDraw.Draw(sheet)
    panels = []
    for i, (label, tile, params) in enumerate(zip(labels, tiles, [None, baseline, *variants], strict=True)):
        left = gap + i % columns * (cell + gap)
        top = gap + i // columns * stride
        draw.text((left + 4, top + 2), label, font=font, fill="#76d5ff")
        if params:
            for row, key in enumerate(changed):
                draw.text((left + 4, top + 22 + 17 * row), f"{key} = {params[key]}", font=font, fill="white")
        position = [left + (cell - size[0]) // 2, top + title]
        sheet.paste(tile, tuple(position))
        panels.append(dict(label=label, parameters=params, position=position))
    return encode_png(np.asarray(sheet)), dict(
        generation=ref.generation,
        source_generation=trial.source.generation,
        original_size=[width, height],
        panel_size=list(size),
        panels=panels,
        computations=len(known) - 1 + int(winner is not None),
    )
