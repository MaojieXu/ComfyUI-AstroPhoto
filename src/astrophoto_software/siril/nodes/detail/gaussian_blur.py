"""Soften fine features with a Gaussian kernel."""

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


def run_siril_gaussian_blur_node(
    siril_frame_adapter: SirilFrameAdapter,
    filter_sigma_pixels: Annotated[float, "sigma"],
) -> None:
    """Build the Siril commands for gaussian blur.

    Args:
        siril_frame_adapter: Commands for the current operation.
        filter_sigma_pixels: Sigma (px).
    """
    siril_frame_adapter.run_frame_command("gauss", filter_sigma_pixels)


SIRIL_GAUSSIAN_BLUR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilGaussianBlur",
    title={"en": "Siril Gaussian Blur", "zh": "Siril 高斯模糊"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Soften fine features with a Gaussian kernel.", "zh": "平滑小尺度纹理。"},
    search_aliases=["gauss"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Gaussian Blur source (Input Image).", "zh": "高斯模糊的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Gaussian Blur result (Output Image).", "zh": "高斯模糊的输出图像。"},
        ),
    },
    parameters=(FILTER_SIGMA_PIXELS_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_gaussian_blur_node,
)
