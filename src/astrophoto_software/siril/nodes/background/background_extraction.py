"""Subtract a polynomial or radial basis background model."""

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

BACKGROUND_MODEL_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="model",
    title={"en": "Model", "zh": "模型"},
    description={
        "en": "Start with a low-order polynomial for simple gradients. Use RBF for complex gradients.",
        "zh": "复杂梯度可选 RBF，简单梯度优先低阶多项式。",
    },
    default="RBF",
    options=("RBF", "polynomial"),
)

POLYNOMIAL_DEGREE_VALUE_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="degree",
    title={"en": "Degree", "zh": "多项式阶数"},
    description={"en": "Set the order of the polynomial background fit.", "zh": "仅多项式模式使用。"},
    default=1,
    min=1,
    max=4,
    step=1,
)

HORIZONTAL_SAMPLE_COUNT_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="samples",
    title={"en": "Samples", "zh": "每行采样数"},
    description={"en": "Check nebula coverage before increasing sampling density.", "zh": "增加采样密度前检查星云覆盖范围。"},
    default=20,
    min=2,
    max=100,
    step=1,
)

SAMPLE_REJECTION_TOLERANCE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="tolerance",
    title={"en": "Tolerance", "zh": "容差"},
    description={"en": "Control rejection of samples in bright regions.", "zh": "控制亮区采样剔除。"},
    default=1.0,
    min=0.01,
    max=10,
    step=0.01,
)

BACKGROUND_SMOOTHING_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="smooth",
    title={"en": "Smoothing", "zh": "平滑度"},
    description={"en": "Smooth the radial basis function model.", "zh": "仅 RBF 模式使用。"},
    default=0.5,
    min=0,
    max=1,
    step=0.01,
)

USE_SAMPLE_DITHERING_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="dither",
    title={"en": "Dither", "zh": "采样抖动"},
    description={
        "en": "Jitter sample positions to reduce regular pattern artifacts.",
        "zh": "轻微移动采样点以避免规则纹理干扰。",
    },
    default=False,
)


def run_siril_background_extraction_node(
    siril_frame_adapter: SirilFrameAdapter,
    background_model_name: Annotated[str, "model"],
    polynomial_degree_value: Annotated[int, "degree"],
    horizontal_sample_count: Annotated[int, "samples"],
    sample_rejection_tolerance: Annotated[float, "tolerance"],
    background_smoothing_value: Annotated[float, "smooth"],
    use_sample_dithering: Annotated[bool, "dither"],
) -> None:
    """Build the Siril commands for background extraction.

    Args:
        siril_frame_adapter: Commands for the current operation.
        background_model_name: Model.
        polynomial_degree_value: Degree.
        horizontal_sample_count: Samples.
        sample_rejection_tolerance: Tolerance.
        background_smoothing_value: Smoothing.
        use_sample_dithering: Dither.
    """
    siril_frame_adapter.run_frame_command(
        "subsky",
        "-rbf" if background_model_name == "RBF" else polynomial_degree_value,
        f"-samples={horizontal_sample_count}",
        f"-tolerance={sample_rejection_tolerance}",
        f"-smooth={background_smoothing_value}" if background_model_name == "RBF" else None,
        "-dither" if use_sample_dithering else None,
    )


SIRIL_BACKGROUND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilBackgroundExtraction",
    title={"en": "Siril Background Extraction", "zh": "Siril 背景提取"},
    category={"en": "Background", "zh": "背景处理"},
    description={"en": "Subtract a polynomial or radial basis background model.", "zh": "拟合并减去天空背景梯度。"},
    search_aliases=["subsky"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Background Extraction source (Input Image).", "zh": "背景提取的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Background Extraction result (Output Image).", "zh": "背景提取的输出图像。"},
        ),
    },
    parameters=(
        BACKGROUND_MODEL_NAME_PARAMETER,
        POLYNOMIAL_DEGREE_VALUE_PARAMETER,
        HORIZONTAL_SAMPLE_COUNT_PARAMETER,
        SAMPLE_REJECTION_TOLERANCE_PARAMETER,
        BACKGROUND_SMOOTHING_VALUE_PARAMETER,
        USE_SAMPLE_DITHERING_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_background_extraction_node,
)
