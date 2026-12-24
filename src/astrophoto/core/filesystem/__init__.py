"""Local paths and atomic file operations.

The active platform boundary is selected here so callers never import a
platform-private module directly.
"""

from . import _windows as local_filesystem_driver

__all__ = ["local_filesystem_driver"]
