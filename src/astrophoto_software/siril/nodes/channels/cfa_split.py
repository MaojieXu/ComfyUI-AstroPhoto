"""Separate the four sampling positions of a Bayer mosaic."""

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


def run_siril_cfa_split_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
) -> None:
    """Build the Siril commands for cfa separation.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
    """
    siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command("split_cfa")


SIRIL_CFA_SPLIT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilCfaSplit",
    title={"en": "Siril CFA Separation", "zh": "Siril CFA 通道分离"},
    category={"en": "Channels", "zh": "通道处理"},
    description={"en": "Separate the four sampling positions of a Bayer mosaic.", "zh": "按拜耳阵列采样位置拆出四个单色分量。"},
    search_aliases=["split_cfa"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "CFA Separation source (Input Image).", "zh": "CFA 通道分离的输入图像。"},
        ),
    },
    outputs={
        "cfa0": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa0 Path", "zh": "CFA 0路径"},
            port_description_text={"en": "CFA Separation result (Cfa0).", "zh": "CFA 通道分离的CFA 0。"},
        ),
        "cfa1": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa1 Path", "zh": "CFA 1路径"},
            port_description_text={"en": "CFA Separation result (Cfa1).", "zh": "CFA 通道分离的CFA 1。"},
        ),
        "cfa2": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa2 Path", "zh": "CFA 2路径"},
            port_description_text={"en": "CFA Separation result (Cfa2).", "zh": "CFA 通道分离的CFA 2。"},
        ),
        "cfa3": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa3 Path", "zh": "CFA 3路径"},
            port_description_text={"en": "CFA Separation result (Cfa3).", "zh": "CFA 通道分离的CFA 3。"},
        ),
    },
    parameters=(BAYER_PATTERN_NAME_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_cfa_split_node,
)
