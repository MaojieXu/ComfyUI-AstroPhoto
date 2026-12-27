"""Group trusted resource declarations separately from optional algorithms."""

from dataclasses import replace

from astrophoto.nodes import LocalizedTextValue, SoftwareBundleDefinition, load_localized_node_catalog

from . import aggregate, collect_result, conversions, extract_file, extract_files, file_source, folder_source

software_locale_catalog = load_localized_node_catalog(__file__)

ASSET_NODE_CATEGORY = LocalizedTextValue("Assets", "素材")
SEQUENCE_NODE_CATEGORY = LocalizedTextValue("Sequences", "序列")
CONVERSION_NODE_CATEGORY = LocalizedTextValue("Format Conversion", "格式转换")

CORE_RESOURCE_BUNDLE = SoftwareBundleDefinition(
    "core",
    software_locale_catalog.name,
    software_locale_catalog.description,
    (
        replace(file_source.FILE_SOURCE_NODE_DEFINITION, category_label_text=ASSET_NODE_CATEGORY),
        replace(folder_source.FOLDER_SOURCE_NODE_DEFINITION, category_label_text=ASSET_NODE_CATEGORY),
        replace(collect_result.COLLECT_RESULT_NODE_DEFINITION, category_label_text=ASSET_NODE_CATEGORY),
        replace(aggregate.AGGREGATE_RESOURCE_NODE_DEFINITION, category_label_text=SEQUENCE_NODE_CATEGORY),
        replace(extract_file.EXTRACT_FILE_NODE_DEFINITION, category_label_text=SEQUENCE_NODE_CATEGORY),
        replace(extract_files.EXTRACT_FILES_NODE_DEFINITION, category_label_text=SEQUENCE_NODE_CATEGORY),
        replace(conversions.TO_COMFY_IMAGE_NODE_DEFINITION, category_label_text=CONVERSION_NODE_CATEGORY),
        replace(conversions.FROM_COMFY_IMAGE_NODE_DEFINITION, category_label_text=CONVERSION_NODE_CATEGORY),
    ),
)
