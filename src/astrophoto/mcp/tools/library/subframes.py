"""Library subframe and folder tools."""

from fastmcp import Context, FastMCP
from pydantic import MISSING

from ...operations.library import subframes
from ...protocol.annotations import READ, UNSET
from ..schemas.library import Path
from ..schemas.shared import Limit, Name


def register_library_subframe_tools(server: FastMCP, services):
    @server.tool(annotations=READ)
    async def library_list_subframes(collection_name: Name, limit: Limit | MISSING = UNSET, continue_with: str | None = None, *, ctx: Context) -> dict:
        """List registered files in a subframe collection. Capture parameters belong to the collection.

        Args:
            collection_name: Unique subframe collection name.
            limit: Maximum files per page.
            continue_with: Short continuation returned by this tool.
        """
        return await subframes.list_subframes(services, ctx, collection_name=collection_name, limit=limit,
                                              continue_with=continue_with)

    @server.tool(annotations=READ)
    async def library_inspect_folder(folder_path: Path, limit: Limit | MISSING = UNSET, continue_with: str | None = None, *, ctx: Context) -> dict:
        """List files in a server folder without reading image or video metadata.

        Args:
            folder_path: Absolute folder path on the ComfyUI host.
            limit: Maximum files per page.
            continue_with: Short continuation returned by this tool.
        """
        return await subframes.inspect_folder(services, ctx, folder_path=folder_path, limit=limit,
                                              continue_with=continue_with)
