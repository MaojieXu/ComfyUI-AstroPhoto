"""Bind the basic nodes to their shared FITS environment."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import BasicNodesEnvironment
from .registry import GROUPS, NAME, NODES

BasicNodesBundle = SoftwareBundle(
    id="basic_nodes", nodes=NODES, get_env=cache(BasicNodesEnvironment), enabled_by_default=True,
    category_labels=(NAME, *((en, zh) for en, zh, _ in GROUPS)),
)
