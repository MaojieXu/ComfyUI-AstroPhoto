"""Reduce FITS image noise with Chambolle total variation denoising."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Text

from ...environment import Pixels, require_debayered, require_finite

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

WEIGHT = Parameter.float(
    "weight",
    label=Text("Weight", "权重"),
    default=0.001,
    min=0.0001,
    step=0.0001,
    description=Text(
        "Positive total variation weight in pixel value units.",
        "以像素值为单位的正值总变分权重。",
    ),
)


def process(pixels: Pixels, weight: float) -> Pixels:
    from skimage.restoration import denoise_tv_chambolle

    filtered = denoise_tv_chambolle(  # type: ignore[no-untyped-call]
        pixels,
        weight=weight,
        channel_axis=0 if pixels.ndim == 3 else None,
    )
    return np.asarray(filtered, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    result = process(pixels, ctx[WEIGHT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoTVDenoise",
    title=Text("TV Denoise", "TV 降噪"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Reduce noise with Chambolle total variation denoising.",
        "使用 Chambolle 总变分算法降噪。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(WEIGHT,),
    components=(
        NumberField(WEIGHT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
