"""Enhance edges with a Gaussian unsharp mask."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

FILTER_SIGMA_PIXELS_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="sigma",
    title={"en": "Sigma (px)", "zh": "标准差（像素）"},
    description={"en": "Raise to affect broader features.", "zh": "调大以作用于更大尺度的细节。"},
    default=1.0,
    min=0.01,
    max=100,
    step=0.01,
)

SHARPENING_STRENGTH_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="amount",
    title={"en": "Amount", "zh": "锐化强度"},
    description={"en": "Increase gradually and inspect bright star edges for halos.", "zh": "逐步调高，观察星点边缘。"},
    default=0.5,
    min=0,
    max=5,
    step=0.05,
)


def run_siril_unsharp_mask_node(
    siril_frame_adapter: SirilFrameAdapter,
    filter_sigma_pixels: Annotated[float, "sigma"],
    sharpening_strength_value: Annotated[float, "amount"],
) -> None:
    """Build the Siril commands for unsharp mask.

    Args:
        siril_frame_adapter: Commands for the current operation.
        filter_sigma_pixels: Sigma (px).
        sharpening_strength_value: Amount.
    """
    siril_frame_adapter.run_frame_command("unsharp", filter_sigma_pixels, sharpening_strength_value)


SIRIL_UNSHARP_MASK_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilUnsharpMask",
    title={"en": "Siril Unsharp Mask", "zh": "Siril 非锐化遮罩"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Enhance edges with a Gaussian unsharp mask.", "zh": "增强边缘，过强会产生光晕。"},
    search_aliases=["unsharp"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Unsharp Mask source (Input Image).", "zh": "非锐化遮罩的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Unsharp Mask result (Output Image).", "zh": "非锐化遮罩的输出图像。"},
        ),
    },
    parameters=(
        FILTER_SIGMA_PIXELS_PARAMETER,
        SHARPENING_STRENGTH_VALUE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_unsharp_mask_node,
)
