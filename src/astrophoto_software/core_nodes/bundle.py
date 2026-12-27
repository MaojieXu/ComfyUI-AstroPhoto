"""Bundle the workbench nodes separately from optional software."""

from astrophoto.nodes import LocalizedTextValue, SoftwareBundleDefinition

from .registry import CORE_NODE_DEFINITIONS

CORE_RESOURCE_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="core",
    software_display_name=LocalizedTextValue("Common Nodes", "公用节点"),
    software_description_text=LocalizedTextValue("Sources, selections and library imports.", "数据来源、选集和素材入库。"),
    declared_node_definitions=CORE_NODE_DEFINITIONS,
)
