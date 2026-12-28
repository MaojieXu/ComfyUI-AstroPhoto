"""Change pixel dimensions by a scale factor."""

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

RESAMPLING_SCALE_FACTOR_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="factor",
    title={"en": "Scale", "zh": "缩放比例"},
    description={"en": "Use 0.5 to halve both dimensions.", "zh": "0.5 将宽高减半。"},
    default=0.5,
    min=0.01,
    max=5,
    step=0.01,
)

DISABLE_PIXEL_CLAMPING_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="noclamp",
    title={"en": "Disable clamping", "zh": "关闭截断"},
    description={"en": "Keep values outside the nominal range after interpolation.", "zh": "保留插值产生的越界数值。"},
    default=False,
)


def run_siril_resampling_node(
    siril_frame_adapter: SirilFrameAdapter,
    resampling_scale_factor: Annotated[float, "factor"],
    disable_pixel_clamping: Annotated[bool, "noclamp"],
) -> None:
    """Build the Siril commands for resample.

    Args:
        siril_frame_adapter: Commands for the current operation.
        resampling_scale_factor: Scale.
        disable_pixel_clamping: Disable clamping.
    """
    siril_frame_adapter.run_frame_command("resample", resampling_scale_factor, "-noclamp" if disable_pixel_clamping else None)


SIRIL_RESAMPLING_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilResampling",
    title={"en": "Siril Resample", "zh": "Siril 图像重采样"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Change pixel dimensions by a scale factor.", "zh": "按比例改变图像尺寸。"},
    search_aliases=["resample"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Resample source (Input Image).", "zh": "图像重采样的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Resample result (Output Image).", "zh": "图像重采样的输出图像。"},
        ),
    },
    parameters=(
        RESAMPLING_SCALE_FACTOR_PARAMETER,
        DISABLE_PIXEL_CLAMPING_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_resampling_node,
)
