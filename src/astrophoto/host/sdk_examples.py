"""Development-only FITS fixtures authored through the public SDK."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
from astropy.io import fits
from numpy.typing import NDArray

from ..node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, SoftwareBundle, Text

write: Callable[[Path, NDArray[np.float32]], None] = fits.writeto
read: Callable[[Path], NDArray[np.float32]] = fits.getdata

level = Parameter.integer("level", label=Text("Level", "亮度"), default=2, min=1, max=10)
image = Output.image("image", label=Text("Image", "图像"))
frames = Output.sequence("frames", label=Text("Frames", "序列"), members=2)


def generate(ctx: NodeContext) -> None:
    pixels = np.arange(1024, dtype=np.float32).reshape(32, 32)[:: ctx.compute_factor, :: ctx.compute_factor]
    data = pixels + ctx[level]
    write(ctx.output_path(image), data)
    for i in range(frames.members):
        write(ctx.output_path(frames, i), data + i)


source = NodeDefinition(
    "AstroPhotoSdkSource",
    Text("SDK Source", "SDK 测试源"),
    (image, frames),
    generate,
    description=Text("Generate an image and two frames.", "生成单张图像和两帧序列。"),
    parameters=(level,),
)

original = Input.image("image", label=Text("Image", "图像"))
factor = Parameter.float("factor", label=Text("Factor", "乘法系数"), default=2.0, min=0.0, max=10.0, step=0.1)
result = Output.image("result", label=Text("Result", "结果"))


def multiply(ctx: NodeContext) -> None:
    write(ctx.output_path(result), read(ctx[original]) * ctx[factor])


transform = NodeDefinition(
    "AstroPhotoSdkMultiply",
    Text("SDK Multiply", "SDK 像素乘法"),
    (result,),
    multiply,
    description=Text("Scale pixel values.", "按系数缩放像素值。"),
    inputs=(original,),
    parameters=(factor,),
    execution=Batch(original),
    preview=Preview(result),
)

examples = SoftwareBundle((source, transform))
