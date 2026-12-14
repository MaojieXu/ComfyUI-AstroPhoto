"""Node-only contribution for explicitly assembled hosts."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import TestEnvironment
from .nodes import split_planes
from .registry import NODES

TestBundle = SoftwareBundle(id="test", nodes=NODES, get_env=cache(TestEnvironment))
PreviewBundle = SoftwareBundle(id="test_preview", nodes=(split_planes.NODE,), get_env=cache(TestEnvironment))
