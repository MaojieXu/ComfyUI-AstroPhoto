"""Library asset queries and edits."""

from fastmcp.exceptions import ToolError

from ...api import status
from ...api.library.views import comparison_view, public
from ...protocol.annotations import UNSET

from ...protocol.pagination import load_page, page_arguments, save_page
from ...protocol.payloads import capture_fields, compact, patch
from .payloads import equipment_fields


async def deletion_binding(api):
    identity = (await api.status_payload()).get('storage_instance_id')
    if not isinstance(identity, str) or not identity:
        raise ToolError('INSTANCE_IDENTITY_UNAVAILABLE: cannot bind deletion confirmation to the host')
    return [str(api.base_url), identity]


async def list_assets(client, ctx, *, query, asset_type, frame_type, master_type, calibration_state,
                      equipment_group, filter_name, camera, capture, project_name, unknown, sort_by,
                      limit, continue_with):
    api = client.api
    supplied = {
        'query': query, 'asset_type': asset_type, 'frame_type': frame_type, 'master_type': master_type,
        'calibration_state': calibration_state, 'equipment_group': equipment_group, 'filter_name': filter_name,
        'camera': camera, 'capture': UNSET if capture is UNSET else (
            capture.model_dump(exclude_unset=True) if capture is not None else None),
        'project_name': project_name, 'unknown': unknown, 'sort_by': sort_by, 'limit': limit,
        'continue_with': continue_with,
    }
    args, continue_with = page_arguments(supplied, {
        'query': '', 'asset_type': None, 'frame_type': None, 'master_type': None, 'calibration_state': None,
        'equipment_group': None, 'filter_name': None, 'camera': None, 'capture': None, 'project_name': None,
        'unknown': [], 'sort_by': 'name_asc', 'limit': 50,
    })
    if len(set(args['unknown'])) != len(args['unknown']):
        raise ToolError('INVALID_ARGUMENT: repeated unknown field')
    target = await status.target_binding(api)
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_list', target, {})
    params = compact(q=args['query'], frame_type=args['frame_type'], master_type=args['master_type'],
                     calibration_state=args['calibration_state'],
                     equipment=args['equipment_group'], filter=args['filter_name'], camera=args['camera'],
                     sort=args['sort_by'], asset_type=args['asset_type'], project_name=args['project_name'],
                     unknown=','.join(args['unknown']) or None)
    if args['capture'] is not None:
        params.update({name: value for name, value in args['capture'].items() if value is not None})
    result = await client.page('assets', params, cursor, args['limit'], expected_instance=target[1])
    result['items'] = [public(row) for row in result['items']]
    return await save_page(ctx, 'library_list', target, {}, args, result)


async def get_asset(client, name):
    target = await status.target_binding(client.api)
    resolved = await client.resolve(name, expected_instance=target[1])
    row = resolved['resource']
    result = public(row)
    if row['asset_type'] == 'subframe_collection':
        masters = resolved.get('calibration_masters')
        if not isinstance(masters, dict) or not isinstance(masters.get('items'), list):
            raise ToolError('INVALID_RESPONSE: missing calibration masters')
        for master in masters['items']:
            if (not isinstance(master, dict) or master.get('status') not in ('match', 'difference', 'unknown')
                    or not isinstance(master.get('warnings'), list)
                    or any(not isinstance(w, str) for w in master['warnings'])):
                raise ToolError('INVALID_RESPONSE: invalid calibration master')
        result['calibration_masters'] = [
            {**public(master), 'status': master['status'], 'warnings': master.get('warnings', []),
             'comparison': comparison_view(master['comparison'], row, master)}
            for master in masters['items']
        ]
    return result


async def update_asset(client, *, name, new_name, notes, equipment, frame_type, calibration_state,
                       master_type, source_collection_name, capture, bias_calibration_state):
    target = await status.target_binding(client.api)
    changes = {**patch(name=new_name, notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                       master_type=master_type, source_collection_name=source_collection_name,
                       bias_calibration_state=bias_calibration_state),
               **capture_fields(capture), **equipment_fields(equipment)}
    if not changes:
        raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
    result = await client.named_request('POST', 'named/update', body={'name': name, 'patch': changes},
                                        expected_instance=target[1])
    if not isinstance(result.get('updated_fields'), list) or not isinstance(result.get('cleared_fields'), list):
        raise ToolError('INVALID_RESPONSE: invalid update receipt')
    updated = public(result.get('resource'))
    updated['updated_fields'] = result['updated_fields']
    updated['cleared_fields'] = result['cleared_fields']
    return updated
