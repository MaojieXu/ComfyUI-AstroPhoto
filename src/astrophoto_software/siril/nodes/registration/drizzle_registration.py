"""Align deep-sky frames to one reference and return the transformed sequence."""

from typing import Annotated

from astrophoto.nodes import (
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

REFERENCE_FRAME_NUMBER_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="reference",
    title={"en": "Reference frame", "zh": "参考帧"},
    description={
        "en": "Choose a one-based frame number or zero for automatic two-pass selection.",
        "zh": "从 1 开始，0 表示由 Siril 两阶段自动选择。",
    },
    default=1,
    min=0,
    max=1000000,
    step=1,
)

REGISTRATION_TRANSFORM_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="transform",
    title={"en": "Transformation", "zh": "变换模型"},
    description={
        "en": "Use shift for translation alone. Use similarity for rotation and uniform scaling.",
        "zh": "仅平移时选择 shift，存在旋转或缩放时选更完整的模型。",
    },
    default="homography",
    options=("homography", "affine", "similarity", "shift"),
)

MINIMUM_STAR_PAIRS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="pairs",
    title={"en": "Minimum pairs", "zh": "最少星对"},
    description={"en": "Require more matching stars to reject weak alignments.", "zh": "提高门槛可排除匹配不充分的图像。"},
    default=10,
    min=4,
    max=2000,
    step=1,
)

MAXIMUM_STAR_COUNT_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="stars",
    title={"en": "Maximum stars", "zh": "最大星数"},
    description={
        "en": "More stars can improve accuracy at additional processing cost.",
        "zh": "增加可能提高精度，也会增加耗时。",
    },
    default=500,
    min=100,
    max=2000,
    step=1,
)

REGISTRATION_SCALE_FACTOR_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="scale",
    title={"en": "Scale", "zh": "输出倍率"},
    description={
        "en": "Doubling both dimensions quadruples the output pixel count.",
        "zh": "宽高同时缩放，倍率翻倍会使像素数增至四倍。",
    },
    default=2.0,
    min=0.1,
    max=3,
    step=0.1,
)

DRIZZLE_PIXEL_FRACTION_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="pixfrac",
    title={"en": "Pixel fraction", "zh": "像素覆盖比例"},
    description={"en": "Smaller footprints require more frames for full coverage.", "zh": "较小的值需要更多帧覆盖。"},
    default=1.0,
    min=0.01,
    max=1,
    step=0.01,
)

DRIZZLE_KERNEL_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="kernel",
    title={"en": "Kernel", "zh": "重建核"},
    description={"en": "Select the reconstruction kernel for drizzle integration.", "zh": "选择 Drizzle 重建核。"},
    default="square",
    options=("square", "point", "turbo", "gaussian", "lanczos2", "lanczos3"),
)


def run_siril_drizzle_registration_node(
    siril_frame_adapter: SirilFrameAdapter,
    reference_frame_number: Annotated[int, "reference"],
    registration_transform_name: Annotated[str, "transform"],
    minimum_star_pairs: Annotated[int, "pairs"],
    maximum_star_count: Annotated[int, "stars"],
    registration_scale_factor: Annotated[float, "scale"],
    drizzle_pixel_fraction: Annotated[float, "pixfrac"],
    drizzle_kernel_name: Annotated[str, "kernel"],
) -> None:
    """Build the Siril commands for drizzle registration.

    Args:
        siril_frame_adapter: Commands for the current operation.
        reference_frame_number: Reference frame.
        registration_transform_name: Transformation.
        minimum_star_pairs: Minimum pairs.
        maximum_star_count: Maximum stars.
        registration_scale_factor: Scale.
        drizzle_pixel_fraction: Pixel fraction.
        drizzle_kernel_name: Kernel.
    """
    star_alignment_options = (
        f"-transf={registration_transform_name}",
        f"-minpairs={minimum_star_pairs}",
        f"-maxstars={maximum_star_count}",
        "-nostarlist",
    )
    image_resampling_options = (
        "-prefix=result_",
        f"-scale={registration_scale_factor}",
        "-drizzle",
        f"-pixfrac={drizzle_pixel_fraction}",
        f"-kernel={drizzle_kernel_name}",
    )
    if reference_frame_number:
        siril_frame_adapter.run_frame_command("setref", "frames_", reference_frame_number)
        siril_frame_adapter.run_frame_command("register", "frames_", *star_alignment_options, *image_resampling_options)
    else:
        siril_frame_adapter.run_frame_command("register", "frames_", "-2pass", *star_alignment_options)
        siril_frame_adapter.run_frame_command("seqapplyreg", "frames_", *image_resampling_options)


SIRIL_DRIZZLE_REGISTRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilDrizzleRegistration",
    title={"en": "Siril Drizzle Registration", "zh": "Siril Drizzle 配准"},
    category={"en": "Registration and Stacking", "zh": "配准与叠加"},
    description={
        "en": "Align deep-sky frames to one reference and return the transformed sequence.",
        "zh": "以共同参考帧配准深空序列，输出变换后的全部成员。",
    },
    search_aliases=["register", "seqapplyreg"],
    inputs={
        "sequence": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Input Sequence Path", "zh": "输入序列路径"},
            port_description_text={"en": "Drizzle Registration source (Input Sequence).", "zh": "Drizzle 配准的输入序列。"},
        ),
    },
    outputs={
        "sequence": FrameOutputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Output Sequence Path", "zh": "输出序列路径"},
            port_description_text={"en": "Drizzle Registration result (Output Sequence).", "zh": "Drizzle 配准的输出序列。"},
        ),
    },
    parameters=(
        REFERENCE_FRAME_NUMBER_PARAMETER,
        REGISTRATION_TRANSFORM_NAME_PARAMETER,
        MINIMUM_STAR_PAIRS_PARAMETER,
        MAXIMUM_STAR_COUNT_PARAMETER,
        REGISTRATION_SCALE_FACTOR_PARAMETER,
        DRIZZLE_PIXEL_FRACTION_PARAMETER,
        DRIZZLE_KERNEL_NAME_PARAMETER,
    ),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_drizzle_registration_node,
)
