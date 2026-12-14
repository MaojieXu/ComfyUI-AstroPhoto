"""Split synthetic RGGB mosaics without any external processing software."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Preview

from . import CATEGORY

image = Input("image", "IMAGE_PATH", preview=True)
planes = tuple(Output(name, "IMAGE_PATH", generated=True, preview=True)
               for name in ("red", "green_1", "green_2", "blue"))


def split_planes(ctx):
    """Write each position to the matching declared port in one pass."""
    pixels, header = ctx.env.load(ctx[image])
    if pixels.ndim != 2 or min(pixels.shape) < 2:
        raise ValueError(f"TestSplitPlanes needs a 2D RGGB mosaic, received {pixels.shape}")
    header.pop("BAYERPAT", None)
    for index, port in enumerate(planes):
        ctx.checkpoint()
        row, column = divmod(index, 2)
        ctx.env.save(pixels[row::2, column::2], header, ctx.output_path(port))


NODE = NodeDefinition(category=CATEGORY, node_id="TestSplitPlanes", display_name="Split RGGB", inputs=(image,),
                      components=(Preview(image, *planes, default=planes[0]),),
                      outputs=planes, output_size=lambda port, sizes, params: tuple(
                          (length + 1 - offset) // 2 for length, offset in zip(
                              sizes["image"], divmod([p.id for p in planes].index(port), 2)[::-1], strict=True)),
                      execution=Batch(source=image), backend=split_planes)
