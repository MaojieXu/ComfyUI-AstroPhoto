"""Split RGGB mosaics into individual color planes."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Preview

image = Input("image", "IMAGE_PATH", preview=True)
channels = {"red": "红色", "green_1": "绿色 1", "green_2": "绿色 2", "blue": "蓝色"}
planes = tuple(Output(name, "IMAGE_PATH", generated=True, preview=True,
                      description=f"Samples from the {name.replace('_', ' ')} RGGB position.") for name in channels)


def split_planes(ctx):
    """Write each position to the matching declared port in one pass."""
    pixels, header = ctx.env.load(ctx[image])
    if pixels.ndim != 2 or min(pixels.shape) < 2:
        raise ValueError(f"AstroPhotoSplitPlanes needs a 2D RGGB mosaic, received {pixels.shape}")
    header.pop("BAYERPAT", None)
    for index, port in enumerate(planes):
        ctx.checkpoint()
        row, column = divmod(index, 2)
        ctx.env.save(pixels[row::2, column::2], header, ctx.output_path(port))


NODE = NodeDefinition(node_id="AstroPhotoSplitPlanes", display_name="Split RGGB", inputs=(image,),
                      description="Separate the four sample positions of an RGGB mosaic.",
                      translations={"zh-CN": {"title": "拆分 RGGB", "description": "按 RGGB 排列拆分四个采样平面。",
                                              "image": "图像", **channels,
                                              **{f"{key}.description": f"RGGB 中{label}位置的采样值。" for key, label in channels.items()}}},
                      components=(Preview(image, *planes, default=planes[0]),),
                      outputs=planes, output_size=lambda port, sizes, params: tuple(
                          (length + 1 - offset) // 2 for length, offset in zip(
                              sizes["image"], divmod([p.id for p in planes].index(port), 2)[::-1], strict=True)),
                      execution=Batch(source=image), backend=split_planes)
