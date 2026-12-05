"""Name-based equipment and equipment group tools over the public API."""

import secrets
import time
from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, MISSING

from ..clients.contracts import CanonicalID
from .catalog_models import CaptureParameters

from ..clients.equipment import EquipmentHTTP, key, listing, resolve
from ..clients.projects import write_result_unconfirmed
from ..runtime.continuation import load_page, save_page, target_binding
from ..runtime.session import get_state, set_state

EquipmentType = Literal['camera', 'primary_optics', 'optical_accessory', 'filter', 'other']
ArchiveFilter = Literal['active', 'archived', 'all']
Sort = Literal['name_asc', 'name_desc', 'created_desc', 'updated_desc']
Kind = Annotated[EquipmentType, Field(description='camera: main camera; primary_optics: telescope or lens; optical_accessory: main optical-path accessory; filter: imaging filter; other: other equipment or software.')]
Query = Annotated[str, Field(max_length=120, description='Case-insensitive substring search.')]
Name = Annotated[str, Field(min_length=1, max_length=120, description='Unique equipment or equipment group name.')]
ProductName = Annotated[str, Field(min_length=1, max_length=120, description='Product name or model; may be shared by multiple equipment items.')]
Notes = Annotated[str | None, Field(max_length=4000, description='Optional notes; null clears notes on update.')]
Limit = Annotated[int, Field(ge=1, le=100, description='Maximum number of results per page.')]
Archive = Annotated[ArchiveFilter, Field(description='active: not archived; archived: archived only; all: both.')]
Ordering = Annotated[Sort, Field(description='name_asc/name_desc: name order; created_desc/updated_desc: newest first.')]
READ = {'readOnlyHint': True, 'openWorldHint': False}
WRITE = {'destructiveHint': False, 'openWorldHint': False}
DELETE = {'destructiveHint': True, 'idempotentHint': False, 'openWorldHint': False}
UNSET = MISSING


class TechnicalFields(BaseModel):
    """Optional equipment specifications; null clears a field on update."""
    model_config = ConfigDict(extra='forbid')
    sensor_model: str | None = None
    pixel_size_um: float | None = None
    sensor_width_mm: float | None = None
    sensor_height_mm: float | None = None
    resolution_width_px: int | None = None
    resolution_height_px: int | None = None
    sensor_color: Literal['color', 'mono'] | None = None
    aperture_mm: float | None = None
    focal_length_mm: float | None = None
    accessory_type: str | None = None
    magnification: float | None = None
    back_focus_mm: float | None = None
    filter_type: str | None = None
    center_wavelength_nm: float | None = None
    bandwidth_nm: float | None = None
    filter_size: str | None = None


TECHNICAL_FIELDS = tuple(TechnicalFields.model_fields)


def device_view(item):
    result = {k: item.get(k) for k in ('equipment_type', 'name', 'product_name', 'notes', 'created_at_utc', 'updated_at_utc', *TECHNICAL_FIELDS)}
    result['archived'] = item.get('archived_at_utc') is not None
    if 'usage_summary' in item:
        result['equipment_groups'] = [x['name'] for x in item['usage_summary']]
    return result


def train_view(item):
    summary = item['summary']
    return {'name': item['name'], 'notes': item.get('notes'), 'camera': summary['camera'],
            'primary_optics': summary['primary_optics'],
            'accessory': next(iter(summary['accessories']), None),
            'filters': summary['filters'], 'other': summary['others'],
            'archived': item.get('archived_at_utc') is not None,
            'created_at_utc': item.get('created_at_utc'), 'updated_at_utc': item.get('updated_at_utc')}


def page_view(page, kind):
    view = device_view if kind == 'equipment' else train_view
    return {'items': [view(item) for item in page['items']], 'total': page['total'], 'next_cursor': page['next']}


def member_fields(values):
    wire_fields = {"camera": "camera_name", "primary_optics": "primary_optics_name",
                   "accessory": "accessory_name", "filters": "filter_names", "other": "other_names"}
    return {wire_fields[name]: value for name, value in values.items()}


