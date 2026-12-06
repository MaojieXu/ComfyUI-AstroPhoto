"""Calibration lookup and binding tools."""

from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from pydantic import Field, MISSING

from ...operations.library import calibration
from ...protocol.annotations import DELETE, READ, UNSET, WRITE
from ..schemas.library import CalibrationType, CaptureParameters, EquipmentBinding, FrameType
from ..schemas.shared import DatedSort, Limit, Name


def register_library_calibration_tools(server: FastMCP, client):
    @server.tool(annotations=READ)
    async def library_find_calibration(collection_name: Name, master_type: CalibrationType | None | MISSING = UNSET,
                                       query: str | MISSING = UNSET, sort_by: DatedSort | MISSING = UNSET, limit: Limit | MISSING = UNSET,
                                       continue_with: str | None = None, *, ctx: Context) -> dict:
        """Find calibration masters and report recorded differences and unknown values without excluding them.

        Args:
            collection_name: Unique subframe collection name.
            master_type: Optional calibration master type.
            query: Search text for the master name.
            sort_by: Sort order for the results.
            limit: Maximum results per page.
            continue_with: Short continuation returned by this tool.
        """
        return await calibration.find_calibration(client, ctx, collection_name=collection_name,
                                                  master_type=master_type, query=query, sort_by=sort_by,
                                                  limit=limit, continue_with=continue_with)

    @server.tool(annotations=READ)
    async def library_find_import_calibration(frame_type: FrameType | MISSING = UNSET,
                                              equipment: EquipmentBinding | None | MISSING = UNSET,
                                              capture: CaptureParameters | None | MISSING = UNSET,
                                              selected_master_names: Annotated[list[Name], Field(max_length=100)] | MISSING = UNSET,
                                              limit: Limit | MISSING = UNSET, continue_with: str | None = None,
                                              *, ctx: Context) -> dict:
        """Find calibration candidates for a collection before importing it, without creating an asset."""
        return await calibration.find_import_calibration(client, ctx, frame_type=frame_type, equipment=equipment,
                                                         capture=capture, selected_master_names=selected_master_names,
                                                         limit=limit, continue_with=continue_with)

    @server.tool(annotations=WRITE)
    async def library_bind_calibration(collection_name: Name, master_names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                       confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview and confirm binding or replacing calibration masters for a collection."""
        return await calibration.bind_calibration(ctx, client, collection_name=collection_name,
                                                  master_names=master_names, confirmation=confirmation,
                                                  confirmed=confirmed)

    @server.tool(annotations=DELETE)
    async def library_unbind_calibration(collection_name: Name, master_name: Name,
                                         confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm removal of a calibration binding."""
        return await calibration.calibration_action(ctx, client, collection_names=[collection_name],
                                                    master_name=master_name, action='unbind',
                                                    confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=WRITE)
    async def library_batch_calibration(collection_names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                        master_name: Name, action: Literal['bind', 'unbind'],
                                        confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm batch binding or removal. Results report per-target errors; bound is the prior state."""
        return await calibration.calibration_action(ctx, client, collection_names=collection_names,
                                                    master_name=master_name, action=action,
                                                    confirmation=confirmation, confirmed=confirmed)
