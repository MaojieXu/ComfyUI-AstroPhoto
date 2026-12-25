"""Built-in FITS transforms."""

from functools import cache

from astrophoto.nodes import SoftwareBundleDefinition, load_localized_node_catalog

from .environment import BasicNodesEnvironment
from .registry import BASIC_NODE_DEFINITIONS

software_locale_catalog = load_localized_node_catalog(__file__)

BASIC_NODES_BUNDLE = SoftwareBundleDefinition(
    registered_software_identifier="basic_nodes",
    software_display_name=software_locale_catalog.name,
    software_description_text=software_locale_catalog.description,
    declared_node_definitions=BASIC_NODE_DEFINITIONS,
    environment_provider_callback=cache(BasicNodesEnvironment),
)
