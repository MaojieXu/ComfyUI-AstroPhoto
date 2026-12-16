"""Combine three registered monochrome FITS planes in RGB order."""

from astrophoto.workflow import Input, NodeDefinition, Output, Preview


def merge_rgb(env, r: str, g: str, b: str, destination: str) -> None:
    """Preserve linear samples and align row directions to the red plane."""
    import numpy as np

    for index, (channel, path) in enumerate(zip("RGB", (r, g, b), strict=True)):
        pixels, header = env.load(path)
        if pixels.ndim != 2:
            raise ValueError(f"Merge RGB: {channel} requires a monochrome image, got shape {pixels.shape}")
        top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        if index == 0:
            rgb = np.empty((3, *pixels.shape), dtype=pixels.dtype)
            reference = header
            orientation = top_down
        elif pixels.shape != rgb.shape[1:]:
            raise ValueError(f"Merge RGB: {channel} shape {pixels.shape} differs from R {rgb.shape[1:]}")
        rgb[index] = pixels if top_down == orientation else pixels[::-1]

    for key in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        reference.pop(key, None)
    reference["CTYPE3"] = "RGB"
    env.save(rgb, reference, destination)


def output_size(port, sizes, parameters):
    """Check original dimensions even when rounding hides a difference in preview."""
    if len(set(sizes.values())) != 1:
        raise ValueError(f"Merge RGB: original channel dimensions differ: {sizes}")
    return sizes["red"]


red = Input("red", "IMAGE_PATH", preview=True, display_name="Red")
green = Input("green", "IMAGE_PATH", preview=True, display_name="Green")
blue = Input("blue", "IMAGE_PATH", preview=True, display_name="Blue")
result = Output("result", "IMAGE_PATH", generated=True, preview=True, display_name="RGB",
                description="Combined red, green and blue planes.")

NODE = NodeDefinition(
    node_id="AstroPhotoMergeRGB",
    display_name="Merge RGB",
    description="Combine three aligned monochrome FITS images without stretching or resampling.",
    translations={"zh-CN": {"title": "合并 RGB", "red": "红", "green": "绿", "blue": "蓝",
                            "result.description": "由红、绿、蓝三个通道合成的彩色图像。",
                            "description": "按红、绿、蓝顺序合并三张已对齐的单色 FITS，不拉伸或重采样。"}},
    inputs=(red, green, blue),
    outputs=(result,),
    components=(Preview(red, green, blue, result, default=result),),
    output_size=output_size,
    backend=lambda ctx: merge_rgb(ctx.env, ctx[red], ctx[green], ctx[blue], ctx.output_path(result)),
)
