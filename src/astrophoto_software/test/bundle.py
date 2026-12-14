"""Node-only contribution for explicitly assembled hosts."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import TestEnvironment
from .registry import NODES

TestBundle = SoftwareBundle(id="test", nodes=NODES, get_env=cache(TestEnvironment))
