"""Library import tools."""

from fastmcp import FastMCP

from ...operations.library import imports
from ...protocol.annotations import READ, WRITE
from ..schemas.library import (AssetType, CalibrationState, CaptureParameters, EquipmentBinding, FrameType, Sources)
from ..schemas.shared import LogicalPath, Name, Notes


def register_library_import_tools(server: FastMCP, services):
    @server.tool(annotations=WRITE)
    async def library_import(asset_type: AssetType, name: Name, source_paths: Sources, notes: Notes | None = None,
                             equipment: EquipmentBinding | None = None, frame_type: FrameType | None = None,
                             calibration_state: CalibrationState | None = None, master_type: FrameType | None = None,
                             capture: CaptureParameters | None = None, master_names: list[Name] | None = None,
                             project_name: Name | None = None, project_folder: LogicalPath = '/') -> dict:
        """Copy files or folders into managed storage and import one asset.

        Example: asset_type='subframe_collection', name='M31 Light',
        source_paths=['D:/Astro/M31/Light'], frame_type='light', equipment={'equipment_group': 'Deep Sky'}.
        Light and flat require a group with a camera. Dark, dark_flat and bias only require a camera.
        Paths refer to the ComfyUI host. Do not guess missing capture values.
        For a collection or master, omitted binning defaults to '1'.

        The call submits once and returns a `task` containing the full operation UUID; keep it and use it with
        library_import_status. Never resubmit after a timeout, a lost response or an
        unconfirmed result: check the task first, and if no task ID was received,
        ask the user to compare the task list and imported assets in the current library.

        Args:
            asset_type: Type of the asset to import.
            name: Unique name for the asset.
            source_paths: Host paths. Collections accept multiple sources. Single-file assets require one file.
            notes: Optional user notes.
            equipment: Equipment group name and the filter used for capture.
            frame_type: Frame type for a subframe collection.
            calibration_state: Calibration state for a subframe collection.
            master_type: Purpose of a master frame, including calibration types.
            capture: Recorded capture parameters for a collection or master frame.
            master_names: Optional calibration masters for a collection, at most one per applicable type.
            project_name: Optional project receiving a reference to the imported asset.
            project_folder: Logical folder within that project, defaulting to its root.
        """
        return await imports.import_asset(services, asset_type=asset_type, name=name,
                                          source_paths=source_paths, notes=notes, equipment=equipment, master_names=master_names,
                                          frame_type=frame_type, calibration_state=calibration_state,
                                          master_type=master_type,
                                          capture=capture, project_name=project_name, project_folder=project_folder)

    @server.tool(annotations=READ)
    async def library_import_status(task: str) -> dict:
        """Get the progress and result of an import or subframe append.

        Pass the full operation UUID returned as `task`. Short display numbers are invalid.
        A finished task whose history was compacted reports only the retained counts.

        Args:
            task: Complete operation UUID returned by library_import or library_add_subframes.
        """
        return await imports.import_status(services, task=task)

    @server.tool(annotations=WRITE)
    async def library_add_subframes(collection_name: Name, source_paths: Sources) -> dict:
        """Add files from one folder to an existing collection without changing its capture parameters.

        The call submits once and returns a `task` UUID for library_import_status.
        Never resubmit after a timeout, a lost response or an unconfirmed result.

        Args:
            collection_name: Unique name of the existing subframe collection.
            source_paths: One host folder containing the subframes to add.
        """
        return await imports.add_subframes(services, collection_name=collection_name,
                                           source_paths=source_paths)
