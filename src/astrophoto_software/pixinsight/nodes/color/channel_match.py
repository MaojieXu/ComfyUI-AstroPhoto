"""Correct small RGB channel shifts and gain differences."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_channel_match_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    channel_r_offset_x_value: Annotated[float, "channel_roffset_x"],
    channel_r_offset_y_value: Annotated[float, "channel_roffset_y"],
    channel_r_gain_value: Annotated[float, "channel_rgain"],
    channel_g_offset_x_value: Annotated[float, "channel_goffset_x"],
    channel_g_offset_y_value: Annotated[float, "channel_goffset_y"],
    channel_g_gain_value: Annotated[float, "channel_ggain"],
    channel_b_offset_x_value: Annotated[float, "channel_boffset_x"],
    channel_b_offset_y_value: Annotated[float, "channel_boffset_y"],
    channel_b_gain_value: Annotated[float, "channel_bgain"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ChannelMatch parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        channel_r_offset_x_value: R OffsetX.
        channel_r_offset_y_value: R OffsetY.
        channel_r_gain_value: R Gain.
        channel_g_offset_x_value: G OffsetX.
        channel_g_offset_y_value: G OffsetY.
        channel_g_gain_value: G Gain.
        channel_b_offset_x_value: B OffsetX.
        channel_b_offset_y_value: B OffsetY.
        channel_b_gain_value: B Gain.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "ChannelMatch",
        is_mask_inverted=is_mask_inverted,
        channels=[
            [True, channel_r_offset_x_value, channel_r_offset_y_value, channel_r_gain_value],
            [True, channel_g_offset_x_value, channel_g_offset_y_value, channel_g_gain_value],
            [True, channel_b_offset_x_value, channel_b_offset_y_value, channel_b_gain_value],
        ],
    )


PIXINSIGHT_CHANNEL_MATCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightChannelMatch",
    title={"en": "PixInsight Channel Match", "zh": "PixInsight 通道对齐"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Correct small RGB channel shifts and gain differences.", "zh": "修正 RGB 通道的小幅偏移与增益差异。"},
    search_aliases=["ChannelMatch"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("channel_roffset_x", "R OffsetX", "R 水平偏移", 0.0, -100, 100, 0.01),
        create_process_control("channel_roffset_y", "R OffsetY", "R 垂直偏移", 0.0, -100, 100, 0.01),
        create_process_control("channel_rgain", "R Gain", "R 增益", 1.0, 0, 2, 0.001),
        create_process_control("channel_goffset_x", "G OffsetX", "G 水平偏移", 0.0, -100, 100, 0.01),
        create_process_control("channel_goffset_y", "G OffsetY", "G 垂直偏移", 0.0, -100, 100, 0.01),
        create_process_control("channel_ggain", "G Gain", "G 增益", 1.0, 0, 2, 0.001),
        create_process_control("channel_boffset_x", "B OffsetX", "B 水平偏移", 0.0, -100, 100, 0.01, is_advanced_control=True),
        create_process_control("channel_boffset_y", "B OffsetY", "B 垂直偏移", 0.0, -100, 100, 0.01, is_advanced_control=True),
        create_process_control("channel_bgain", "B Gain", "B 增益", 1.0, 0, 2, 0.001, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_channel_match_node,
)
