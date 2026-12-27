"""Explicit registry of always-enabled workbench nodes."""

from astrophoto.nodes import HostNodeDefinition

from .nodes.assets import image_source, save_to_library, sequence_source
from .nodes.conversion import to_astrophoto_image, to_comfy_image
from .nodes.sequence import extract_image, filter_sequence, merge_sequence

CORE_NODE_DEFINITIONS: tuple[HostNodeDefinition, ...] = (
    image_source.FILE_SOURCE_NODE_DEFINITION,
    sequence_source.FOLDER_SOURCE_NODE_DEFINITION,
    save_to_library.COLLECT_RESULT_NODE_DEFINITION,
    merge_sequence.AGGREGATE_RESOURCE_NODE_DEFINITION,
    extract_image.EXTRACT_FILE_NODE_DEFINITION,
    filter_sequence.EXTRACT_FILES_NODE_DEFINITION,
    to_comfy_image.TO_COMFY_IMAGE_NODE_DEFINITION,
    to_astrophoto_image.FROM_COMFY_IMAGE_NODE_DEFINITION,
)
