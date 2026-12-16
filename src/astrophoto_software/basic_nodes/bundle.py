"""Bind the basic nodes to their shared FITS environment."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import BasicNodesEnvironment
from .registry import NODES

BasicNodesBundle = SoftwareBundle(
    id="basic_nodes", nodes=NODES, get_env=cache(BasicNodesEnvironment), enabled_by_default=True,
)
