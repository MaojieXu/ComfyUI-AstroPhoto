"""Crop around a relative center and rotate."""

from math import radians
from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_dynamic_crop_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    center_x_value: Annotated[float, "center_x"],
    center_y_value: Annotated[float, "center_y"],
    relative_crop_width: Annotated[float, "width"],
    relative_crop_height: Annotated[float, "height"],
    rotation_angle_degrees: Annotated[float, "angle"],
    crop_interpolation_method: Annotated[str, "interpolation"],
    clamping_threshold_value: Annotated[float, "clamping_threshold"],
    interpolation_smoothness_value: Annotated[float, "smoothness"],
    is_gamma_correction_enabled: Annotated[bool, "gamma_correction"],
) -> None:
    """Bind DynamicCrop parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        center_x_value: Center X.
        center_y_value: Center Y.
        relative_crop_width: Relative width.
        relative_crop_height: Relative height.
        rotation_angle_degrees: Angle (degrees).
        crop_interpolation_method: Interpolation.
        clamping_threshold_value: Clamping threshold.
        interpolation_smoothness_value: Smoothness.
        is_gamma_correction_enabled: Gamma correction.
    """
    pixinsight_frame_adapter.run_view_process(
        "DynamicCrop",
        centerX=center_x_value,
        centerY=center_y_value,
        width=relative_crop_width,
        height=relative_crop_height,
        angle=radians(rotation_angle_degrees),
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
        }[crop_interpolation_method],
        clampingThreshold=clamping_threshold_value,
        smoothness=interpolation_smoothness_value,
        gammaCorrection=is_gamma_correction_enabled,
        noGUIMessages=True,
    )


PIXINSIGHT_DYNAMIC_CROP_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightDynamicCrop",
    title={"en": "PixInsight Dynamic Crop", "zh": "PixInsight 动态裁剪"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Crop around a relative center and rotate.", "zh": "以原图比例指定中心、宽高和旋转角度。"},
    search_aliases=["DynamicCrop"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("center_x", "Center X", "水平中心", 0.5, 0, 1, 0.001),
        create_process_control("center_y", "Center Y", "垂直中心", 0.5, 0, 1, 0.001),
        create_process_control("width", "Relative width", "宽度比例", 1.0, 0.001, 1, 0.001),
        create_process_control("height", "Relative height", "高度比例", 1.0, 0.001, 1, 0.001),
        create_process_control("angle", "Angle (degrees)", "角度（度）", 0.0, -180, 180, 0.1),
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
        create_process_control("clamping_threshold", "Clamping threshold", "钳位阈值", 0.3, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("smoothness", "Smoothness", "平滑度", 1.5, 1, 5, 0.1, is_advanced_control=True),
        create_process_control("gamma_correction", "Gamma correction", "伽马校正", False, is_advanced_control=True),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_dynamic_crop_node,
)
