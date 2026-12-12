"""Equipment and equipment group tools."""

from fastmcp import Context, FastMCP
from pydantic import MISSING

from ..operations.equipment import deletion, groups, records
from ..protocol.annotations import DELETE_NON_IDEMPOTENT, READ, UNSET, WRITE
from .schemas.equipment import Kind, Name, Notes, Ordering, ProductName, Query, TechnicalFields
from .schemas.shared import Limit


def register_equipment(server: FastMCP, client, local_lookup=None):
    @server.tool(annotations=READ)
    async def equipment_list(query: Query | MISSING = UNSET, equipment_type: Kind | None | MISSING = UNSET,
                             sort_by: Ordering | MISSING = UNSET,
                             continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment by name or product name. Filter by type, then sort and paginate."""
        return await records.list_equipment(client, ctx, query=query, equipment_type=equipment_type,
                                            sort_by=sort_by,
                                            continue_with=continue_with, limit=limit)

    @server.tool(annotations=READ)
    async def equipment_get(name: Name) -> dict:
        """Get one equipment item and equipment group references by its unique name."""
        return await records.get_equipment(client, name=name, local=local_lookup)

    @server.tool(annotations=READ)
    async def equipment_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect device deletion effects; obtain explicit user approval before using its confirmation."""
        return await deletion.deletion_impact(ctx, client, kind='equipment', name=name)

    @server.tool(annotations=WRITE)
    async def equipment_create(equipment_type: Kind, name: Name, product_name: ProductName, notes: Notes = None,
                               technical_fields: TechnicalFields | None = None) -> dict:
        """Register equipment. name identifies this instance; product_name is the model and can be shared.

        Example: equipment_type=camera, name=Main camera, product_name=ASI2600MM.
        """
        return await records.create_equipment(client, equipment_type=equipment_type, name=name,
                                              product_name=product_name, notes=notes,
                                              technical_fields=technical_fields)

    @server.tool(annotations=DELETE_NON_IDEMPOTENT)
    async def equipment_delete(name: Name, confirmation: str | None = None,
                               confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete equipment after impact inspection and explicit user approval."""
        return await deletion.delete_confirmed(ctx, client, kind='equipment', name=name,
                                               confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=READ)
    async def equipment_group_list(query: Query | MISSING = UNSET, sort_by: Ordering | MISSING = UNSET,
                                   continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment groups by group or member name, with sorting and pagination."""
        return await groups.list_groups(client, ctx, query=query, sort_by=sort_by,
                                        continue_with=continue_with, limit=limit)

    @server.tool(annotations=READ)
    async def equipment_group_get(name: Name) -> dict:
        """Get an equipment group and its members by unique name."""
        return await groups.get_group(client, name=name)

    @server.tool(annotations=READ)
    async def equipment_group_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect equipment group deletion effects before requesting user approval."""
        return await deletion.deletion_impact(ctx, client, kind='train', name=name)

    @server.tool(annotations=WRITE)
    async def equipment_group_create(name: Name, notes: Notes = None, camera: str | None = None,
                                     primary_optics: str | None = None, accessory: str | None = None,
                                     filters: list[str] = [], other: list[str] = []) -> dict:
        """Create a group using exact existing equipment instance names.

        Camera, primary optics and accessory are single names; filters and other are lists,
        e.g. filters=[Ha filter, OIII filter]. Each member must have the appropriate type.
        """
        return await groups.create_group(client, name=name, notes=notes, camera=camera,
                                         primary_optics=primary_optics, accessory=accessory,
                                         filters=filters, other=other)

    @server.tool(annotations=DELETE_NON_IDEMPOTENT)
    async def equipment_group_delete(name: Name, confirmation: str | None = None,
                                     confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete a group after impact inspection and explicit user approval."""
        return await deletion.delete_confirmed(ctx, client, kind='train', name=name,
                                               confirmation=confirmation, confirmed=confirmed)
