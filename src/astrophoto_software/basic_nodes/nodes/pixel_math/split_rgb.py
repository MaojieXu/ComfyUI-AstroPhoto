"""Split an RGB FITS image into three monochrome outputs."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Preview, load_i18n

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RED = Output.image("red", label=node_locale_catalog.outputs.red)
GREEN = Output.image("green", label=node_locale_catalog.outputs.green)
BLUE = Output.image("blue", label=node_locale_catalog.outputs.blue)
OUTPUTS = (RED, GREEN, BLUE)


def process(pixels: Pixels) -> tuple[Pixels, Pixels, Pixels]:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Split RGB requires an RGB image with shape (3, H, W), received {pixels.shape}")
    return (
        np.asarray(pixels[0], dtype=np.float32),
        np.asarray(pixels[1], dtype=np.float32),
        np.asarray(pixels[2], dtype=np.float32),
    )


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    header.pop("CTYPE3", None)
    for port, plane in zip(OUTPUTS, process(pixels), strict=True):
        ctx.checkpoint()
        ctx.env.save(plane, header.copy(), ctx.output_path(port))


NODE = NodeDefinition(
    node_id="AstroPhotoSplitRGB",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=OUTPUTS,
    components=(Preview(IMAGE, *OUTPUTS, default=RED),),
    execution=Batch(IMAGE),
    backend=execute,
)
