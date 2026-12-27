"""Combine image and sequence references without copying frames."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    ResourceNodeContext,
    create_frame_definition,
)


def run_merge_sequence_node(
    resource_node_context: ResourceNodeContext,
    image_input_group: Annotated[dict[str, object], "files"],
    sequence_input_group: Annotated[dict[str, object], "folders"],
) -> object:
    """Merge connected images followed by connected sequences.

    Args:
        resource_node_context: Current canvas operations.
        image_input_group: Dynamic image slots.
        sequence_input_group: Dynamic sequence slots.
    """
    return resource_node_context.merge_sequence_members(image_input_group, sequence_input_group)


AGGREGATE_RESOURCE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoAggregate",
    title={"en": "Merge Sequences", "zh": "合并序列"},
    category={"en": "Sequences", "zh": "序列"},
    description={
        "en": "Combine connected images and sequences without duplicating frames.",
        "zh": "合并连接的图像与序列，去除重复引用。",
    },
    inputs={
        "files": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Images", "zh": "图像"},
            dynamic_port_prefix="file",
        ),
        "folders": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Sequences", "zh": "序列"},
            dynamic_port_prefix="folder",
        ),
    },
    outputs={
        "folder_path": FrameOutputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Sequence path", "zh": "序列路径"},
        ),
    },
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_merge_sequence_node,
    resource_action="aggregate",
    is_terminal_node=True,
)
