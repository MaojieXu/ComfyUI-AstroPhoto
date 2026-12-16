"""Terminate a prompt and report the file actually received by the last consumer."""

from astrophoto.workflow import Input, NodeDefinition, Output


def inspect_result(env, path: str):
    """Read the published image and report its dimensions without making a copy."""
    pixels, _ = env.load(path)
    return {result: path, width: pixels.shape[-1], height: pixels.shape[-2]}


# Preview the incoming frame without invoking the terminal execution node.
image = Input("image", "IMAGE_PATH", preview=True, display_name="Image")
result = Output("result", "IMAGE_PATH", description="Original FITS file path.")
width = Output("width", "Int", description="Image width in pixels.")
height = Output("height", "Int", description="Image height in pixels.")
NODE = NodeDefinition(
    node_id="AstroPhotoResult", display_name="Result", is_output_node=True,
    description="Report the FITS file path and image dimensions.",
    translations={"zh-CN": {"title": "图像结果", "description": "返回 FITS 文件路径和图像尺寸。", "image": "图像",
                            "result": "文件路径", "result.description": "输入 FITS 文件的原始路径。",
                            "width": "宽度", "width.description": "图像宽度，单位为像素。",
                            "height": "高度", "height.description": "图像高度，单位为像素。"}},
    inputs=(image,), outputs=(result, width, height),
    backend=lambda ctx: inspect_result(ctx.env, ctx[image]),
)
