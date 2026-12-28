"""Smooth noise while retaining edges."""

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

USE_GUIDED_FILTER_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="guided",
    title={"en": "Guided filter", "zh": "引导滤波"},
    description={"en": "Use a guided filter instead of the default bilateral filter.", "zh": "关闭时使用双边滤波。"},
    default=False,
)

FILTER_DIAMETER_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="diameter",
    title={"en": "Diameter", "zh": "直径（像素）"},
    description={"en": "Wider neighborhoods increase processing time.", "zh": "大直径会显著增加计算量。"},
    default=3,
    min=1,
    max=51,
    step=2,
)

INTENSITY_SIGMA_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="intensity",
    title={"en": "Intensity sigma", "zh": "强度标准差"},
    description={"en": "Increase to smooth across larger intensity differences.", "zh": "调大允许跨越更多亮度差异。"},
    default=0.05,
    min=0.001,
    max=1,
    step=0.001,
)

SPATIAL_SIGMA_PIXELS_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="spatial",
    title={"en": "Spatial sigma", "zh": "空间标准差"},
    description={"en": "Increase to give distant neighbors more influence.", "zh": "调大扩大邻域影响。"},
    default=3.0,
    min=0.1,
    max=50,
    step=0.1,
)

FILTER_BLEND_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="modulation",
    title={"en": "Strength", "zh": "处理强度"},
    description={"en": "Lower to keep more of the original image.", "zh": "调低以保留更多原始图像。"},
    default=1.0,
    min=0,
    max=1,
    step=0.01,
)


def run_siril_edge_filter_node(
    siril_frame_adapter: SirilFrameAdapter,
    use_guided_filter: Annotated[bool, "guided"],
    filter_diameter_pixels: Annotated[int, "diameter"],
    intensity_sigma_value: Annotated[float, "intensity"],
    spatial_sigma_pixels: Annotated[float, "spatial"],
    filter_blend_weight: Annotated[float, "modulation"],
) -> None:
    """Build the Siril commands for edge preserving filter.

    Args:
        siril_frame_adapter: Commands for the current operation.
        use_guided_filter: Guided filter.
        filter_diameter_pixels: Diameter.
        intensity_sigma_value: Intensity sigma.
        spatial_sigma_pixels: Spatial sigma.
        filter_blend_weight: Strength.
    """
    siril_frame_adapter.run_frame_command(
        "epf",
        "-guided" if use_guided_filter else None,
        f"-d={filter_diameter_pixels}",
        f"-si={intensity_sigma_value}",
        f"-ss={spatial_sigma_pixels}",
        f"-mod={filter_blend_weight}",
    )


SIRIL_EDGE_FILTER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilEdgeFilter",
    title={"en": "Siril Edge Preserving Filter", "zh": "Siril 边缘保持滤波"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Smooth noise while retaining edges.", "zh": "保留边缘的同时平滑噪声。"},
    search_aliases=["epf"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Edge Preserving Filter source (Input Image).", "zh": "边缘保持滤波的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Edge Preserving Filter result (Output Image).", "zh": "边缘保持滤波的输出图像。"},
        ),
    },
    parameters=(
        USE_GUIDED_FILTER_PARAMETER,
        FILTER_DIAMETER_PIXELS_PARAMETER,
        INTENSITY_SIGMA_VALUE_PARAMETER,
        SPATIAL_SIGMA_PIXELS_PARAMETER,
        FILTER_BLEND_WEIGHT_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_edge_filter_node,
)
