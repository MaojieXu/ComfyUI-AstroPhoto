"""Simple threshold with three scalar control types."""

from astrophoto.workflow import Input, NodeDefinition, NumberField, Output, Parameter, Preview, Select, Toggle

image = Input("image", "IMAGE_PATH", preview=True)
level = Parameter("level", "Float", default=0.5, step=0.01)
mode = Parameter("mode", "Combo", default="binary", options=("binary", "keep"))
inclusive = Parameter("inclusive", "Boolean", default=True)
result = Output("result", "IMAGE_PATH", generated=True, preview=True,
                description="Binary mask or original values passing the threshold.",
                display_range=lambda ctx: (0.0, 1.0) if ctx[mode] == "binary" else None)


def threshold(ctx):
    """Select pixels above the requested threshold."""
    pixels, header = ctx.env.load(ctx[image])
    mask = pixels >= ctx[level] if ctx[inclusive] else pixels > ctx[level]
    output = pixels * mask if ctx[mode] == "keep" else mask.astype("float32")
    ctx.env.save(output, header, ctx.output_path(result))


NODE = NodeDefinition(node_id="AstroPhotoThreshold", display_name="Threshold", inputs=(image,), outputs=(result,),
                      description="Apply a threshold to a FITS image.",
                      translations={"zh-CN": {"title": "阈值处理", "description": "按阈值筛选图像像素。", "image": "图像",
                                              "level": "阈值", "mode": "模式", "inclusive": "包含等于阈值的像素",
                                              "result": "结果", "result.description": "二值掩膜或通过阈值筛选的原始像素值。"}},
                      parameters=(level, mode, inclusive), backend=threshold,
                      components=(NumberField(level), Select(mode), Toggle(inclusive), Preview(image, result, default=result)))
