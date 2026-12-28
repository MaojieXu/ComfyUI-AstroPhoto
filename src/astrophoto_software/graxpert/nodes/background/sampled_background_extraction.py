"""Fit GraXpert backgrounds from user-selected source coordinates."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FramePointSelectionDefinition,
    FramePreviewPolicy,
    LocalizedTextValue,
    NodeParameterFactory,
    SamplingPointValues,
    create_frame_definition,
)

from ...adapter.driver import GraXpertFrameAdapter
from .controls import BACKGROUND_CORRECTION_CONTROL, BACKGROUND_OUTPUT_PORTS, BACKGROUND_SMOOTHING_CONTROL

BACKGROUND_INTERPOLATION_CONTROL = NodeParameterFactory.create_choice_parameter(
    id="interpolation",
    title={"en": "Interpolation", "zh": "插值算法"},
    default="RBF",
    options=("RBF", "Kriging", "Splines"),
    description={
        "en": "Fit radial basis functions, kriging or splines through the samples.",
        "zh": "选择径向基函数、克里金或样条插值拟合背景。",
    },
)


def run_sampled_background_extraction_node(
    frame_operation_adapter: GraXpertFrameAdapter,
    background_interpolation_method: Annotated[str, "interpolation"],
    background_correction_method: Annotated[str, "correction"],
    background_smoothing_strength: Annotated[float, "smoothing"],
    background_sample_points: Annotated[SamplingPointValues | None, "background_points"],
    sample_radius_pixels: Annotated[int, "sample_size"],
    radial_basis_kernel: Annotated[str, "rbf_kernel"],
    background_spline_order: Annotated[int, "spline_order"],
) -> None:
    """Serialize only official sampling fields into private preferences.

    Args:
        frame_operation_adapter: Current frame.
        background_interpolation_method: Native interpolation choice.
        background_correction_method: Subtraction or division.
        background_smoothing_strength: Fit smoothing.
        background_sample_points: Input pixel coordinates.
        sample_radius_pixels: Sample size argument.
        radial_basis_kernel: RBF kernel.
        background_spline_order: Spline degree.
    """
    if not background_sample_points:
        raise ValueError("Select background points on the input image in the Inspector")
    background_sample_preferences = {
        "background_points": background_sample_points,
        "sample_size": sample_radius_pixels,
        "interpol_type_option": background_interpolation_method,
    }
    if background_interpolation_method == "RBF":
        background_sample_preferences["RBF_kernel"] = radial_basis_kernel
    elif background_interpolation_method == "Splines":
        if len(set(background_sample_points)) < (background_spline_order + 1) ** 2:
            raise ValueError("Select more distinct background points or reduce the spline order")
        background_sample_preferences["spline_order"] = background_spline_order
    frame_operation_adapter.run_frame_command(
        "background-extraction",
        interpolation=background_interpolation_method,
        correction=background_correction_method,
        smoothing=background_smoothing_strength,
        background_sample_preferences=background_sample_preferences,
    )


SAMPLED_BACKGROUND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoGraXpertSampledBackgroundExtraction",
    title={"en": "GraXpert Sampled Background Extraction", "zh": "GraXpert 采样点背景提取"},
    category={"en": "Background", "zh": "背景处理"},
    description={
        "en": "Place samples on empty sky in the input view. Batch frames must share dimensions and alignment.",
        "zh": "在输入图像的空白天空处选择采样点。批量处理时请使用同尺寸且已对齐的图像。",
    },
    search_aliases=["RBF", "Kriging", "Splines", "背景拟合", "采样点"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "输入图像路径"})},
    outputs=BACKGROUND_OUTPUT_PORTS,
    parameters=(
        BACKGROUND_INTERPOLATION_CONTROL,
        BACKGROUND_CORRECTION_CONTROL,
        BACKGROUND_SMOOTHING_CONTROL,
        FramePointSelectionDefinition(
            "background_points",
            "image",
            LocalizedTextValue("Background samples", "背景采样点"),
            LocalizedTextValue("Avoid stars and nebulosity.", "选择没有星点和星云的天空区域。"),
        ),
        NodeParameterFactory.create_integer_parameter(
            id="sample_size",
            title={"en": "Sample size", "zh": "采样区域大小"},
            default=25,
            min=1,
            description={"en": "Size of each background sample in pixels.", "zh": "每个采样区域的大小，单位为像素。"},
        ),
        NodeParameterFactory.create_choice_parameter(
            id="rbf_kernel",
            title={"en": "RBF kernel", "zh": "径向基函数"},
            default="thin_plate",
            options=("thin_plate", "multiquadric", "inverse", "gaussian", "linear", "cubic", "quintic"),
            visible_when=(BACKGROUND_INTERPOLATION_CONTROL, ("RBF",)),
            description={"en": "Set the radial basis function used for fitting.", "zh": "选择径向基函数的拟合核。"},
        ),
        NodeParameterFactory.create_integer_parameter(
            id="spline_order",
            title={"en": "Spline order", "zh": "样条阶数"},
            default=3,
            min=1,
            max=5,
            visible_when=(BACKGROUND_INTERPOLATION_CONTROL, ("Splines",)),
            description={"en": "Higher orders need more sample points.", "zh": "阶数越高，需要的采样点越多。"},
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_sampled_background_extraction_node,
)
