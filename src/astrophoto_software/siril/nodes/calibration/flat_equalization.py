"""Equalize the channels of a Bayer flat frame."""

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


def run_siril_flat_equalization_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
) -> None:
    """Build the Siril commands for flat equalization.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
    """
    siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command("grey_flat")


SIRIL_FLAT_EQUALIZATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilFlatEqualization",
    title={"en": "Siril Flat Equalization", "zh": "Siril 平场通道均衡"},
    category={"en": "Calibration", "zh": "图像校准"},
    description={"en": "Equalize the channels of a Bayer flat frame.", "zh": "均衡拜耳平场的各通道平均强度。"},
    search_aliases=["grey_flat"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Flat Equalization source (Input Image).", "zh": "平场通道均衡的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Flat Equalization result (Output Image).", "zh": "平场通道均衡的输出图像。"},
        ),
    },
    parameters=(BAYER_PATTERN_NAME_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_flat_equalization_node,
)