async def deletion_impact(api, ctx, kind, name, preset_id=None):
    target = await target_binding(api)
    resource_kind = 'train' if kind == 'train' else 'equipment'
    item = await resolve(api, resource_kind, name, archived=True, expected_instance=target[1])
    base = 'optical-trains' if kind == 'train' else 'equipment'
    path = f'{base}/{item["id"]}'
    if kind == 'preset':
        path += f'/presets/{preset_id}'
    impact = await api.request('GET', path + '/deletion-impact', kind + '_impact', expected_instance=target[1])
    token = impact.pop('token')
    code = secrets.token_hex(16).upper()
    await set_state(ctx, 'equipment-deletion:' + code,
                    {'target': target, 'kind': kind, 'name': key(name), 'path': path,
                     'preset_id': preset_id, 'token': token, 'expires': time.time() + 600})
    return {**impact, 'confirmation': code}


async def delete_confirmed(api, ctx, kind, name, confirmation, confirmed, preset_id=None):
    if not confirmation:
        raise ToolError('CONFIRMATION_REQUIRED: inspect deletion impact first')
    if not confirmed:
        raise ToolError('USER_CONFIRMATION_REQUIRED: request explicit user approval')
    target = await target_binding(api)
    record = await get_state(ctx, 'equipment-deletion:' + confirmation)
    if (not isinstance(record, dict) or record.get('expires', 0) <= time.time()
            or record.get('target') != target or record.get('kind') != kind
            or record.get('name') != key(name) or record.get('preset_id') != preset_id):
        raise ToolError('CONFIRMATION_EXPIRED: inspect impact and obtain approval again')
    try:
        await api.request('DELETE', record['path'], kind, body={'token': record['token']}, expected_instance=target[1])
    except ToolError as exc:
        if not write_result_unconfirmed(exc) and not str(exc).startswith('TARGET_INSTANCE_MISMATCH:'):
            raise
        try:
            await api.request('GET', record['path'] + '/deletion-impact', kind + '_impact', expected_instance=target[1])
            observation = 'the original target still exists'
        except ToolError:
            observation = 'the original target could not be verified'
        raise ToolError(f'DELETION_UNCONFIRMED: {observation}; inspect the original target before retrying') from exc
    return {'name': name, 'deleted': True, **({'preset_id': preset_id} if preset_id else {})}


