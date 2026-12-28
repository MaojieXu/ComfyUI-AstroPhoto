"""Configure the native sample-free background estimator."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FramePreviewPolicy,
    LocalizedTextValue,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import GraXpertFrameAdapter
from .controls import BACKGROUND_CORRECTION_CONTROL, BACKGROUND_OUTPUT_PORTS

STRUCTURE_PROTECTION_GROUP = LocalizedTextValue("Structure protection", "结构保护")
STRUCTURE_PROTECTION_CONTROL = NodeParameterFactory.create_boolean_parameter(
    id="protect",
    title={"en": "Protect structures", "zh": "保护天体结构"},
    default=True,
    group=STRUCTURE_PROTECTION_GROUP,
    description={"en": "Reduce the contribution of detected structures to the background.", "zh": "减少天体结构对背景模型的影响。"},
)


def run_sample_free_background_extraction_node(
    frame_operation_adapter: GraXpertFrameAdapter,
    background_correction_method: Annotated[str, "correction"],
    background_model_scale: Annotated[float, "scale"],
    background_model_smoothness: Annotated[float, "smoothness"],
    is_protection_enabled: Annotated[bool, "protect"],
    structure_protection_threshold: Annotated[float, "protect_threshold"],
    structure_protection_amount: Annotated[float, "protect_amount"],
    is_simplified_mode: Annotated[bool, "simplified"],
    background_polynomial_degree: Annotated[int, "degree"],
    background_downsampling_factor: Annotated[str, "downsample"],
) -> None:
    """Use packaged estimation without user sampling.

    Args:
        frame_operation_adapter: Current frame.
        background_correction_method: Native correction.
        background_model_scale: Spatial scale.
        background_model_smoothness: Native smoothness.
        is_protection_enabled: Preserve structures.
        structure_protection_threshold: Detection threshold.
        structure_protection_amount: Protection strength.
        is_simplified_mode: Use simplified fit.
        background_polynomial_degree: Fit order.
        background_downsampling_factor: Native reduction factor.
    """
    frame_operation_adapter.run_frame_command(
        "background-extraction",
        interpolation="sample_free",
        correction=background_correction_method,
        sample_free_scale=background_model_scale,
        sample_free_smoothness=background_model_smoothness,
        sample_free_protect=is_protection_enabled,
        sample_free_protect_threshold=structure_protection_threshold,
        sample_free_protect_amount=structure_protection_amount,
        sample_free_simplified=is_simplified_mode,
        sample_free_degree=background_polynomial_degree,
        sample_free_downsample=background_downsampling_factor,
    )


SAMPLE_FREE_BACKGROUND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoGraXpertSampleFreeBackgroundExtraction",
    title={"en": "GraXpert Sample-Free Background Extraction", "zh": "GraXpert 无采样背景提取"},
    category={"en": "Background", "zh": "背景处理"},
    description={
        "en": "Model gradients without placing samples using GraXpert's bundled estimator.",
        "zh": "使用软件自带的模型估算背景，无需手动选择采样点。",
    },
    search_aliases=["Sample Free", "无采样点", "无采样背景校正"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "输入图像路径"})},
    outputs=BACKGROUND_OUTPUT_PORTS,
    parameters=(
        BACKGROUND_CORRECTION_CONTROL,
        NodeParameterFactory.create_float_parameter(
            id="scale",
            title={"en": "Model scale", "zh": "模型尺度"},
            default=5.0,
            min=1.0,
            max=10.0,
            step=0.1,
            description={"en": "Set the spatial scale of the background estimate.", "zh": "调整背景估计的空间尺度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="smoothness",
            title={"en": "Smoothness", "zh": "背景平滑度"},
            default=1.0,
            min=0.0,
            step=0.1,
            description={"en": "Smooth the background estimate.", "zh": "控制背景模型的平滑程度。"},
        ),
        STRUCTURE_PROTECTION_CONTROL,
        NodeParameterFactory.create_float_parameter(
            id="protect_threshold",
            title={"en": "Threshold", "zh": "保护阈值"},
            default=0.05,
            min=0.0,
            max=1.0,
            description={"en": "Set the detection threshold for protected structures.", "zh": "决定哪些结构需要保护。"},
            group=STRUCTURE_PROTECTION_GROUP,
            visible_when=(STRUCTURE_PROTECTION_CONTROL, (True,)),
        ),
        NodeParameterFactory.create_float_parameter(
            id="protect_amount",
            title={"en": "Amount", "zh": "保护强度"},
            default=0.5,
            min=0.0,
            max=1.0,
            description={"en": "Adjust protection of detected structures.", "zh": "调整对已识别结构的保护程度。"},
            group=STRUCTURE_PROTECTION_GROUP,
            visible_when=(STRUCTURE_PROTECTION_CONTROL, (True,)),
        ),
        NodeParameterFactory.create_boolean_parameter(
            id="simplified",
            title={"en": "Simplified fit", "zh": "简化模式"},
            default=True,
            advanced=True,
            description={"en": "Use GraXpert's simplified model.", "zh": "使用 GraXpert 的简化模型。"},
        ),
        NodeParameterFactory.create_integer_parameter(
            id="degree",
            title={"en": "Polynomial degree", "zh": "拟合阶数"},
            default=1,
            min=1,
            max=6,
            advanced=True,
            description={"en": "Set the polynomial order for fitting.", "zh": "设置背景拟合多项式的阶数。"},
        ),
        NodeParameterFactory.create_choice_parameter(
            id="downsample",
            title={"en": "Downsampling", "zh": "降采样倍数"},
            default="4",
            options=("1", "2", "4", "8"),
            advanced=True,
            description={
                "en": "Reduce working resolution for background estimation.",
                "zh": "降低背景估计的工作分辨率，输出尺寸保持不变。",
            },
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_sample_free_background_extraction_node,
)
