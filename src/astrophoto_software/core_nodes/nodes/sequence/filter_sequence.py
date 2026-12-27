"""Select an ordered subset of sequence members."""

from typing import Annotated

from astrophoto.nodes import (
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    ResourceNodeContext,
    create_frame_definition,
)

SEQUENCE_FILTER_DESCRIPTION = {"en": "Select frames using a JSON array of names.", "zh": "用帧名称的 JSON 数组选择多帧。"}

SEQUENCE_FILTER_PARAMETER = NodeParameterFactory.create_resource_parameter(
    id="selection",
    title={"en": "Frames", "zh": "选择帧"},
    description=SEQUENCE_FILTER_DESCRIPTION,
    resource_control_kind="members",
    default="[]",
)


def run_filter_sequence_node(
    resource_node_context: ResourceNodeContext,
    sequence_reference_values: Annotated[object, "folder_path"],
    selected_frame_names: Annotated[str, "selection"],
) -> object:
    """Publish frames in selection order.

    Args:
        resource_node_context: Current canvas operations.
        sequence_reference_values: Available sequence members.
        selected_frame_names: Ordered JSON array of names.
    """
    return resource_node_context.select_sequence_members(sequence_reference_values, selected_frame_names, is_multi_selection=True)


EXTRACT_FILES_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoExtractFiles",
    title={"en": "Filter Sequence", "zh": "筛选序列"},
    category={"en": "Sequences", "zh": "序列"},
    description=SEQUENCE_FILTER_DESCRIPTION,
    inputs={
        "folder_path": FrameInputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Sequence", "zh": "序列"},
        ),
    },
    outputs={
        "folder_path": FrameOutputDefinition(
            port_media_type=SEQUENCE_PATH_TYPE,
            port_title_text={"en": "Sequence path", "zh": "序列路径"},
        ),
    },
    parameters=(SEQUENCE_FILTER_PARAMETER,),
    preview=FramePreviewPolicy(preview_stretch_mode="normal", is_input_preview_enabled=True),
    execute=run_filter_sequence_node,
    resource_action="select",
    is_terminal_node=True,
)
