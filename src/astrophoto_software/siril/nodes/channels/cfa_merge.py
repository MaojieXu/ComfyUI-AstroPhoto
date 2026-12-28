"""Rebuild a Bayer mosaic from its four sampling positions."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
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


def run_siril_cfa_merge_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
) -> None:
    """Build the Siril commands for cfa combination.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
    """
    siril_frame_adapter.run_frame_command("merge_cfa", "cfa0.fit", "cfa1.fit", "cfa2.fit", "cfa3.fit", bayer_pattern_name)


SIRIL_CFA_MERGE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilCfaMerge",
    title={"en": "Siril CFA Combination", "zh": "Siril CFA 通道合并"},
    category={"en": "Channels", "zh": "通道处理"},
    description={"en": "Rebuild a Bayer mosaic from its four sampling positions.", "zh": "按 CFA0 至 CFA3 顺序重建拜耳阵列。"},
    search_aliases=["merge_cfa"],
    inputs={
        "cfa0": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa0 Path", "zh": "CFA 0路径"},
            port_description_text={"en": "CFA Combination source (Cfa0).", "zh": "CFA 通道合并的CFA 0。"},
        ),
        "cfa1": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa1 Path", "zh": "CFA 1路径"},
            port_description_text={"en": "CFA Combination source (Cfa1).", "zh": "CFA 通道合并的CFA 1。"},
        ),
        "cfa2": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa2 Path", "zh": "CFA 2路径"},
            port_description_text={"en": "CFA Combination source (Cfa2).", "zh": "CFA 通道合并的CFA 2。"},
        ),
        "cfa3": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Cfa3 Path", "zh": "CFA 3路径"},
            port_description_text={"en": "CFA Combination source (Cfa3).", "zh": "CFA 通道合并的CFA 3。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "CFA Combination result (Output Image).", "zh": "CFA 通道合并的输出图像。"},
        ),
    },
    parameters=(BAYER_PATTERN_NAME_PARAMETER,),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_cfa_merge_node,
)
