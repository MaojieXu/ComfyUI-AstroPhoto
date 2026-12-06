"""Library deletion tools."""

from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from pydantic import Field

from ...operations.library import deletion
from ...protocol.annotations import DELETE, READ
from ..schemas.library import FileName, Path
from ..schemas.shared import Name


def register_library_deletion_tools(server: FastMCP, client):
    @server.tool(annotations=DELETE)
    async def library_batch_remove_subframes(collection_name: Name,
                                             files: Annotated[list[Path], Field(min_length=1, max_length=100)],
                                             selector: Literal['file_name', 'file_path'] = 'file_name',
                                             confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm deletion of selected registered subframes, reporting each result."""
        return await deletion.batch_remove_subframes(ctx, client, collection_name=collection_name, files=files,
                                                     selector=selector, confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=DELETE)
    async def library_batch_remove(names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                   confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview individual deletion effects; submit the confirmation only after explicit user approval."""
        return await deletion.batch_remove(ctx, client, names=names, confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=READ)
    async def library_deletion_impact(ctx: Context, name: Name, file_path: Path | None = None, file_name: FileName | None = None) -> dict:
        """Inspect deletion effects; ask the user to approve associated changes before deleting.

        For a single subframe specify its registered path or its unique exact filename.
        Supply the returned confirmation only after the user approves the effects.
        """
        return await deletion.deletion_impact(ctx, client, name=name, file_path=file_path, file_name=file_name)

    @server.tool(annotations=DELETE)
    async def library_remove(ctx: Context, name: Name, confirmation: str | None = None, confirmed: bool = False) -> dict:
        """Delete an asset, preserving its external originals, after inspecting relevant effects."""
        return await deletion.remove(ctx, client, name=name, confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=DELETE)
    async def library_remove_subframe(ctx: Context, collection_name: Name, file_path: Path | None = None,
                                     file_name: FileName | None = None, confirmation: str | None = None,
                                     confirmed: bool = False) -> dict:
        """Delete one managed subframe, preserving its external original."""
        return await deletion.remove_subframe(ctx, client, collection_name=collection_name, file_path=file_path,
                                              file_name=file_name, confirmation=confirmation, confirmed=confirmed)
