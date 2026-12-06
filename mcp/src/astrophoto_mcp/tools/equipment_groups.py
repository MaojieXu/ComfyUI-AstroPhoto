"""Equipment group tools."""

from fastmcp import Context, FastMCP
from pydantic import MISSING

from ..operations.equipment import deletion, groups
from ..protocol.annotations import DELETE_NON_IDEMPOTENT, READ, UNSET, WRITE
from .schemas.equipment import Archive, Name, Notes, Ordering, Query
from .schemas.shared import Limit


def register_equipment_groups(server: FastMCP, client):
    @server.tool(annotations=READ)
    async def optical_train_list(query: Query | MISSING = UNSET, archive_filter: Archive | MISSING = UNSET, sort_by: Ordering | MISSING = UNSET,
                                 continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment groups by group or member name, with archive filter, sorting and pagination."""
        return await groups.list_groups(client, ctx, query=query, archive_filter=archive_filter, sort_by=sort_by,
                                        continue_with=continue_with, limit=limit)

    @server.tool(annotations=READ)
    async def optical_train_get(name: Name, include_archived: bool = False) -> dict:
        """Get an equipment group and its members by unique name."""
        return await groups.get_group(client, name=name, include_archived=include_archived)

    @server.tool(annotations=READ)
    async def optical_train_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect equipment group deletion effects before requesting user approval."""
        return await deletion.deletion_impact(ctx, client, kind='train', name=name)

    @server.tool(annotations=WRITE)
    async def optical_train_create(name: Name, notes: Notes = None, camera: str | None = None,
                                   primary_optics: str | None = None, accessory: str | None = None,
                                   filters: list[str] = [], other: list[str] = []) -> dict:
        """Create a group using exact existing equipment instance names.

        Camera, primary optics and accessory are single names; filters and other are lists,
        e.g. filters=[Ha filter, OIII filter]. Each member must have the appropriate type.
        """
        return await groups.create_group(client, name=name, notes=notes, camera=camera,
                                         primary_optics=primary_optics, accessory=accessory,
                                         filters=filters, other=other)

    @server.tool(annotations=WRITE)
    async def optical_train_update(name: Name, new_name: Name | MISSING = UNSET, notes: Notes | MISSING = UNSET,
                                   camera: str | None | MISSING = UNSET, primary_optics: str | None | MISSING = UNSET,
                                   accessory: str | None | MISSING = UNSET, filters: list[str] | MISSING = UNSET,
                                   other: list[str] | MISSING = UNSET) -> dict:
        """Update a group by exact current name. Omitted fields are unchanged; null clears
        notes or a single member; [] clears a list. Never supply empty values unless requested.
        Returns changed and cleared visible fields.
        """
        return await groups.update_group(client, name=name, new_name=new_name, notes=notes, camera=camera,
                                         primary_optics=primary_optics, accessory=accessory, filters=filters,
                                         other=other)

    @server.tool(annotations=WRITE)
    async def optical_train_set_archived(name: Name, archived: bool) -> dict:
        """Archive or restore an equipment group by exact name; archived=true archives, false restores."""
        return await groups.set_archived(client, name=name, archived=archived)

    @server.tool(annotations=DELETE_NON_IDEMPOTENT)
    async def optical_train_delete(name: Name, confirmation: str | None = None,
                                   confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete a group after impact inspection and explicit user approval."""
        return await deletion.delete_confirmed(ctx, client, kind='train', name=name,
                                               confirmation=confirmation, confirmed=confirmed)
