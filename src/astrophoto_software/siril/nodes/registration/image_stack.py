"""Integrate the supplied frames into a single image. Align light frames first."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

STACKING_METHOD_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="method",
    title={"en": "Method", "zh": "叠加方法"},
    description={
        "en": "Combine by mean, median, sum, minimum or maximum.",
        "zh": "mean 平均，median 中位数，其余为求和、最小或最大。",
    },
    default="mean",
    options=("mean", "median", "sum", "min", "max"),
)

PIXEL_REJECTION_METHOD_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="rejection",
    title={"en": "Rejection", "zh": "异常值剔除"},
    description={
        "en": "Use rejection only with mean stacking. Select none for very small sets.",
        "zh": "仅平均值叠加生效，样本很少时请选择 none。",
    },
    default="winsorized",
    options=("winsorized", "none", "sigma", "median", "percentile", "linear", "generalized", "mad"),
)

LOWER_REJECTION_LIMIT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="low",
    title={"en": "Low rejection", "zh": "低端阈值"},
    description={"en": "Reduce to reject more dark outliers.", "zh": "调低会排除更多偏暗像素。"},
    default=3.0,
    min=0,
    max=20,
    step=0.1,
)

UPPER_REJECTION_LIMIT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="high",
    title={"en": "High rejection", "zh": "高端阈值"},
    description={"en": "Reduce to reject more bright outliers.", "zh": "调低会排除更多偏亮像素。"},
    default=3.0,
    min=0,
    max=20,
    step=0.1,
)

INPUT_NORMALIZATION_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="normalization",
    title={"en": "Normalization", "zh": "输入归一化"},
    description={
        "en": "Try none for calibration frames or addscale for light frames.",
        "zh": "校准帧可选 none，亮场可选 addscale。",
    },
    default="addscale",
    options=("addscale", "none", "add", "mul", "mulscale"),
)

STACKING_WEIGHT_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="weight",
    title={"en": "Weight", "zh": "权重"},
    description={
        "en": "Use equal weights or weight a mean stack by noise.",
        "zh": "平均叠加可按噪声加权，缺少配准统计时使用等权。",
    },
    default="equal",
    options=("equal", "noise"),
)

NORMALIZE_OUTPUT_PIXELS_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="normalize",
    title={"en": "Normalize output", "zh": "输出归一化"},
    description={"en": "Normalize the resulting image after stacking.", "zh": "启用时将结果按输出范围归一化。"},
    default=False,
)


def run_siril_image_stack_node(
    siril_frame_adapter: SirilFrameAdapter,
    stacking_method_name: Annotated[str, "method"],
    pixel_rejection_method: Annotated[str, "rejection"],
    lower_rejection_limit: Annotated[float, "low"],
    upper_rejection_limit: Annotated[float, "high"],
    input_normalization_mode: Annotated[str, "normalization"],
    stacking_weight_mode: Annotated[str, "weight"],
    normalize_output_pixels: Annotated[bool, "normalize"],
) -> None:
    """Build the Siril commands for image stacking.

    Args:
        siril_frame_adapter: Commands for the current operation.
        stacking_method_name: Method.
        pixel_rejection_method: Rejection.
        lower_rejection_limit: Low rejection.
        upper_rejection_limit: High rejection.
        input_normalization_mode: Normalization.
        stacking_weight_mode: Weight.
        normalize_output_pixels: Normalize output.
    """
    image_stacking_options = []
    if stacking_method_name == "mean":
        image_stacking_options.append(pixel_rejection_method)
        if pixel_rejection_method != "none":
            image_stacking_options.extend((lower_rejection_limit, upper_rejection_limit))
        if stacking_weight_mode == "noise":
            image_stacking_options.append("-weight=noise")
    if stacking_method_name in ("mean", "median"):
        image_stacking_options.append("-nonorm" if input_normalization_mode == "none" else f"-norm={input_normalization_mode}")
    siril_frame_adapter.run_frame_command(
        "stack",
        "frames_",
        stacking_method_name,
        *image_stacking_options,
        "-output_norm" if normalize_output_pixels else None,
        "-32b",
        "-out=result.fit",
    )


SIRIL_IMAGE_STACK_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilImageStack",
    title={"en": "Siril Image Stacking", "zh": "Siril 图像叠加"},
    category={"en": "Registration and Stacking", "zh": "配准与叠加"},
    description={
        "en": "Integrate the supplied frames into a single image. Align light frames first.",
        "zh": "将输入成员整组叠加为一张图像，拍摄帧请先配准。",
    },
    search_aliases=["stack"],
    inputs={
        "sequence": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Input Sequence Path", "zh": "输入序列路径"},
            port_description_text={"en": "Image Stacking source (Input Sequence).", "zh": "图像叠加的输入序列。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Image Stacking result (Output Image).", "zh": "图像叠加的输出图像。"},
        ),
    },
    parameters=(
        STACKING_METHOD_NAME_PARAMETER,
        PIXEL_REJECTION_METHOD_PARAMETER,
        LOWER_REJECTION_LIMIT_PARAMETER,
        UPPER_REJECTION_LIMIT_PARAMETER,
        INPUT_NORMALIZATION_MODE_PARAMETER,
        STACKING_WEIGHT_MODE_PARAMETER,
        NORMALIZE_OUTPUT_PIXELS_PARAMETER,
    ),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_image_stack_node,
)
