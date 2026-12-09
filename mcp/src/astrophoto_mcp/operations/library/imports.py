"""Asset import submission, progress, and subframe append."""

import re
from uuid import uuid4

from fastmcp.exceptions import ToolError

from ...api import status
from ...api.errors import canonical_id
from ...protocol.payloads import capture_fields, compact, resource
from .payloads import equipment_fields

TASK_PATTERN = re.compile(r'IMP-[A-F0-9]{8}')


async def import_asset(client, origins, *, asset_type, name, source_paths, notes, equipment, frame_type,
                       calibration_state, master_type, source_collection_name, capture, project_name,
                       project_folder, bias_calibration_state):
    target = await status.target_binding(client.api)
    config = {'kind': resource(asset_type), 'name': name,
              **compact(notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                        master_type=master_type, source_collection_name=source_collection_name,
                        bias_calibration_state=bias_calibration_state),
              **capture_fields(capture)}
    if asset_type in ('master_frame', 'image_result'):
        config['asset_type'] = asset_type
    if equipment is not None:
        config.update(equipment_fields(equipment))
    if project_name is None and project_folder != '/':
        raise ToolError('INVALID_ARGUMENT: project_folder requires project_name')
    project = {'project_name': project_name, 'parent_path': project_folder} if project_name is not None else None
    return await client.submit(source_paths, config, project=project, expected_instance=target[1], origins=origins)


async def import_status(client, origins, *, task):
    if not TASK_PATTERN.fullmatch(task):
        try:
            canonical_id(task)
        except ToolError:
            raise ToolError('INVALID_TASK: use the task number or operation UUID returned by the import') from None
    reference, instance = await origins.resolve(task) if origins is not None else (None, None)
    result = await client.api.import_request('GET', 'catalog-import/' + (reference or task), result='operation_status',
                                             expected_instance=instance)
    receipt = result['receipt']
    binding_error = receipt.get('binding_error')
    output = {'task': task, 'status': result['status'], 'phase': result['phase'],
              **{k: receipt[k] for k in ('total', 'processed', 'copied', 'skipped', 'failed') if k in receipt}}
    if 'errors' in receipt:
        output['errors'] = [{key: item[key] for key in ('entry', 'code', 'event_id', 'stage', 'reason_code') if key in item}
                            for item in receipt['errors']]
    output['imported'] = receipt.get('copied', 0)
    if binding_error is not None:
        output['binding_error'] = {key: binding_error[key] for key in ('code', 'stage', 'reason_code', 'event_id')
                                   if key in binding_error}
    if receipt.get('project_reference'):
        output['project_reference'] = receipt['project_reference']
    if receipt.get('project_error'):
        output['project_error'] = {key: receipt['project_error'][key]
                                   for key in ('code', 'stage', 'reason_code', 'event_id')
                                   if key in receipt['project_error']}
    if result.get('error'):
        output['error'] = {key: result['error'][key] for key in ('code', 'stage', 'reason_code', 'event_id')
                           if key in result['error']}
    if receipt.get('catalog_name'):
        output['asset'] = {'name': receipt['catalog_name'], 'asset_type': receipt['asset_type']}
    return output


async def add_subframes(client, origins, *, collection_name, source_paths):
    target = await status.target_binding(client.api)
    operation_id = str(uuid4())
    if origins is not None:
        await origins.record(operation_id, target[1])
    result = await client.api.import_request('POST', 'named/append',
                                             body={'name': collection_name, 'sources': source_paths,
                                                   'operation_id': operation_id},
                                             result='operation', expected_instance=target[1])
    return {'task': result['task'], 'status': 'queued', 'collection_name': collection_name}
