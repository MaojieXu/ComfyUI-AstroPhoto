"""Development-only FITS fixtures authored through the public SDK."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, SoftwareBundle, Text

fits_writer_callback: Callable[
    [Path, NDArray[np.float32], Header],
    None,
] = fits.writeto
fits_reader_callback: Callable[
    [Path],
    tuple[NDArray[np.float32], Header],
] = partial(fits.getdata, header=True)
fits_header_factory: Callable[[], Header] = Header

SDK_LEVEL_PARAMETER = Parameter.integer(
    "level",
    label=Text("Level", "亮度"),
    default=2,
    min=1,
    max=10,
)
SDK_IMAGE_OUTPUT = Output.image("image", label=Text("Image", "图像"))
SDK_FRAMES_OUTPUT = Output.sequence(
    "frames",
    label=Text("Frames", "序列"),
    members=2,
)


def generate_sdk_source(node_execution_context: NodeContext) -> None:
    """Write a deterministic ramp and an ordered sequence with per-frame offsets.

    Args:
        node_execution_context: Execution context supplying parameters and output paths.
    """
    ramp_pixel_values = np.arange(1024, dtype=np.float32).reshape(32, 32)
    offset_pixel_values = (
        ramp_pixel_values + node_execution_context[SDK_LEVEL_PARAMETER]
    )
    generated_fits_header = fits_header_factory()
    generated_fits_header["ROWORDER"] = "TOP-DOWN"
    fits_writer_callback(
        node_execution_context.output_path(SDK_IMAGE_OUTPUT),
        offset_pixel_values,
        generated_fits_header,
    )
    for i in range(SDK_FRAMES_OUTPUT.members):
        fits_writer_callback(
            node_execution_context.output_path(SDK_FRAMES_OUTPUT, i),
            offset_pixel_values + i,
            generated_fits_header,
        )


SDK_SOURCE_DEFINITION = NodeDefinition(
    "AstroPhotoSdkSource",
    Text("SDK Source", "SDK 测试源"),
    (SDK_IMAGE_OUTPUT, SDK_FRAMES_OUTPUT),
    generate_sdk_source,
    description=Text("Generate an image and two frames.", "生成单张图像和两帧序列。"),
    parameters=(SDK_LEVEL_PARAMETER,),
    components=(
        Slider(SDK_LEVEL_PARAMETER),
        Preview(SDK_IMAGE_OUTPUT, SDK_FRAMES_OUTPUT, default=SDK_IMAGE_OUTPUT),
    ),
)

SDK_IMAGE_INPUT = Input.image("image", label=Text("Image", "图像"))
SDK_FACTOR_PARAMETER = Parameter.float(
    "factor",
    label=Text("Factor", "乘法系数"),
    default=2.0,
    min=0.0,
    max=10.0,
    step=0.1,
)
SDK_RESULT_OUTPUT = Output.image("result", label=Text("Result", "结果"))


def apply_pixel_multiplier(node_execution_context: NodeContext) -> None:
    """Scale the fixture pixels by the supplied factor and preserve the header.

    Args:
        node_execution_context: Execution context supplying inputs and parameters.
    """
    source_pixel_values, source_fits_header = fits_reader_callback(
        node_execution_context[SDK_IMAGE_INPUT]
    )
    fits_writer_callback(
        node_execution_context.output_path(SDK_RESULT_OUTPUT),
        source_pixel_values * node_execution_context[SDK_FACTOR_PARAMETER],
        source_fits_header,
    )


SDK_TRANSFORM_DEFINITION = NodeDefinition(
    "AstroPhotoSdkMultiply",
    Text("SDK Multiply", "SDK 像素乘法"),
    (SDK_RESULT_OUTPUT,),
    apply_pixel_multiplier,
    description=Text("Scale pixel values.", "按系数缩放像素值。"),
    inputs=(SDK_IMAGE_INPUT,),
    parameters=(SDK_FACTOR_PARAMETER,),
    execution=Batch(SDK_IMAGE_INPUT),
    components=(
        Slider(SDK_FACTOR_PARAMETER),
        Preview(SDK_IMAGE_INPUT, SDK_RESULT_OUTPUT, default=SDK_RESULT_OUTPUT),
    ),
)

SDK_EXAMPLE_BUNDLE = SoftwareBundle(
    "sdk",
    Text("SDK", "SDK"),
    Text("Development", "开发测试"),
    (SDK_SOURCE_DEFINITION, SDK_TRANSFORM_DEFINITION),
)
