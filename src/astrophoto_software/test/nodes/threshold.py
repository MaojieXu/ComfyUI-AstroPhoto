"""Simple threshold with three scalar control types."""

from astrophoto.workflow import Input, NodeDefinition, NumberField, Output, Parameter, Preview, Select, Toggle

from . import CATEGORY

image = Input("image", "IMAGE_PATH", preview=True)
level = Parameter("level", "Float", default=0.5, step=0.01)
mode = Parameter("mode", "Combo", default="binary", options=("binary", "keep"))
inclusive = Parameter("inclusive", "Boolean", default=True)
result = Output("result", "IMAGE_PATH", generated=True, preview=True,
                display_range=lambda ctx: (0.0, 1.0) if ctx[mode] == "binary" else None)


def threshold(ctx):
    """Select pixels above the requested threshold."""
    pixels, header = ctx.env.load(ctx[image])
    mask = pixels >= ctx[level] if ctx[inclusive] else pixels > ctx[level]
    output = pixels * mask if ctx[mode] == "keep" else mask.astype("float32")
    ctx.env.save(output, header, ctx.output_path(result))


NODE = NodeDefinition(category=CATEGORY, node_id="TestThreshold", display_name="Threshold", inputs=(image,), outputs=(result,),
                      parameters=(level, mode, inclusive), backend=threshold,
                      components=(NumberField(level), Select(mode), Toggle(inclusive), Preview(image, result, default=result)))
