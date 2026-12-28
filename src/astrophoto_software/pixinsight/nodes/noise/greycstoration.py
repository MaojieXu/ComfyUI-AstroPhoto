"""Smooth noise using anisotropic diffusion."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_greycstoration_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    diffusion_amplitude_value: Annotated[float, "amplitude"],
    number_of_iterations_value: Annotated[int, "number_of_iterations"],
    contour_preservation_value: Annotated[float, "contour_preservation"],
    diffusion_anisotropy_value: Annotated[float, "anisotropy"],
    noise_scale_value: Annotated[float, "noise_scale"],
    geometry_regularity_value: Annotated[float, "geometry_regularity"],
    is_fast_approximation_enabled: Annotated[bool, "fast_approximation"],
    is_coupled_channels_enabled: Annotated[bool, "coupled_channels"],
    diffusion_interpolation_method: Annotated[str, "interpolation"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind GREYCstoration parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        diffusion_amplitude_value: Amplitude.
        number_of_iterations_value: Iterations.
        contour_preservation_value: Contour preservation.
        diffusion_anisotropy_value: Anisotropy.
        noise_scale_value: Noise scale.
        geometry_regularity_value: Regularity.
        is_fast_approximation_enabled: Fast approximation.
        is_coupled_channels_enabled: Couple channels.
        diffusion_interpolation_method: Interpolation.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "GREYCstoration",
        is_mask_inverted=is_mask_inverted,
        amplitude=diffusion_amplitude_value,
        numberOfIterations=number_of_iterations_value,
        contourPreservation=contour_preservation_value,
        anisotropy=diffusion_anisotropy_value,
        noiseScale=noise_scale_value,
        geometryRegularity=geometry_regularity_value,
        fastApproximation=is_fast_approximation_enabled,
        coupledChannels=is_coupled_channels_enabled,
        interpolation={"Nearest": 0, "Bilinear": 1, "RungeKutta": 2}[diffusion_interpolation_method],
    )


PIXINSIGHT_GREYCSTORATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightGREYCstoration",
    title={"en": "PixInsight GREYCstoration", "zh": "PixInsight 扩散降噪"},
    category={"en": "Noise reduction", "zh": "降噪"},
    description={"en": "Smooth noise using anisotropic diffusion.", "zh": "使用各向异性扩散平滑噪声。"},
    search_aliases=["GREYCstoration"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("amplitude", "Amplitude", "幅度", 60.0, 0, 1000, 0.1),
        create_process_control("number_of_iterations", "Iterations", "迭代次数", 1, 1, 100, 1),
        create_process_control("contour_preservation", "Contour preservation", "轮廓保护", 0.7, 0, 2, 0.01),
        create_process_control("anisotropy", "Anisotropy", "各向异性", 0.3, 0, 1, 0.01),
        create_process_control("noise_scale", "Noise scale", "噪声尺度", 0.6, 0, 10, 0.1),
        create_process_control("geometry_regularity", "Regularity", "几何规则度", 1.1, 0, 10, 0.1),
        create_process_control("fast_approximation", "Fast approximation", "快速近似", True, is_advanced_control=True),
        create_process_control("coupled_channels", "Couple channels", "通道联动", True, is_advanced_control=True),
        create_process_control(
            "interpolation",
            "Interpolation",
            "插值",
            "Nearest",
            choice_option_values=("Nearest", "Bilinear", "RungeKutta"),
            is_advanced_control=True,
        ),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_greycstoration_node,
)
