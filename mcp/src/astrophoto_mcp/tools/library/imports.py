"""Library import tools."""

from fastmcp import FastMCP

from ...operations.library import imports
from ...protocol.annotations import READ, WRITE
from ..schemas.library import (AssetType, CalibrationState, CaptureParameters, EquipmentBinding, FrameType, Sources)
from ..schemas.shared import LogicalPath, Name, Notes


def register_library_import_tools(server: FastMCP, client, origins=None):
    @server.tool(annotations=WRITE)
    async def library_import(asset_type: AssetType, name: Name, source_paths: Sources, notes: Notes | None = None,
                             equipment: EquipmentBinding | None = None, frame_type: FrameType | None = None,
                             calibration_state: CalibrationState | None = None, master_type: FrameType | None = None,
                             source_collection_name: Name | None = None, capture: CaptureParameters | None = None,
                             project_name: Name | None = None, project_folder: LogicalPath = '/',
                             bias_calibration_state: CalibrationState | None = None) -> dict:
        """Copy files or folders into managed storage and import one asset.

        Example: asset_type='subframe_collection', name='M31 Light',
        source_paths=['D:/Astro/M31/Light'], frame_type='light'.
        Paths refer to the ComfyUI host. Do not guess missing capture values.
        For a collection or master without a source collection, omitted binning defaults to '1'.

        Args:
            asset_type: Type of the asset to import.
            name: Unique name for the asset.
            source_paths: Host paths. Collections accept multiple sources. Single-file assets require one file.
            notes: Optional user notes.
            equipment: Equipment group name and the filter used for capture.
            frame_type: Frame type for a subframe collection.
            calibration_state: Calibration state for a subframe collection.
            master_type: Purpose of a master frame, including calibration types.
            source_collection_name: Optional name of the source subframe collection for a master.
            capture: Recorded capture parameters for a collection or master frame.
            project_name: Optional project receiving a reference to the imported asset.
            project_folder: Logical folder within that project, defaulting to its root.
            bias_calibration_state: Whether a master has already been Bias calibrated.
        """
        return await imports.import_asset(client, origins, asset_type=asset_type, name=name,
                                          source_paths=source_paths, notes=notes, equipment=equipment,
                                          frame_type=frame_type, calibration_state=calibration_state,
                                          master_type=master_type, source_collection_name=source_collection_name,
                                          capture=capture, project_name=project_name, project_folder=project_folder,
                                          bias_calibration_state=bias_calibration_state)

    @server.tool(annotations=READ)
    async def library_import_status(task: str) -> dict:
        """Get the progress and result of an import or subframe append.

        Args:
            task: Short task number or the operation UUID from an unconfirmed import result.
        """
        return await imports.import_status(client, origins, task=task)

    @server.tool(annotations=WRITE)
    async def library_add_subframes(collection_name: Name, source_paths: Sources) -> dict:
        """Add files from one folder to an existing collection without changing its capture parameters.

        Args:
            collection_name: Unique name of the existing subframe collection.
            source_paths: One host folder containing the subframes to add.
        """
        return await imports.add_subframes(client, origins, collection_name=collection_name,
                                           source_paths=source_paths)
