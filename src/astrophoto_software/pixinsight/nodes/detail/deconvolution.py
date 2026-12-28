"""Restore detail with a parametric or motion PSF."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_deconvolution_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    deconvolution_algorithm_name: Annotated[str, "algorithm"],
    number_of_iterations_value: Annotated[int, "number_of_iterations"],
    is_use_regularization_enabled: Annotated[bool, "use_regularization"],
    noise_model_value: Annotated[str, "noise_model"],
    psf_mode_value: Annotated[str, "psf_mode"],
    psf_sigma_value: Annotated[float, "psf_sigma"],
    psf_shape_value: Annotated[float, "psf_shape"],
    psf_aspect_ratio_value: Annotated[float, "psf_aspect_ratio"],
    psf_rotation_angle_value: Annotated[float, "psf_rotation_angle"],
    psf_motion_length_value: Annotated[float, "psf_motion_length"],
    psf_motion_rotation_angle_value: Annotated[float, "psf_motion_rotation_angle"],
    is_deringing_enabled: Annotated[bool, "deringing"],
    deringing_dark_value: Annotated[float, "deringing_dark"],
    deringing_bright_value: Annotated[float, "deringing_bright"],
    is_to_luminance_enabled: Annotated[bool, "to_luminance"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind Deconvolution parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        deconvolution_algorithm_name: Algorithm.
        number_of_iterations_value: Iterations.
        is_use_regularization_enabled: Regularization.
        noise_model_value: Noise model.
        psf_mode_value: PSF model.
        psf_sigma_value: PSF sigma.
        psf_shape_value: PSF shape.
        psf_aspect_ratio_value: PSF aspect ratio.
        psf_rotation_angle_value: PSF angle.
        psf_motion_length_value: Motion length.
        psf_motion_rotation_angle_value: Motion angle.
        is_deringing_enabled: Deringing.
        deringing_dark_value: Dark protection.
        deringing_bright_value: Bright protection.
        is_to_luminance_enabled: Luminance.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "Deconvolution",
        is_mask_inverted=is_mask_inverted,
        algorithm={"RichardsonLucy": 0, "VanCittert": 1}[deconvolution_algorithm_name],
        numberOfIterations=number_of_iterations_value,
        useRegularization=is_use_regularization_enabled,
        noiseModel={"Gaussian": 0, "Poisson": 1}[noise_model_value],
        psfMode={"Parametric": 0, "MotionBlur": 1}[psf_mode_value],
        psfSigma=psf_sigma_value,
        psfShape=psf_shape_value,
        psfAspectRatio=psf_aspect_ratio_value,
        psfRotationAngle=psf_rotation_angle_value,
        psfMotionLength=psf_motion_length_value,
        psfMotionRotationAngle=psf_motion_rotation_angle_value,
        deringing=is_deringing_enabled,
        deringingDark=deringing_dark_value,
        deringingBright=deringing_bright_value,
        toLuminance=is_to_luminance_enabled,
    )


PIXINSIGHT_DECONVOLUTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightDeconvolution",
    title={"en": "PixInsight Deconvolution", "zh": "PixInsight 反卷积"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Restore detail with a parametric or motion PSF.", "zh": "使用参数化或运动模糊 PSF 恢复图像细节。"},
    search_aliases=["Deconvolution"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("algorithm", "Algorithm", "算法", "RichardsonLucy", choice_option_values=("RichardsonLucy", "VanCittert")),
        create_process_control("number_of_iterations", "Iterations", "迭代次数", 10, 1, 1000, 1),
        create_process_control("use_regularization", "Regularization", "正则化", True),
        create_process_control("noise_model", "Noise model", "噪声模型", "Gaussian", choice_option_values=("Gaussian", "Poisson")),
        create_process_control("psf_mode", "PSF model", "点扩散模型", "Parametric", choice_option_values=("Parametric", "MotionBlur")),
        create_process_control("psf_sigma", "PSF sigma", "PSF 标准差", 2.0, 0.1, 25, 0.01),
        create_process_control("psf_shape", "PSF shape", "PSF 形状", 2.0, 0.25, 6, 0.01, is_advanced_control=True),
        create_process_control("psf_aspect_ratio", "PSF aspect ratio", "PSF 轴比", 1.0, 0.01, 1, 0.01, is_advanced_control=True),
        create_process_control("psf_rotation_angle", "PSF angle", "PSF 旋转角度", 0.0, 0, 180, 0.1, is_advanced_control=True),
        create_process_control("psf_motion_length", "Motion length", "运动长度", 5.0, 0.1, 100, 0.1, is_advanced_control=True),
        create_process_control("psf_motion_rotation_angle", "Motion angle", "运动角度", 0.0, 0, 180, 0.1, is_advanced_control=True),
        create_process_control("deringing", "Deringing", "去振铃", False, is_advanced_control=True),
        create_process_control("deringing_dark", "Dark protection", "暗部保护", 0.1, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("deringing_bright", "Bright protection", "亮部保护", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("to_luminance", "Luminance", "处理亮度", True, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_deconvolution_node,
)
