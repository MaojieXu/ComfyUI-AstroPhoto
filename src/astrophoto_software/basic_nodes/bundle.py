"""Built-in FITS transforms."""

from functools import cache

from astrophoto.nodes import SoftwareBundle, Text

from .environment import BasicNodesEnvironment
from .registry import NODES

BasicNodesBundle = SoftwareBundle(
    id="basic_nodes",
    name=Text("Basic Nodes", "基础节点"),
    description=Text("Built-in astronomical image processing tools.", "内置天文图像处理工具。"),
    nodes=NODES,
    get_env=cache(BasicNodesEnvironment),
)
