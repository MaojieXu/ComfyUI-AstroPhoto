"""Declare a small FITS transform without importing the host or starting external software."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Parameter, Preview, Slider

translations = {
    "zh-CN": {
        "title": "像素乘法",
        "description": "将 FITS 图像中的每个像素乘以指定系数。",
        "image": "输入图像",
        "result": "处理结果",
        "result.description": "各像素乘以指定系数后的图像。",
        "factor": "乘法系数",
        "factor.description": "设置像素值的缩放系数。",
        "factor.tuning": ("系数为 1 时保留原值，为 0 时将有限像素值归零。", "比较相同显示拉伸下的图像。"),
    }
}


def multiply_pixels(env, source: str, factor: float, destination: str) -> None:
    """Scale one image using the environment selected by the owning bundle."""
    pixels, header = env.load(source)
    env.save(pixels * factor, header, destination)


image = Input("image", "IMAGE_PATH", preview=True, display_name="Image")
result = Output("result", "IMAGE_PATH", generated=True, preview=True, display_name="Result",
                description="Image with each pixel multiplied by the factor.")
factor = Parameter(
    "factor", "Float", default=2.0, min=0.0, max=10.0, step=0.1,
    display_name="Factor",
    description="Scale each pixel value by this factor.",
    tuning=("Use 1 to preserve values or 0 to zero finite pixels.", "Compare images with the same display stretch."),
)
viewer = Preview(image, result, default=result)

NODE = NodeDefinition(
    node_id="AstroPhotoMultiplyPixels",
    display_name="Multiply Pixels",
    description="Multiply each FITS pixel by a factor.",
    translations=translations,
    inputs=(image,),
    outputs=(result,),
    parameters=(factor,),
    components=(Slider(bind=factor), viewer),
    execution=Batch(source=image),
    backend=lambda ctx: multiply_pixels(ctx.env, ctx[image], ctx[factor], ctx.output_path(result)),
)
