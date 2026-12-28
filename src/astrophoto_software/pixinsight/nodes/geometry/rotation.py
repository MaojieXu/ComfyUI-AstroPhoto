"""Rotate by an angle in degrees."""

from math import radians
from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_rotation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    rotation_angle_degrees: Annotated[float, "angle"],
    is_optimize_fast_enabled: Annotated[bool, "optimize_fast"],
    rotation_interpolation_method: Annotated[str, "interpolation"],
    clamping_threshold_value: Annotated[float, "clamping_threshold"],
    interpolation_smoothness_value: Annotated[float, "smoothness"],
    is_gamma_correction_enabled: Annotated[bool, "gamma_correction"],
) -> None:
    """Bind Rotation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        rotation_angle_degrees: Angle (degrees).
        is_optimize_fast_enabled: Optimize right angles.
        rotation_interpolation_method: Interpolation.
        clamping_threshold_value: Clamping threshold.
        interpolation_smoothness_value: Smoothness.
        is_gamma_correction_enabled: Gamma correction.
    """
    pixinsight_frame_adapter.run_view_process(
        "Rotation",
        angle=radians(rotation_angle_degrees),
        optimizeFast=is_optimize_fast_enabled,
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
        }[rotation_interpolation_method],
        clampingThreshold=clamping_threshold_value,
        smoothness=interpolation_smoothness_value,
        gammaCorrection=is_gamma_correction_enabled,
        noGUIMessages=True,
    )


PIXINSIGHT_ROTATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightRotation",
    title={"en": "PixInsight Rotation", "zh": "PixInsight 旋转"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Rotate by an angle in degrees.", "zh": "按角度旋转图像，结果尺寸由 PixInsight 决定。"},
    search_aliases=["Rotation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("angle", "Angle (degrees)", "角度（度）", 0.0, -180, 180, 0.1),
        create_process_control("optimize_fast", "Optimize right angles", "优化直角旋转", True),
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
    execute=run_pixinsight_rotation_node,
)
