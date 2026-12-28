"""Register the target to the reference frame using stars."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_star_alignment_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    star_detection_sensitivity: Annotated[float, "sensitivity"],
    structure_layers_value: Annotated[int, "structure_layers"],
    noise_layers_value: Annotated[int, "noise_layers"],
    hot_pixel_filter_radius_value: Annotated[int, "hot_pixel_filter_radius"],
    noise_reduction_filter_radius_value: Annotated[int, "noise_reduction_filter_radius"],
    pixel_interpolation_value: Annotated[str, "pixel_interpolation"],
    clamping_threshold_value: Annotated[float, "clamping_threshold"],
    is_distortion_correction_enabled: Annotated[bool, "distortion_correction"],
    ransac_tolerance_value: Annotated[float, "ransac_tolerance"],
    ransac_max_iterations_value: Annotated[int, "ransac_max_iterations"],
    is_use_triangles_enabled: Annotated[bool, "use_triangles"],
    max_stars_value: Annotated[int, "max_stars"],
) -> None:
    """Bind StarAlignment parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        star_detection_sensitivity: Sensitivity.
        structure_layers_value: Structure layers.
        noise_layers_value: Noise layers.
        hot_pixel_filter_radius_value: Hot pixel radius.
        noise_reduction_filter_radius_value: Noise reduction radius.
        pixel_interpolation_value: Interpolation.
        clamping_threshold_value: Clamping threshold.
        is_distortion_correction_enabled: Distortion correction.
        ransac_tolerance_value: RANSAC tolerance.
        ransac_max_iterations_value: Maximum iterations.
        is_use_triangles_enabled: Use triangles.
        max_stars_value: Maximum stars (0 = auto).
    """
    pixinsight_frame_adapter.run_view_process(
        "StarAlignment",
        sensitivity=star_detection_sensitivity,
        structureLayers=structure_layers_value,
        noiseLayers=noise_layers_value,
        hotPixelFilterRadius=hot_pixel_filter_radius_value,
        noiseReductionFilterRadius=noise_reduction_filter_radius_value,
        pixelInterpolation={
            "Auto": 10,
            "NearestNeighbor": 0,
            "Bilinear": 1,
            "BicubicSpline": 2,
            "BicubicBSpline": 3,
            "Lanczos3": 4,
            "Lanczos4": 5,
            "Lanczos5": 6,
        }[pixel_interpolation_value],
        clampingThreshold=clamping_threshold_value,
        distortionCorrection=is_distortion_correction_enabled,
        ransacTolerance=ransac_tolerance_value,
        ransacMaxIterations=ransac_max_iterations_value,
        useTriangles=is_use_triangles_enabled,
        maxStars=max_stars_value,
        referenceIsFile=False,
        generateDrizzleData=False,
        noGUIMessages=True,
    )


PIXINSIGHT_STAR_ALIGNMENT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightStarAlignment",
    title={"en": "PixInsight Star Alignment", "zh": "PixInsight 星点配准"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Register the target to the reference frame using stars.", "zh": "根据星点将目标图像配准到参考帧的尺寸。"},
    search_aliases=["StarAlignment"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "reference": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Reference path", "zh": "参考图像路径"}),
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("sensitivity", "Sensitivity", "灵敏度", 0.5, 0, 1, 0.01),
        create_process_control("structure_layers", "Structure layers", "结构层数", 5, 1, 8, 1),
        create_process_control("noise_layers", "Noise layers", "噪声层数", 0, 0, 4, 1),
        create_process_control("hot_pixel_filter_radius", "Hot pixel radius", "热像素滤波半径", 1, 0, 3, 1),
        create_process_control("noise_reduction_filter_radius", "Noise reduction radius", "降噪半径", 0, 0, 10, 1),
        create_process_control(
            "pixel_interpolation",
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
                "Lanczos5",
            ),
        ),
        create_process_control("clamping_threshold", "Clamping threshold", "钳位阈值", 0.3, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("distortion_correction", "Distortion correction", "畸变校正", False, is_advanced_control=True),
        create_process_control("ransac_tolerance", "RANSAC tolerance", "匹配容差", 2.0, 0.1, 10, 0.1, is_advanced_control=True),
        create_process_control(
            "ransac_max_iterations", "Maximum iterations", "最大迭代次数", 2000, 100, 10000, 1, is_advanced_control=True
        ),
        create_process_control("use_triangles", "Use triangles", "三角形匹配", False, is_advanced_control=True),
        create_process_control("max_stars", "Maximum stars (0 = auto)", "最多星数（0 为自动）", 0, 0, 100000, 1, is_advanced_control=True),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_star_alignment_node,
)
