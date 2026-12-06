"""Equipment and camera preset tools."""

from fastmcp import Context, FastMCP
from pydantic import MISSING

from ..api.contracts import CanonicalID
from ..operations.equipment import deletion, presets, records
from ..protocol.annotations import DELETE_NON_IDEMPOTENT, READ, UNSET, WRITE
from .schemas.equipment import Archive, Kind, Name, Notes, Ordering, ProductName, Query, TechnicalFields
from .schemas.library import CaptureParameters
from .schemas.shared import Limit


def register_equipment(server: FastMCP, client):
    @server.tool(annotations=READ)
    async def equipment_list(query: Query | MISSING = UNSET, equipment_type: Kind | None | MISSING = UNSET,
                             archive_filter: Archive | MISSING = UNSET, sort_by: Ordering | MISSING = UNSET,
                             continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment by name or product name. Filter by type and archive status, then sort and paginate."""
        return await records.list_equipment(client, ctx, query=query, equipment_type=equipment_type,
                                            archive_filter=archive_filter, sort_by=sort_by,
                                            continue_with=continue_with, limit=limit)

    @server.tool(annotations=READ)
    async def equipment_get(name: Name, include_archived: bool = False) -> dict:
        """Get one equipment item and equipment group references by its unique name."""
        return await records.get_equipment(client, name=name, include_archived=include_archived)

    @server.tool(annotations=READ)
    async def equipment_preset_list(camera: Name) -> dict:
        """List saved capture presets for the named camera."""
        return await presets.list_presets(client, camera=camera)

    @server.tool(annotations=READ)
    async def equipment_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect device deletion effects; obtain explicit user approval before using its confirmation."""
        return await deletion.deletion_impact(ctx, client, kind='equipment', name=name)

    @server.tool(annotations=READ)
    async def equipment_preset_deletion_impact(camera: Name, preset_id: CanonicalID, *, ctx: Context) -> dict:
        """Inspect preset deletion effects before requesting user approval."""
        return await deletion.deletion_impact(ctx, client, kind='preset', name=camera, preset_id=preset_id)

    @server.tool(annotations=WRITE)
    async def equipment_preset_create(camera: Name, parameters: CaptureParameters) -> dict:
        """Save capture parameters for a camera; created=false means the backend found a matching preset."""
        return await presets.create_preset(client, camera=camera, parameters=parameters)

    @server.tool(annotations=DELETE_NON_IDEMPOTENT)
    async def equipment_preset_delete(camera: Name, preset_id: CanonicalID, confirmation: str | None = None,
                                      confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete a preset after inspecting its impact and obtaining explicit user approval."""
        return await deletion.delete_confirmed(ctx, client, kind='preset', name=camera, confirmation=confirmation,
                                               confirmed=confirmed, preset_id=preset_id)

    @server.tool(annotations=WRITE)
    async def equipment_create(equipment_type: Kind, name: Name, product_name: ProductName, notes: Notes = None,
                               technical_fields: TechnicalFields | None = None) -> dict:
        """Register equipment. name identifies this instance; product_name is the model and can be shared.

        Example: equipment_type=camera, name=Main camera, product_name=ASI2600MM.
        """
        return await records.create_equipment(client, equipment_type=equipment_type, name=name,
                                              product_name=product_name, notes=notes,
                                              technical_fields=technical_fields)

    @server.tool(annotations=WRITE)
    async def equipment_update(name: Name, new_name: Name | MISSING = UNSET, product_name: ProductName | MISSING = UNSET,
                               notes: Notes | MISSING = UNSET, technical_fields: TechnicalFields | MISSING = UNSET) -> dict:
        """Update an equipment instance by its exact current name.

        new_name is its new instance name, not the product model. Omit fields to keep them;
        pass null for notes only when the user explicitly asks to clear notes.
        Returns changed and cleared visible fields.
        """
        return await records.update_equipment(client, name=name, new_name=new_name, product_name=product_name,
                                              notes=notes, technical_fields=technical_fields)

    @server.tool(annotations=WRITE)
    async def equipment_set_archived(name: Name, archived: bool) -> dict:
        """Archive or restore an equipment item by exact name; archived=true archives, false restores."""
        return await records.set_archived(client, name=name, archived=archived)

    @server.tool(annotations=DELETE_NON_IDEMPOTENT)
    async def equipment_delete(name: Name, confirmation: str | None = None,
                               confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete equipment after impact inspection and explicit user approval."""
        return await deletion.delete_confirmed(ctx, client, kind='equipment', name=name,
                                               confirmation=confirmation, confirmed=confirmed)
