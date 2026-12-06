"""Library asset tools."""

from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field, MISSING

from ...operations.library import assets
from ...protocol.annotations import READ, UNSET, WRITE
from ..schemas.library import (AssetType, CalibrationState, CaptureParameters, EquipmentBinding, FrameType,
                               UnknownField)
from ..schemas.shared import DatedSort, Limit, Name, Notes


def register_library_asset_tools(server: FastMCP, client):
    @server.tool(annotations=READ)
    async def library_list(query: str | MISSING = UNSET, asset_type: AssetType | None | MISSING = UNSET, frame_type: FrameType | None | MISSING = UNSET,
                           master_type: FrameType | None | MISSING = UNSET, calibration_state: CalibrationState | None | MISSING = UNSET,
                           equipment_group: Name | None | MISSING = UNSET, filter_name: Name | None | MISSING = UNSET,
                           camera: Name | None | MISSING = UNSET, capture: CaptureParameters | None | MISSING = UNSET,
                           project_name: Name | None | MISSING = UNSET,
                           unknown: Annotated[list[UnknownField], Field(max_length=13)] | MISSING = UNSET,
                           sort_by: DatedSort | MISSING = UNSET, limit: Limit | MISSING = UNSET, continue_with: str | None = None, *, ctx: Context) -> dict:
        """Search library assets by name and recorded properties. Returns paginated results.

        Args:
            query: Search text for the asset name.
            asset_type: Restrict results to an asset type.
            frame_type: Restrict subframe collections to a frame type.
            master_type: Restrict master frames to a master type.
            calibration_state: Restrict collections by calibration state.
            equipment_group: Exact recorded equipment group name.
            filter_name: Exact recorded filter name.
            camera: Exact recorded camera name.
            capture: Capture parameters to match; only explicitly supplied known fields are used.
            project_name: Restrict results to assets referenced by this project.
            unknown: Fields that must have unknown values; all listed fields must be unknown.
            sort_by: Sort order for the results.
            limit: Maximum results per page.
            continue_with: Short continuation returned by this tool.
        """
        return await assets.list_assets(client, ctx, query=query, asset_type=asset_type, frame_type=frame_type,
                                        master_type=master_type, calibration_state=calibration_state,
                                        equipment_group=equipment_group, filter_name=filter_name, camera=camera,
                                        capture=capture, project_name=project_name, unknown=unknown,
                                        sort_by=sort_by, limit=limit, continue_with=continue_with)

    @server.tool(annotations=READ)
    async def library_get(name: Name) -> dict:
        """Get a library asset by its unique name, including recorded metadata and relationships.

        Args:
            name: Unique library asset name.
        """
        return await assets.get_asset(client, name)

    @server.tool(annotations=WRITE)
    async def library_update(name: Name, new_name: Name | MISSING = UNSET, notes: Notes | None | MISSING = UNSET,
                             equipment: EquipmentBinding | None | MISSING = UNSET, frame_type: FrameType | MISSING = UNSET,
                             calibration_state: CalibrationState | MISSING = UNSET, master_type: FrameType | MISSING = UNSET,
                             source_collection_name: Name | None | MISSING = UNSET, capture: CaptureParameters | None = None,
                             bias_calibration_state: CalibrationState | MISSING = UNSET) -> dict:
        """Update explicitly supplied fields by unique asset name; omit unchanged fields.

        Example: name='M31 Light', notes=null clears notes; omitting notes keeps it.
        equipment=null clears equipment and filter. capture=null makes no capture changes;
        use capture={'gain': null} to clear only gain.

        Args:
            name: Unique name of the asset to update.
            new_name: New unique name, if renaming.
            notes: User notes, or null to clear them.
            equipment: Equipment and filter binding, or null to clear it.
            frame_type: Frame type for a subframe collection.
            calibration_state: Calibration state for a subframe collection.
            master_type: Purpose of a master frame.
            source_collection_name: Source subframe collection name, or null to clear it.
            capture: Capture fields to update; null clears each individual field.
        """
        return await assets.update_asset(client, name=name, new_name=new_name, notes=notes, equipment=equipment,
                                         frame_type=frame_type, calibration_state=calibration_state,
                                         master_type=master_type, source_collection_name=source_collection_name,
                                         capture=capture, bias_calibration_state=bias_calibration_state)

    @server.tool(annotations=WRITE)
    async def library_batch_update(names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                   notes: Notes | None | MISSING = UNSET,
                                   equipment: EquipmentBinding | None | MISSING = UNSET,
                                   frame_type: FrameType | MISSING = UNSET,
                                   calibration_state: CalibrationState | MISSING = UNSET,
                                   master_type: FrameType | MISSING = UNSET,
                                   bias_calibration_state: CalibrationState | MISSING = UNSET,
                                   capture: CaptureParameters | None = None) -> dict:
        """Update supplied fields on each named asset, retaining all other values and reporting individual failures."""
        return await assets.batch_update(client, names=names, notes=notes, equipment=equipment,
                                         frame_type=frame_type, calibration_state=calibration_state,
                                         master_type=master_type, bias_calibration_state=bias_calibration_state,
                                         capture=capture)

    @server.tool(annotations=WRITE)
    async def library_apply_preset(names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                   preset_id: str) -> dict:
        """Apply a camera preset's known values to each compatible asset and report individual failures."""
        return await assets.apply_preset(client, names=names, preset_id=preset_id)
