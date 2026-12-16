"""Sum two equally shaped FITS images without broadcasting."""

from astrophoto.workflow import Input, NodeDefinition, Output, Preview


def add(env, left_path: str, right_path: str, destination: str) -> None:
    """Combine both independent branches in the first image's geometry."""
    a, header = env.load(left_path)
    b, _ = env.load(right_path)
    if a.shape != b.shape:
        raise ValueError(f"Add requires matching image shapes, got {a.shape} and {b.shape}")
    env.save(a + b, header, destination)


left = Input("left", "IMAGE_PATH", preview=True, display_name="Left")
right = Input("right", "IMAGE_PATH", preview=True, display_name="Right")
result = Output("result", "IMAGE_PATH", generated=True, preview=True, description="Pixel-wise sum of the two input images.")
NODE = NodeDefinition(
    require_same_size=True,
    node_id="AstroPhotoAdd", display_name="Add", inputs=(left, right), outputs=(result,),
    description="Add two FITS images with matching dimensions.",
    translations={"zh-CN": {"title": "图像相加", "description": "将两张尺寸相同的 FITS 图像逐像素相加。",
                            "left": "左图", "right": "右图", "result": "结果", "result.description": "两张图像逐像素相加的结果。"}},
    components=(Preview(left, right, result, default=result),),
    backend=lambda ctx: add(ctx.env, ctx[left], ctx[right], ctx.output_path(result)),
)
