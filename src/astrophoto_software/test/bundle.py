"""Node-only contribution for explicitly assembled hosts."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import TestEnvironment
from .nodes import merge_rgb, spatial, split_planes, threshold
from .registry import NODES

TestBundle = SoftwareBundle(id="test", nodes=NODES, get_env=cache(TestEnvironment))
PreviewBundle = SoftwareBundle(
    id="test_preview",
    nodes=(split_planes.NODE, merge_rgb.NODE, threshold.NODE, *spatial.NODES),
    get_env=cache(TestEnvironment),
)
