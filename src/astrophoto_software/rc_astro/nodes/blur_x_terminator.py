"""Correct aberrations and sharpen a linear image before stretching."""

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

from ..adapter.driver import RcAstroFrameAdapter


def run_rc_astro_blur_x_terminator_node(
    frame_operation_adapter: RcAstroFrameAdapter,
    selected_model_version: Annotated[float, "model_version"],
    is_correction_only: Annotated[bool, "correct_only"],
    sharpen_stars_value: Annotated[float, "sharpen_stars"],
    adjust_star_halos_value: Annotated[float, "adjust_star_halos"],
    nonstellar_diameter_value: Annotated[float, "nonstellar_diameter"],
    is_auto_nonstellar_psf_enabled: Annotated[bool, "auto_nonstellar_psf"],
    sharpen_nonstellar_value: Annotated[float, "sharpen_nonstellar"],
    tile_overlap_fraction: Annotated[float, "overlap"],
) -> None:
    """Bind the native BlurXTerminator operation.

    Args:
        frame_operation_adapter: Current RC Astro frame.
        selected_model_version: Licensed version or zero for automatic selection.
        is_correction_only: Disable sharpening.
        sharpen_stars_value: Sharpen Stars.
        adjust_star_halos_value: Adjust Star Halos.
        nonstellar_diameter_value: PSF Diameter.
        is_auto_nonstellar_psf_enabled: Automatic PSF.
        sharpen_nonstellar_value: Sharpen Nonstellar.
        tile_overlap_fraction: Shared tile fraction.
    """
    if is_correction_only:
        frame_operation_adapter.bind_product_request("bxt", selected_model_version, correctOnlyMode=True, overlap=tile_overlap_fraction)
        return
    frame_operation_adapter.bind_product_request(
        "bxt",
        selected_model_version,
        ss=sharpen_stars_value,
        ash=adjust_star_halos_value,
        nsd=0.0 if is_auto_nonstellar_psf_enabled else nonstellar_diameter_value,
        ansp=is_auto_nonstellar_psf_enabled,
        sn=sharpen_nonstellar_value,
        overlap=tile_overlap_fraction,
    )


RC_ASTRO_BLUR_X_TERMINATOR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoRcAstroBlurXTerminator",
    title={"en": "RC Astro BlurXTerminator", "zh": "RC Astro BlurXTerminator 反卷积"},
    category={"en": "RC Astro", "zh": "RC Astro"},
    description={
        "en": "Correct aberrations and sharpen a linear image before stretching.",
        "zh": "在线性图像拉伸前校正像差，分别控制星点与非星点结构的锐化。",
    },
    search_aliases=["BXT", "BlurXTerminator", "反卷积"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "图像路径"})},
    outputs={"image": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "图像路径"})},
    parameters=(
        NodeParameterFactory.create_float_parameter(
            id="model_version",
            title={"en": "Model version", "zh": "模型版本"},
            description={"en": "Use 0 for the default. Check licensed versions in Software.", "zh": "0 使用默认模型。可用版本见软件管理。"},
            default=0.0,
            min=0.0,
            step=0.1,
            ui="number",
            advanced=True,
        ),
        NodeParameterFactory.create_boolean_parameter(
            id="correct_only",
            title={"en": "Correct only", "zh": "仅校正像差"},
            default=False,
            description={"en": "Ignore sharpening controls.", "zh": "仅校正像差，忽略锐化和星晕设置。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="sharpen_stars",
            title={"en": "Sharpen Stars", "zh": "星点锐化"},
            default=0.5,
            min=0,
            max=0.7,
            step=0.01,
            description={"en": "Amount of stellar sharpening.", "zh": "星点边缘过硬时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="adjust_star_halos",
            title={"en": "Adjust Star Halos", "zh": "星晕调整"},
            default=0,
            min=-0.5,
            max=0.5,
            step=0.01,
            description={"en": "Reduce or enlarge star halos.", "zh": "调整星点周围的光晕大小。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="nonstellar_diameter",
            title={"en": "PSF Diameter", "zh": "非星点 PSF 直径"},
            default=0,
            min=0,
            max=8,
            step=0.1,
            description={
                "en": "Manual nonstellar PSF diameter (must be 0.0 when auto-nonstellar-psf is true).",
                "zh": "关闭自动估计后设置，以像素为单位。",
            },
        ),
        NodeParameterFactory.create_boolean_parameter(
            id="auto_nonstellar_psf",
            title={"en": "Automatic PSF", "zh": "自动估计 PSF"},
            default=True,
            description={"en": "Estimate the nonstellar PSF automatically from stars in the image.", "zh": "使用图中星点估计非星点 PSF。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="sharpen_nonstellar",
            title={"en": "Sharpen Nonstellar", "zh": "非星点锐化"},
            default=0.5,
            min=0,
            max=1,
            step=0.01,
            description={"en": "Amount of nonstellar sharpening.", "zh": "细节出现伪影时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="overlap",
            title={"en": "Tile Overlap", "zh": "图块重叠比例"},
            default=0.2,
            min=0,
            max=0.5,
            step=0.01,
            advanced=True,
            description={"en": "Fractional overlap between adjacent tiles.", "zh": "增大图块重叠范围可减轻拼接痕迹，但耗时增加。"},
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_rc_astro_blur_x_terminator_node,
)
