"""Development-only FITS fixtures authored through the public SDK."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, SoftwareBundle, Text

write: Callable[[Path, NDArray[np.float32], Header], None] = fits.writeto
read: Callable[[Path], tuple[NDArray[np.float32], Header]] = partial(fits.getdata, header=True)
new_header: Callable[[], Header] = Header

level = Parameter.integer("level", label=Text("Level", "亮度"), default=2, min=1, max=10)
image = Output.image("image", label=Text("Image", "图像"))
frames = Output.sequence("frames", label=Text("Frames", "序列"), members=2)


def generate(ctx: NodeContext) -> None:
    """Write a deterministic ramp and an ordered sequence with per-frame offsets."""
    pixels = np.arange(1024, dtype=np.float32).reshape(32, 32)
    data = pixels + ctx[level]
    header = new_header()
    header["ROWORDER"] = "TOP-DOWN"
    write(ctx.output_path(image), data, header)
    for i in range(frames.members):
        write(ctx.output_path(frames, i), data + i, header)


source = NodeDefinition(
    "AstroPhotoSdkSource",
    Text("SDK Source", "SDK 测试源"),
    (image, frames),
    generate,
    description=Text("Generate an image and two frames.", "生成单张图像和两帧序列。"),
    parameters=(level,),
    components=(Slider(level), Preview(image, frames, default=image)),
)

original = Input.image("image", label=Text("Image", "图像"))
factor = Parameter.float("factor", label=Text("Factor", "乘法系数"), default=2.0, min=0.0, max=10.0, step=0.1)
result = Output.image("result", label=Text("Result", "结果"))


def multiply(ctx: NodeContext) -> None:
    """Scale the fixture pixels by the supplied factor and preserve the header."""
    pixels, header = read(ctx[original])
    write(ctx.output_path(result), pixels * ctx[factor], header)


transform = NodeDefinition(
    "AstroPhotoSdkMultiply",
    Text("SDK Multiply", "SDK 像素乘法"),
    (result,),
    multiply,
    description=Text("Scale pixel values.", "按系数缩放像素值。"),
    inputs=(original,),
    parameters=(factor,),
    execution=Batch(original),
    components=(Slider(factor), Preview(original, result, default=result)),
)

examples = SoftwareBundle("sdk", Text("SDK", "SDK"), Text("Development", "开发测试"), (source, transform))
