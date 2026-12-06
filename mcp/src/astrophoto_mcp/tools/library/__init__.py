"""Library tool registration, split by concern."""

from fastmcp import FastMCP

from .assets import register_library_asset_tools
from .calibration import register_library_calibration_tools
from .deletion import register_library_deletion_tools
from .imports import register_library_import_tools
from .subframes import register_library_subframe_tools


def register_library(server: FastMCP, client, origins=None):
    register_library_asset_tools(server, client)
    register_library_subframe_tools(server, client)
    register_library_import_tools(server, client, origins)
    register_library_deletion_tools(server, client)
    register_library_calibration_tools(server, client)
