"""Calibrate with the connected master bias, dark or flat frames."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

IS_BAYER_INPUT_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="cfa",
    title={"en": "Bayer image", "zh": "拜耳图像"},
    description={"en": "Enable for undemosaiced Bayer data only.", "zh": "仅未去马赛克的拜耳数据开启。"},
    default=False,
)

BAYER_PATTERN_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="pattern",
    title={"en": "Bayer pattern", "zh": "拜耳排列"},
    description={
        "en": "Match the actual sensor mosaic before processing.",
        "zh": "按输入图像的实际像素排列选择，裁剪后请重新确认。",
    },
    default="RGGB",
    options=("RGGB", "BGGR", "GRBG", "GBRG"),
)

USE_COLOR_INTERPOLATION_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="debayer",
    title={"en": "Debayer", "zh": "去马赛克"},
    description={"en": "Demosaic the calibrated Bayer image.", "zh": "仅适用于拜耳输入。"},
    default=False,
)

EQUALIZE_FLAT_CHANNELS_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="equalize",
    title={"en": "Equalize flat", "zh": "均衡平场"},
    description={"en": "Balance the Bayer channels of the connected master flat.", "zh": "仅用于连接平场的拜耳输入。"},
    default=False,
)

OPTIMIZE_DARK_FRAME_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="optimize",
    title={"en": "Optimize dark", "zh": "优化暗场"},
    description={"en": "Optimize subtraction using the connected master dark.", "zh": "仅在提供主暗场时可用。"},
    default=False,
)


def run_siril_sequence_calibration_node(
    siril_frame_adapter: SirilFrameAdapter,
    is_bayer_input: Annotated[bool, "cfa"],
    bayer_pattern_name: Annotated[str, "pattern"],
    use_color_interpolation: Annotated[bool, "debayer"],
    equalize_flat_channels: Annotated[bool, "equalize"],
    optimize_dark_frame: Annotated[bool, "optimize"],
) -> None:
    """Build the Siril commands for sequence calibration.

    Args:
        siril_frame_adapter: Commands for the current operation.
        is_bayer_input: Bayer image.
        bayer_pattern_name: Bayer pattern.
        use_color_interpolation: Debayer.
        equalize_flat_channels: Equalize flat.
        optimize_dark_frame: Optimize dark.
    """
    if is_bayer_input:
        siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    elif use_color_interpolation or equalize_flat_channels:
        raise ValueError("Bayer input required")
    siril_frame_adapter.run_frame_command(
        "calibrate",
        "frames_",
        "-prefix=result_",
        "-cfa" if is_bayer_input else None,
        "-debayer" if use_color_interpolation else None,
        "-equalize_cfa" if equalize_flat_channels else None,
        "-opt" if optimize_dark_frame else None,
    )


SIRIL_SEQUENCE_CALIBRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilSequenceCalibration",
    title={"en": "Siril Sequence Calibration", "zh": "Siril 序列校准"},
    category={"en": "Calibration", "zh": "图像校准"},
    description={
        "en": "Calibrate with the connected master bias, dark or flat frames.",
        "zh": "使用已连接的主偏置、主暗场或主平场校准，至少连接一项。",
    },
    search_aliases=["calibrate"],
    inputs={
        "sequence": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Input Sequence Path", "zh": "输入序列路径"},
            port_description_text={"en": "Sequence Calibration source (Input Sequence).", "zh": "序列校准的输入序列。"},
        ),
        "bias": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Bias Path", "zh": "主偏置帧路径"},
            port_description_text={"en": "Sequence Calibration source (Bias).", "zh": "序列校准的主偏置帧。"},
            is_port_required=False,
        ),
        "dark": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Dark Path", "zh": "主暗场路径"},
            port_description_text={"en": "Sequence Calibration source (Dark).", "zh": "序列校准的主暗场。"},
            is_port_required=False,
        ),
        "flat": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Flat Path", "zh": "主平场路径"},
            port_description_text={"en": "Sequence Calibration source (Flat).", "zh": "序列校准的主平场。"},
            is_port_required=False,
        ),
    },
    outputs={
        "sequence": FrameOutputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Output Sequence Path", "zh": "输出序列路径"},
            port_description_text={"en": "Sequence Calibration result (Output Sequence).", "zh": "序列校准的输出序列。"},
        ),
    },
    parameters=(
        IS_BAYER_INPUT_PARAMETER,
        BAYER_PATTERN_NAME_PARAMETER,
        USE_COLOR_INTERPOLATION_PARAMETER,
        EQUALIZE_FLAT_CHANNELS_PARAMETER,
        OPTIMIZE_DARK_FRAME_PARAMETER,
    ),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_sequence_calibration_node,
)
