"""Extract a single named frame from a sequence."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    ResourceNodeContext,
    create_frame_definition,
)

FRAME_SELECTION_DESCRIPTION = {"en": "Select a frame by name from the sequence.", "zh": "按名称从序列中选择一帧。"}

FRAME_SELECTION_PARAMETER = NodeParameterFactory.create_resource_parameter(
    id="selection",
    title={"en": "Frame name", "zh": "帧名称"},
    description=FRAME_SELECTION_DESCRIPTION,
    resource_control_kind="member",
    default="",
)


def run_extract_image_node(
    resource_node_context: ResourceNodeContext,
    sequence_reference_values: Annotated[object, "folder_path"],
    selected_frame_name: Annotated[str, "selection"],
) -> object:
    """Publish one selected frame.

    Args:
        resource_node_context: Current canvas operations.
        sequence_reference_values: Available sequence members.
        selected_frame_name: Exact member name.
    """
    return resource_node_context.select_sequence_members(sequence_reference_values, selected_frame_name, is_multi_selection=False)


EXTRACT_FILE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoExtractFile",
    title={"en": "Extract Image", "zh": "提取图像"},
    category={"en": "Sequences", "zh": "序列"},
    description=FRAME_SELECTION_DESCRIPTION,
    inputs={
        "folder_path": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Sequence", "zh": "序列"},
        ),
    },
    outputs={
        "file_path": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Image path", "zh": "图像路径"},
        ),
    },
    parameters=(FRAME_SELECTION_PARAMETER,),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_extract_image_node,
    resource_action="extract",
)
