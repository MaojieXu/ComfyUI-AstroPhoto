"""Library deletion tools."""

from fastmcp import Context, FastMCP
from ...operations.library import deletion
from ...protocol.annotations import DELETE, READ
from ..schemas.library import FileName, Path
from ..schemas.shared import Name


def register_library_deletion_tools(server: FastMCP, services):
    @server.tool(annotations=READ)
    async def library_deletion_impact(ctx: Context, name: Name, file_path: Path | None = None, file_name: FileName | None = None) -> dict:
        """Inspect deletion effects; ask the user to approve associated changes before deleting.

        For a single subframe specify its registered path or its unique exact filename.
        Supply the returned confirmation only after the user approves the effects.
        """
        return await deletion.deletion_impact(ctx, services, name=name, file_path=file_path, file_name=file_name)

    @server.tool(annotations=DELETE)
    async def library_remove(ctx: Context, name: Name, confirmation: str | None = None, confirmed: bool = False) -> dict:
        """Delete an asset or an entire subframe collection and its members after inspecting effects. External originals are preserved."""
        return await deletion.remove(ctx, services, name=name, confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=DELETE)
    async def library_remove_subframe(ctx: Context, collection_name: Name, file_path: Path | None = None,
                                     file_name: FileName | None = None, confirmation: str | None = None,
                                     confirmed: bool = False) -> dict:
        """Delete one managed subframe, preserving its external original."""
        return await deletion.remove_subframe(ctx, services, collection_name=collection_name, file_path=file_path,
                                              file_name=file_name, confirmation=confirmation, confirmed=confirmed)
