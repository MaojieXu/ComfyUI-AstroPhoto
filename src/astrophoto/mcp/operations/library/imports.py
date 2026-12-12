"""Asset import submission, progress, and subframe append."""

from uuid import uuid4

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, evidence_for
from ...api.errors import ImportOutcomeUnknown, ImportSchedulingError, canonical_id
from ...api.library import models
from ...api.library.errors import catalog_failure
from ...protocol.binding import target_binding
from ...protocol.payloads import capture_fields, compact, resource
from . import failure, unexpected_output
from .payloads import equipment_fields

CREDENTIAL_VERSION = 'v1'
INVALID_TASK = ('INVALID_TASK: use the complete task credential returned by the import; a short task number, '
                'a bare operation UUID or another storage cannot locate the task')


def encode_task(source_instance_id, operation_id):
    """Return the credential that names both the accepting storage and the full operation UUID."""
    return f'{CREDENTIAL_VERSION}.{source_instance_id}.{operation_id}'


def task_number(operation_id):
    """Return the short task number the storage derives from the operation UUID."""
    return 'IMP-' + operation_id.replace('-', '')[:8].upper()


def parse_task(task):
    """Split a task credential into the storage that accepted it and the operation UUID."""
    parts = task.split('.') if isinstance(task, str) else ()
    if len(parts) != 3 or parts[0] != CREDENTIAL_VERSION:
        raise ToolError(INVALID_TASK)
    for value in parts[1:]:
        try:
            canonical_id(value)
        except ToolError:
            raise ToolError(INVALID_TASK) from None
    return parts[1], parts[2]


async def import_asset(services, *, asset_type, name, source_paths, notes, equipment, frame_type,
                       calibration_state, master_type, capture, project_name, project_folder):
    config = {'kind': resource(asset_type), 'name': name,
              **compact(notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                        master_type=master_type),
              **capture_fields(capture)}
    if asset_type in ('master_frame', 'image_result'):
        config['asset_type'] = asset_type
    if equipment is not None:
        config.update(equipment_fields(equipment))
    if project_name is None and project_folder != '/':
        raise ToolError('INVALID_ARGUMENT: project_folder requires project_name')
    project = {'project_name': project_name, 'parent_path': project_folder} if project_name is not None else None
    target = await target_binding(services)
    operation_id = str(uuid4())
    credential = encode_task(target[1], operation_id)
    receipt = await submitted(services.imports.submit(target[1], operation_id, source_paths, config, project),
                              credential, operation_id)
    return {'task': credential, 'task_number': receipt['task'], 'operation_id': operation_id, 'status': 'queued'}


async def add_subframes(services, *, collection_name, source_paths):
    target = await target_binding(services)
    operation_id = str(uuid4())
    credential = encode_task(target[1], operation_id)
    receipt = await submitted(services.imports.append(target[1], operation_id, collection_name, source_paths),
                              credential, operation_id)
    return {'task': credential, 'task_number': receipt['task'], 'operation_id': operation_id,
            'status': 'queued', 'collection_name': collection_name}


async def import_status(services, *, task):
    source_instance_id, operation_id = parse_task(task)
    # Bind only to report availability; the credential, never the current instance, selects the task.
    await target_binding(services)
    try:
        result = await services.imports.status(source_instance_id, operation_id)
    except StorageError as exc:
        raise failure(exc) from exc
    try:
        status = models.ImportStatus.model_validate(result)
    except ValidationError:
        raise unexpected_output('import receipt') from None
    if status.operation_id != operation_id:
        raise unexpected_output('import receipt')
    receipt = result['receipt']
    output = {'task': task, 'task_number': task_number(operation_id), 'operation_id': operation_id,
              'status': status.status, 'phase': status.phase,
              **{key: receipt[key] for key in ('total', 'processed', 'copied', 'skipped', 'failed') if key in receipt}}
    if 'errors' in receipt:
        output['errors'] = [{key: item[key] for key in ('entry', 'code', 'stage', 'reason_code') if key in item}
                            for item in receipt['errors']]
    output['imported'] = receipt.get('copied', 0)
    if binding_error := receipt.get('binding_error'):
        output['binding_error'] = {key: binding_error[key] for key in ('code', 'stage', 'reason_code')
                                   if key in binding_error}
    if project_reference := receipt.get('project_reference'):
        output['project_reference'] = project_reference
    if project_error := receipt.get('project_error'):
        output['project_error'] = {key: project_error[key] for key in ('code', 'stage', 'reason_code')
                                   if key in project_error}
    if result.get('error'):
        output['error'] = {key: result['error'][key] for key in ('code', 'stage', 'reason_code')
                           if key in result['error']}
    if receipt.get('catalog_name'):
        output['asset'] = {'name': receipt['catalog_name'], 'asset_type': receipt['asset_type']}
    return output


async def submitted(pending, credential, operation_id):
    """Verify the receipt of one submission, keeping the credential when it cannot be confirmed."""
    try:
        receipt = await pending
    except StorageError as exc:
        raise submission_failure(exc, credential, operation_id) from exc
    if receipt['operation_id'] != operation_id or receipt['task'] != task_number(operation_id):
        raise ImportOutcomeUnknown(credential, operation_id)
    return receipt


def submission_failure(exc, credential, operation_id):
    """Return the tool error that keeps a rejected, unscheduled or unconfirmed task recoverable."""
    if exc.code == 'IMPORT_OUTCOME_UNKNOWN':
        return ImportOutcomeUnknown(credential, operation_id)
    if exc.code == 'IMPORT_SCHEDULING_FAILED':
        if (exc.details or {}).get('operation_id') != operation_id:
            return ImportOutcomeUnknown(credential, operation_id)
        evidence = evidence_for(exc)
        message, _ = catalog_failure(exc.code, {"operation_id": operation_id, "task": task_number(operation_id)},
                                     {'stage': evidence.stage, 'reason_code': evidence.reason_code})
        return ImportSchedulingError(
            f'{message}; the task is recorded but not scheduled; check library_import_status(task={credential!r}) '
            'and do not submit it again', credential, operation_id)
    return failure(exc)
