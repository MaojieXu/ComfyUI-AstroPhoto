"""Bind pointwise operations to one image or an SDK batch."""

from collections.abc import Callable
from typing import Any

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Slider, Text


def number(
    name: str, default: float, low: float | None, high: float | None, step: float, label: str, help_en: str, help_zh: str
) -> Parameter[float]:
    return Parameter.float(
        name, label=Text(name.title(), label), default=default, min=low, max=high, step=step, description=Text(help_en, help_zh)
    )


def image_node(
    title: str,
    chinese: str,
    operation: Callable[..., Any],
    controls: tuple[Parameter[float], ...],
    *,
    display_range: tuple[float, float] | None = None,
    pass_input_range: bool = False,
) -> NodeDefinition:
    image = Input.image("image", label=Text("Image", "输入图像"))
    result = Output.image("result", label=Text("Result", "处理结果"), display_range=display_range)
    controls_ui = tuple(
        Slider(control) if control.min is not None and control.max is not None else NumberField(control) for control in controls
    )

    def run(ctx: NodeContext) -> None:
        pixels, header = ctx.env.load(ctx[image])
        parameters: dict[str, float | tuple[float, float]] = {field.id: ctx[field] for field in controls}
        if pass_input_range:
            parameters["input_range"] = ctx.input_ranges[image]
        data = operation(pixels, **parameters)
        ctx.env.save(data, header, ctx.output_path(result))

    return NodeDefinition(
        node_id="AstroPhoto" + title.replace(" ", ""),
        title=Text(title, chinese),
        description=Text(f"Apply {title} to FITS pixels.", f"对 FITS 图像进行{chinese}。"),
        inputs=(image,),
        outputs=(result,),
        parameters=controls,
        execution=Batch(image),
        components=(*controls_ui, Preview(image, result, default=result)),
        backend=run,
    )
