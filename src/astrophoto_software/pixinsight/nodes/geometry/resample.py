"""Resample to an explicit width and height in pixels."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_resample_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    output_width_pixels: Annotated[int, "x_size"],
    output_height_pixels: Annotated[int, "y_size"],
    resampling_interpolation_method: Annotated[str, "interpolation"],
    clamping_threshold_value: Annotated[float, "clamping_threshold"],
    interpolation_smoothness_value: Annotated[float, "smoothness"],
    is_gamma_correction_enabled: Annotated[bool, "gamma_correction"],
) -> None:
    """Bind Resample parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        output_width_pixels: Width (px).
        output_height_pixels: Height (px).
        resampling_interpolation_method: Interpolation.
        clamping_threshold_value: Clamping threshold.
        interpolation_smoothness_value: Smoothness.
        is_gamma_correction_enabled: Gamma correction.
    """
    pixinsight_frame_adapter.run_view_process(
        "Resample",
        xSize=output_width_pixels,
        ySize=output_height_pixels,
        interpolation={
            "Auto": 9,
            "NearestNeighbor": 0,
            "Bilinear": 1,
            "BicubicSpline": 2,
            "BicubicBSpline": 3,
            "Lanczos3": 4,
            "Lanczos4": 5,
            "MitchellNetravaliFilter": 6,
            "CatmullRomSplineFilter": 7,
            "CubicBSplineFilter": 8,
        }[resampling_interpolation_method],
        clampingThreshold=clamping_threshold_value,
        smoothness=interpolation_smoothness_value,
        gammaCorrection=is_gamma_correction_enabled,
        noGUIMessages=True,
        mode=1,
    )


PIXINSIGHT_RESAMPLE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightResample",
    title={"en": "PixInsight Resample", "zh": "PixInsight 重采样"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Resample to an explicit width and height in pixels.", "zh": "按指定的目标宽度和高度重采样，单位为像素。"},
    search_aliases=["Resample"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("x_size", "Width (px)", "宽度（像素）", 1920, 1, 65535, 1),
        create_process_control("y_size", "Height (px)", "高度（像素）", 1080, 1, 65535, 1),
        create_process_control(
            "interpolation",
            "Interpolation",
            "插值方法",
            "Auto",
            choice_option_values=(
                "Auto",
                "NearestNeighbor",
                "Bilinear",
                "BicubicSpline",
                "BicubicBSpline",
                "Lanczos3",
                "Lanczos4",
                "MitchellNetravaliFilter",
                "CatmullRomSplineFilter",
                "CubicBSplineFilter",
            ),
        ),
        create_process_control("clamping_threshold", "Clamping threshold", "钳位阈值", 0.3, 0, 1, 0.01),
        create_process_control("smoothness", "Smoothness", "平滑度", 1.5, 1, 5, 0.1),
        create_process_control("gamma_correction", "Gamma correction", "伽马校正", False),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_resample_node,
)