def register_equipment_tools(server: FastMCP, api: EquipmentHTTP):
    @server.tool(annotations=READ)
    async def equipment_list(query: Query | MISSING = UNSET, equipment_type: Kind | None | MISSING = UNSET,
                             archive_filter: Archive | MISSING = UNSET, sort_by: Ordering | MISSING = UNSET,
                             continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment by name or product name. Filter by type and archive status, then sort and paginate."""
        target = await target_binding(api)
        if continue_with and any(v is not UNSET for v in (query, equipment_type, archive_filter, sort_by, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        query = '' if query is UNSET else query
        equipment_type = None if equipment_type is UNSET else equipment_type
        archive_filter = 'active' if archive_filter is UNSET else archive_filter
        sort_by = 'name_asc' if sort_by is UNSET else sort_by
        limit = 50 if limit is UNSET else limit
        args = dict(query=query, equipment_type=equipment_type, archive_filter=archive_filter, sort_by=sort_by, limit=limit)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'equipment_list', target, {}, {k: (v, d) for k, v, d in [('query', query, ''), ('equipment_type', equipment_type, None), ('archive_filter', archive_filter, 'active'), ('sort_by', sort_by, 'name_asc'), ('limit', limit, 50)]})
        result = page_view(await listing(api, 'equipment', args['query'], args['archive_filter'], args['sort_by'], cursor, args['limit'], args['equipment_type'], expected_instance=target[1]), 'equipment')
        return await save_page(ctx, 'equipment_list', target, {}, args, result)

    @server.tool(annotations=READ)
    async def equipment_get(name: Name, include_archived: bool = False) -> dict:
        """Get one equipment item and equipment group references by its unique name."""
        target = await target_binding(api)
        return device_view(await resolve(api, 'equipment', name, archived=include_archived, expected_instance=target[1]))

    @server.tool(annotations=READ)
    async def optical_train_list(query: Query | MISSING = UNSET, archive_filter: Archive | MISSING = UNSET, sort_by: Ordering | MISSING = UNSET,
                                 continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search equipment groups by group or member name, with archive filter, sorting and pagination."""
        target = await target_binding(api)
        if continue_with and any(v is not UNSET for v in (query, archive_filter, sort_by, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        query = '' if query is UNSET else query
        archive_filter = 'active' if archive_filter is UNSET else archive_filter
        sort_by = 'name_asc' if sort_by is UNSET else sort_by
        limit = 50 if limit is UNSET else limit
        args = dict(query=query, archive_filter=archive_filter, sort_by=sort_by, limit=limit)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'optical_train_list', target, {}, {k: (v, d) for k, v, d in [('query', query, ''), ('archive_filter', archive_filter, 'active'), ('sort_by', sort_by, 'name_asc'), ('limit', limit, 50)]})
        result = page_view(await listing(api, 'train', args['query'], args['archive_filter'], args['sort_by'], cursor, args['limit'], expected_instance=target[1]), 'train')
        return await save_page(ctx, 'optical_train_list', target, {}, args, result)

    @server.tool(annotations=READ)
    async def optical_train_get(name: Name, include_archived: bool = False) -> dict:
        """Get an equipment group and its members by unique name."""
        target = await target_binding(api)
        return train_view(await resolve(api, 'train', name, archived=include_archived, expected_instance=target[1]))


    @server.tool(annotations=READ)
    async def equipment_preset_list(camera: Name) -> dict:
        """List saved capture presets for the named camera."""
        target = await target_binding(api)
        item = await resolve(api, 'equipment', camera, expected_instance=target[1])
        return await api.request('GET', f'equipment/{item["id"]}/presets', 'presets', expected_instance=target[1])


    @server.tool(annotations=READ)
    async def equipment_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect device deletion effects; obtain explicit user approval before using its confirmation."""
        return await deletion_impact(api, ctx, 'equipment', name)

    @server.tool(annotations=READ)
    async def optical_train_deletion_impact(name: Name, *, ctx: Context) -> dict:
        """Inspect equipment group deletion effects before requesting user approval."""
        return await deletion_impact(api, ctx, 'train', name)

    @server.tool(annotations=READ)
    async def equipment_preset_deletion_impact(camera: Name, preset_id: CanonicalID, *, ctx: Context) -> dict:
        """Inspect preset deletion effects before requesting user approval."""
        return await deletion_impact(api, ctx, 'preset', camera, preset_id)


def register_equipment_write_tools(server: FastMCP, api: EquipmentHTTP):
    @server.tool(annotations=WRITE)
    async def equipment_preset_create(camera: Name, parameters: CaptureParameters) -> dict:
        """Save capture parameters for a camera; created=false means the backend found a matching preset."""
        target = await target_binding(api)
        item = await resolve(api, 'equipment', camera, expected_instance=target[1])
        return await api.request('POST', f'equipment/{item["id"]}/presets', 'preset_result',
                                 body=parameters.model_dump(exclude_unset=True), expected_instance=target[1])

    @server.tool(annotations=DELETE)
    async def equipment_preset_delete(camera: Name, preset_id: CanonicalID, confirmation: str | None = None,
                                      confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete a preset after inspecting its impact and obtaining explicit user approval."""
        return await delete_confirmed(api, ctx, 'preset', camera, confirmation, confirmed, preset_id)

    @server.tool(annotations=WRITE)
    async def equipment_create(equipment_type: Kind, name: Name, product_name: ProductName, notes: Notes = None,
                               technical_fields: TechnicalFields | None = None) -> dict:
        """Register equipment. name identifies this instance; product_name is the model and can be shared.

        Example: equipment_type=camera, name=Main camera, product_name=ASI2600MM.
        """
        return device_view(await api.request('POST', 'equipment', 'equipment', body={
            'equipment_type': equipment_type, 'name': name, 'product_name': product_name, 'notes': notes,
            **(technical_fields.model_dump(exclude_unset=True) if technical_fields else {})}))

    @server.tool(annotations=WRITE)
    async def equipment_update(name: Name, new_name: Name | MISSING = UNSET, product_name: ProductName | MISSING = UNSET,
                               notes: Notes | MISSING = UNSET, technical_fields: TechnicalFields | MISSING = UNSET) -> dict:
        """Update an equipment instance by its exact current name.

        new_name is its new instance name, not the product model. Omit fields to keep them;
        pass null for notes only when the user explicitly asks to clear notes.
        Returns changed and cleared visible fields.
        """
        target = await target_binding(api)
        changes = {k: v for k, v in [('name', new_name), ('product_name', product_name)] if v is not UNSET}
        if notes is not UNSET:
            changes['notes'] = notes
        if technical_fields is not UNSET:
            changes.update(technical_fields.model_dump(exclude_unset=True))
        if not changes:
            raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
        result = await api.request('POST', 'equipment/by-name/update', 'equipment_update',
                                   body={'name': name, 'changes': changes}, expected_instance=target[1])
        return {**device_view(result['after']), 'changed': result['changed'], 'cleared': result['cleared']}

    @server.tool(annotations=WRITE)
    async def equipment_set_archived(name: Name, archived: bool) -> dict:
        """Archive or restore an equipment item by exact name; archived=true archives, false restores."""
        target = await target_binding(api)
        return device_view(await api.request('POST', 'equipment/by-name/archive', 'equipment',
                                             body={'name': name, 'archived': archived}, expected_instance=target[1]))

    @server.tool(annotations=WRITE)
    async def optical_train_create(name: Name, notes: Notes = None, camera: str | None = None,
                                   primary_optics: str | None = None, accessory: str | None = None,
                                   filters: list[str] = [], other: list[str] = []) -> dict:
        """Create a group using exact existing equipment instance names.

        Camera, primary optics and accessory are single names; filters and other are lists,
        e.g. filters=[Ha filter, OIII filter]. Each member must have the appropriate type.
        """
        values = {'camera': camera, 'primary_optics': primary_optics, 'accessory': accessory,
                  'filters': filters, 'other': other}
        target = await target_binding(api)
        body = {'name': name, 'notes': notes, **member_fields(values)}
        return train_view(await api.request('POST', 'optical-trains', 'train', body=body, expected_instance=target[1]))

    @server.tool(annotations=WRITE)
    async def optical_train_update(name: Name, new_name: Name | MISSING = UNSET, notes: Notes | MISSING = UNSET,
                                   camera: str | None | MISSING = UNSET, primary_optics: str | None | MISSING = UNSET,
                                   accessory: str | None | MISSING = UNSET, filters: list[str] | MISSING = UNSET,
                                   other: list[str] | MISSING = UNSET) -> dict:
        """Update a group by exact current name. Omitted fields are unchanged; null clears
        notes or a single member; [] clears a list. Never supply empty values unless requested.
        Returns changed and cleared visible fields.
        """
        target = await target_binding(api)
        changes = {k: v for k, v in [('camera', camera), ('primary_optics', primary_optics), ('accessory', accessory),
                                     ('filters', filters), ('other', other)] if v is not UNSET}
        if new_name is UNSET and notes is UNSET and not changes:
            raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
        body = {}
        if new_name is not UNSET:
            body['name'] = new_name
        if notes is not UNSET:
            body['notes'] = notes
        body.update(member_fields(changes))
        result = await api.request('POST', 'optical-trains/by-name/update', 'train_update',
                                   body={'name': name, 'changes': body}, expected_instance=target[1])
        return {**train_view(result['after']), 'changed': result['changed'], 'cleared': result['cleared']}

    @server.tool(annotations=WRITE)
    async def optical_train_set_archived(name: Name, archived: bool) -> dict:
        """Archive or restore an equipment group by exact name; archived=true archives, false restores."""
        target = await target_binding(api)
        return train_view(await api.request('POST', 'optical-trains/by-name/archive', 'train',
                                            body={'name': name, 'archived': archived}, expected_instance=target[1]))

    @server.tool(annotations=DELETE)
    async def equipment_delete(name: Name, confirmation: str | None = None,
                               confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete equipment after impact inspection and explicit user approval."""
        return await delete_confirmed(api, ctx, 'equipment', name, confirmation, confirmed)

    @server.tool(annotations=DELETE)
    async def optical_train_delete(name: Name, confirmation: str | None = None,
                                   confirmed: bool = False, *, ctx: Context) -> dict:
        """Delete a group after impact inspection and explicit user approval."""
        return await delete_confirmed(api, ctx, 'train', name, confirmation, confirmed)
