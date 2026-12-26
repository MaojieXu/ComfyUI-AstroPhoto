"""Group trusted resource declarations separately from optional algorithms."""

from astrophoto.nodes import SoftwareBundleDefinition, load_localized_node_catalog

from . import aggregate, collect_folder, collect_result, extract_file, extract_files, file_source, folder_source, image_source

software_locale_catalog = load_localized_node_catalog(__file__)

CORE_RESOURCE_BUNDLE = SoftwareBundleDefinition(
    "core",
    software_locale_catalog.name,
    software_locale_catalog.description,
    (
        image_source.IMAGE_SOURCE_NODE_DEFINITION,
        file_source.FILE_SOURCE_NODE_DEFINITION,
        folder_source.FOLDER_SOURCE_NODE_DEFINITION,
        aggregate.AGGREGATE_RESOURCE_NODE_DEFINITION,
        extract_file.EXTRACT_FILE_NODE_DEFINITION,
        extract_files.EXTRACT_FILES_NODE_DEFINITION,
        collect_result.COLLECT_RESULT_NODE_DEFINITION,
        collect_folder.COLLECT_FOLDER_NODE_DEFINITION,
    ),
)
