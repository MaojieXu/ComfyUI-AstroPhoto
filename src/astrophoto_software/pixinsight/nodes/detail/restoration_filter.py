"""Restore blurred detail with Wiener or least-squares filtering."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_restoration_filter_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    restoration_algorithm_name: Annotated[str, "algorithm"],
    wiener_noise_ratio: Annotated[float, "k"],
    regularization_gamma_value: Annotated[float, "gamma"],
    restoration_blend_amount: Annotated[float, "amount"],
    is_linear_enabled: Annotated[bool, "linear"],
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
    """Bind RestorationFilter parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        restoration_algorithm_name: Algorithm.
        wiener_noise_ratio: Wiener K.
        regularization_gamma_value: Gamma.
        restoration_blend_amount: Amount.
        is_linear_enabled: Linear.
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
        "RestorationFilter",
        is_mask_inverted=is_mask_inverted,
        algorithm={"Wiener": 0, "ConstrainedLeastSquares": 1}[restoration_algorithm_name],
        K=wiener_noise_ratio,
        gamma=regularization_gamma_value,
        amount=restoration_blend_amount,
        linear=is_linear_enabled,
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


PIXINSIGHT_RESTORATION_FILTER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightRestorationFilter",
    title={"en": "PixInsight Restoration Filter", "zh": "PixInsight 恢复滤波"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Restore blurred detail with Wiener or least-squares filtering.", "zh": "使用维纳或约束最小二乘滤波恢复模糊细节。"},
    search_aliases=["RestorationFilter"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "algorithm", "Algorithm", "算法", "ConstrainedLeastSquares", choice_option_values=("Wiener", "ConstrainedLeastSquares")
        ),
        create_process_control("k", "Wiener K", "维纳系数", 0.0001, 0, 1, 0.00001),
        create_process_control("gamma", "Gamma", "正则化系数", 0.001, 0, 1, 0.00001),
        create_process_control("amount", "Amount", "强度", 1.0, 0, 1, 0.01),
        create_process_control("linear", "Linear", "线性处理", True),
        create_process_control("psf_mode", "PSF model", "点扩散模型", "Parametric", choice_option_values=("Parametric", "MotionBlur")),
        create_process_control("psf_sigma", "PSF sigma", "PSF 标准差", 2.0, 0.1, 25, 0.01, is_advanced_control=True),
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
    execute=run_pixinsight_restoration_filter_node,
)
