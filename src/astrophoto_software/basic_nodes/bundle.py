"""Built-in FITS transforms."""

from functools import cache

from astrophoto.nodes import SoftwareBundle, load_i18n

from .environment import BasicNodesEnvironment
from .registry import NODES

software_locale_catalog = load_i18n(__file__)

BasicNodesBundle = SoftwareBundle(
    id="basic_nodes",
    name=software_locale_catalog.name,
    description=software_locale_catalog.description,
    nodes=NODES,
    get_env=cache(BasicNodesEnvironment),
)
