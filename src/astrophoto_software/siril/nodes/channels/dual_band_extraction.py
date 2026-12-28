"""Extract narrowband signal directly from a Bayer mosaic."""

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

from ...adapter.driver import SirilFrameAdapter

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

RESAMPLING_TARGET_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="resample",
    title={"en": "Resampling", "zh": "重采样"},
    description={
        "en": "Upsample hydrogen, downsample oxygen or keep native sizes.",
        "zh": "ha 放大 Hα，oiii 缩小 OIII，none 保持原始尺寸。",
    },
    default="none",
    options=("none", "ha", "oiii"),
)


def run_siril_dual_band_extraction_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
    resampling_target_name: Annotated[str, "resample"],
) -> None:
    """Build the Siril commands for extract hα and oiii.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
        resampling_target_name: Resampling.
    """
    siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command(
        "extract_HaOIII", None if resampling_target_name == "none" else f"-resample={resampling_target_name}"
    )


SIRIL_DUAL_BAND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilDualBandExtraction",
    title={"en": "Siril Extract Hα and OIII", "zh": "Siril 提取 Hα 与 OIII"},
    category={"en": "Channels", "zh": "通道处理"},
    description={
        "en": "Extract narrowband signal directly from a Bayer mosaic.",
        "zh": "输入未经去马赛克的单通道拜耳图像，按实际排列提取信号。",
    },
    search_aliases=["extract_HaOIII"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Extract Hα and OIII source (Input Image).", "zh": "提取 Hα 与 OIII的输入图像。"},
        ),
    },
    outputs={
        "hydrogen": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Hydrogen Path", "zh": "氢α路径"},
            port_description_text={"en": "Extract Hα and OIII result (Hydrogen).", "zh": "提取 Hα 与 OIII的氢α。"},
        ),
        "oxygen": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Oxygen Path", "zh": "双电离氧路径"},
            port_description_text={"en": "Extract Hα and OIII result (Oxygen).", "zh": "提取 Hα 与 OIII的双电离氧。"},
        ),
    },
    parameters=(
        BAYER_PATTERN_NAME_PARAMETER,
        RESAMPLING_TARGET_NAME_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_dual_band_extraction_node,
)
