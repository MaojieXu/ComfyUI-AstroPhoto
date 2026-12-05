"""Name-based tools for the four catalog asset types."""
import re
import secrets
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, MISSING, ValidationError

from ..clients.catalog import DELETE, READ, UNSET, WRITE, CatalogClient, capture_fields, compact, patch, resource, subframe_path, validate_summary, view
from .catalog_models import (AssetType, CalibrationState, CaptureParameters, DatedSort, EquipmentBinding,
                             FrameType, Limit, LogicalPath, Name, Notes, Path, equipment_fields)
from ..clients.equipment import key as name_key
from ..runtime.session import get_state, set_state
from ..runtime.import_origins import resolved_operation, prepare_operation
from ..runtime.continuation import load_page, save_page, prepare_query, page_with_cursor, target_binding as pagination_target_binding
from ..clients.errors import canonical_id
from ..clients.contracts import OpaquePage

Sources = Annotated[list[Path], Field(min_length=1, max_length=1000)]
CalibrationType = Literal['dark', 'flat', 'bias', 'dark_flat']
UnknownField = Literal['frame_type', 'master_type', 'calibration_state', 'exposure_seconds', 'iso', 'gain', 'offset',
                       'temperature_c', 'binning', 'readout_mode', 'equipment', 'filter', 'camera']
FileName = Annotated[str, Field(min_length=1, description='Exact filename; it must be unique in the collection.')]


def public(row):
    result = view(row)
    result.pop('reference', None)
    result.pop('workspace', None)
    if isinstance(result.get('source_collection'), dict):
        result['source_collection'].pop('reference', None)
    return result


def comparison_view(fields, collection=None, master=None):
    if not isinstance(fields, dict) or not fields:
        raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
    group_info = public(collection) if collection is not None else {}
    master_info = public(master) if master is not None else {}
    result = {}
    for key, item in fields.items():
        if (not isinstance(key, str) or not isinstance(item, dict)
                or not {'status', 'actual', 'expected'} <= item.keys()
                or item['status'] not in ('match', 'difference', 'unknown')):
            raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
        result[key] = {'status': item['status']}
        if key == 'camera_id' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('camera'), master=master_info.get('camera'))
        elif key == 'equipment_train_id' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('equipment_group'), master=master_info.get('equipment_group'))
        elif key == 'filter' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('filter_name') or group_info.get('filter_state'),
                               master=master_info.get('filter_name') or master_info.get('filter_state'))
        else:
            result[key].update(collection=item['actual'], master=item['expected'])
    return result


def named_resource(row):
    return f"{resource(row['asset_type'])}/{row['id']}"


async def resolve_name(client, name, kind=None, *, expected_instance=None, file_path=None, file_name=None):
    body = compact(name=name, asset_type=kind, file_path=file_path, file_name=file_name)
    result = await client.api.request_object('POST', 'library/resolve', body=body,
                                             expected_instance=expected_instance)
    row = result.get('resource') if isinstance(result, dict) else None
    validate_summary(row)
    if name_key(row['name']) != name_key(name) or (kind is not None and row['asset_type'] != kind):
        raise ToolError('INVALID_RESPONSE: catalog resolution identifies a different asset')
    if result.get('kind') != resource(row['asset_type']):
        raise ToolError('INVALID_RESPONSE: invalid catalog resource kind')
    return result


def register_catalog_tools(server: FastMCP, client: CatalogClient):
    api = client.api

    def target_binding():
        return [str(api.base_url)]

    async def deletion_binding():
        _, status = await api._send('GET', 'status')
        identity = status.get('storage_instance_id')
        if not isinstance(identity, str) or not identity:
            raise ToolError('INSTANCE_IDENTITY_UNAVAILABLE: cannot bind deletion confirmation to the host')
        return [str(api.base_url), identity]

    async def named_delete(ctx, name, file_path, file_name, confirmation, confirmed):
        if file_path is not None and file_name is not None:
            raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
        target = await deletion_binding()
        selection = compact(name=name, file_path=file_path, file_name=file_name)
        body = dict(selection)
        if confirmation:
            if not confirmed:
                raise ToolError('USER_CONFIRMATION_REQUIRED: request explicit user approval')
            record = await get_state(ctx, 'deletion:' + confirmation)
            if (not isinstance(record, dict) or record.get('expires', 0) < time.time()
                    or record.get('target') != target or record.get('selection') != selection):
                raise ToolError('CONFIRMATION_EXPIRED: inspect impact again')
            body.update(expected_id=record['asset'], expected_member_id=record['member'],
                        impact_revision=record['revision'])
        elif confirmed:
            raise ToolError('CONFIRMATION_REQUIRED: inspect deletion impact first')
        return await api.request_object('POST', 'library/named/delete', body=body, expected_instance=target[-1])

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
        if continue_with and any(v is not UNSET for v in (query, asset_type, frame_type, master_type, calibration_state, equipment_group, filter_name, camera, capture, project_name, unknown, sort_by, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        query = '' if query is UNSET else query
        asset_type = None if asset_type is UNSET else asset_type
        frame_type = None if frame_type is UNSET else frame_type
        master_type = None if master_type is UNSET else master_type
        calibration_state = None if calibration_state is UNSET else calibration_state
        equipment_group = None if equipment_group is UNSET else equipment_group
        filter_name = None if filter_name is UNSET else filter_name
        camera = None if camera is UNSET else camera
        capture = None if capture is UNSET else capture
        project_name = None if project_name is UNSET else project_name
        unknown = [] if unknown is UNSET else unknown
        if len(set(unknown)) != len(unknown):
            raise ToolError('INVALID_ARGUMENT: repeated unknown field')
        sort_by = 'name_asc' if sort_by is UNSET else sort_by
        limit = 50 if limit is UNSET else limit
        route = 'assets'
        params = compact(q=query, frame_type=frame_type, master_type=master_type, calibration_state=calibration_state,
                         equipment=equipment_group, filter=filter_name, camera=camera, sort=sort_by,
                         asset_type=asset_type, project_name=project_name, unknown=','.join(unknown) or None)
        if capture is not None:
            params.update({key: value for key, value in capture.model_dump(exclude_unset=True).items() if value is not None})
        args = dict(route=route, params=params, limit=limit)
        cursor = None
        target = await pagination_target_binding(api)
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'library_list', target, {})
        result = await client.page(args['route'], args['params'], cursor, args['limit'], expected_instance=target[1])
        result['items'] = [public(row) for row in result['items']]
        return await save_page(ctx, 'library_list', target, {}, args, result)

    @server.tool(annotations=READ)
    async def library_get(name: Name) -> dict:
        """Get a library asset by its unique name, including recorded metadata and relationships.

        Args:
            name: Unique library asset name.
        """
        target = await pagination_target_binding(api)
        resolved = await resolve_name(client, name, expected_instance=target[1])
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

    @server.tool(annotations=READ)
    async def library_list_subframes(collection_name: Name, limit: Limit | MISSING = UNSET, continue_with: str | None = None, *, ctx: Context) -> dict:
        """List registered files in a subframe collection. Capture parameters belong to the collection.

        Args:
            collection_name: Unique subframe collection name.
            limit: Maximum files per page.
            continue_with: Short continuation returned by this tool.
        """
        if continue_with and limit is not UNSET:
            raise ToolError('CONTINUATION_MISMATCH: do not provide limit with continue_with')
        limit = 50 if limit is UNSET else limit
        target = await pagination_target_binding(api)
        identity = {'collection_name': name_key(collection_name)}
        args, cursor = {'limit': limit}, None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'library_list_subframes', target, identity)
        scope = ['named/subframes', {'name': collection_name}]
        page = prepare_query({}, args['limit'], cursor, scope)
        body = {'name': collection_name, **page}
        if cursor is not None:
            body['expected_collection_id'] = args['collection_id']
        raw = await api.request_object('POST', 'library/named/subframes', body=body, expected_instance=target[1])
        try:
            OpaquePage.model_validate(raw)
            canonical_id(raw.get('collection_id'))
        except (ToolError, ValidationError):
            raise ToolError('INVALID_RESPONSE: invalid collection identity or page') from None
        if cursor is not None and raw['collection_id'] != args['collection_id']:
            raise ToolError('INVALID_RESPONSE: subframe page identifies a different collection')
        args['collection_id'] = raw['collection_id']
        result = page_with_cursor(raw, scope)
        items = []
        for item in result['items']:
            path = subframe_path(item, raw['collection_id'])
            items.append(compact(file_name=item['file_name'], file_path=path, size_bytes=item['size_bytes']))
        result['items'] = items
        return await save_page(ctx, 'library_list_subframes', target, identity, args, result)

    @server.tool(annotations=READ)
    async def library_inspect_folder(folder_path: Path, limit: Limit | MISSING = UNSET, continue_with: str | None = None, *, ctx: Context) -> dict:
        """List files in a server folder without reading image or video metadata.

        Args:
            folder_path: Absolute folder path on the ComfyUI host.
            limit: Maximum files per page.
            continue_with: Short continuation returned by this tool.
        """
        if continue_with and limit is not UNSET:
            raise ToolError('CONTINUATION_MISMATCH: do not provide limit with continue_with')
        limit = 100 if limit is UNSET else limit
        target = await pagination_target_binding(api)
        identity = {'folder_path': folder_path}
        args, cursor = {'limit': limit}, None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'library_inspect_folder', target, identity, {'limit': (limit, 100)})
        result = await client.page('source-folder', {}, cursor, args['limit'], body={'path': folder_path}, expected_instance=target[1])
        result['folder_path'] = folder_path
        result['items'] = [{'relative_path': name} for name in result['items']]
        return await save_page(ctx, 'library_inspect_folder', target, identity, args, result)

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
        target = await pagination_target_binding(api)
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
        return await client.submit(source_paths, config, project=project, expected_instance=target[1])

    @server.tool(annotations=READ)
    async def library_import_status(task: str) -> dict:
        """Get the progress and result of an import or subframe append.

        Args:
            task: Short task number or the operation UUID from an unconfirmed import result.
        """
        if not re.fullmatch(r'IMP-[A-F0-9]{8}', task):
            try:
                canonical_id(task)
            except ToolError:
                raise ToolError('INVALID_TASK: use the task number or operation UUID returned by the import') from None
        result = await api.request('GET', 'catalog-import/' + resolved_operation(task), result='operation_status')
        receipt = result['receipt']
        binding_error = receipt.get('binding_error')
        output = {'task': task, 'status': result['status'], 'phase': result['phase'],
                  **{k: receipt[k] for k in ('total', 'processed', 'copied', 'skipped', 'failed') if k in receipt}}
        if 'errors' in receipt:
            output['errors'] = [{'entry': item['entry'], 'code': item['code']} for item in receipt['errors']]
        output['imported'] = receipt.get('copied', 0)
        if binding_error is not None:
            output['binding_error'] = {'code': binding_error['code']}
        if receipt.get('project_reference'):
            output['project_reference'] = receipt['project_reference']
        if receipt.get('project_error'):
            output['project_error'] = {'code': receipt['project_error']['code']}
        if result.get('error'):
            output['error'] = {'code': result['error']['code']}
        if receipt.get('catalog_name'):
            output['asset'] = {'name': receipt['catalog_name'], 'asset_type': receipt['asset_type']}
        return output

    @server.tool(annotations=WRITE)
    async def library_add_subframes(collection_name: Name, source_paths: Sources) -> dict:
        """Add files from one folder to an existing collection without changing its capture parameters.

        Args:
            collection_name: Unique name of the existing subframe collection.
            source_paths: One host folder containing the subframes to add.
        """
        target = await pagination_target_binding(api)
        operation_id = str(uuid4())
        await prepare_operation(operation_id, target[1])
        result = await api.request('POST', 'named/append', body={'name': collection_name, 'sources': source_paths,
                                                                  'operation_id': operation_id},
                                   result='operation', expected_instance=target[1])
        return {'task': result['task'], 'status': 'queued', 'collection_name': collection_name}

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
        target = await pagination_target_binding(api)
        changes = {**patch(name=new_name, notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                           master_type=master_type, source_collection_name=source_collection_name,
                           bias_calibration_state=bias_calibration_state),
                   **capture_fields(capture), **equipment_fields(equipment)}
        if not changes:
            raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
        result = await api.request_object('POST', 'library/named/update', body={'name': name, 'patch': changes},
                                          expected_instance=target[1])
        if not isinstance(result.get('updated_fields'), list) or not isinstance(result.get('cleared_fields'), list):
            raise ToolError('INVALID_RESPONSE: invalid update receipt')
        updated = public(result.get('resource'))
        updated['updated_fields'] = result['updated_fields']
        updated['cleared_fields'] = result['cleared_fields']
        return updated

    async def batch_request(route, items, target, **fields):
        response = await api.request_object('POST', 'library/' + route, body={'items': items, **fields},
                                            expected_instance=target[-1])
        rows = response.get('items') if isinstance(response, dict) else None
        if not isinstance(rows, list) or len(rows) != len(items):
            raise ToolError('INVALID_RESPONSE: batch outcome may be unknown; inspect original assets')
        for item, row in zip(items, rows, strict=True):
            if not isinstance(row, dict) or row.get('status') not in ('succeeded', 'failed'):
                raise ToolError('INVALID_RESPONSE: invalid batch result')
            if item.get('name') is not None and (not isinstance(row.get('name'), str)
                                                or name_key(row['name']) != name_key(item['name'])):
                raise ToolError('INVALID_RESPONSE: batch result identifies a different asset')
            if item.get('id') is not None and (row.get('id') != item['id'] or row.get('kind') != item['kind']
                    or (item.get('member_id') is not None and row.get('member_id') != item['member_id'])):
                raise ToolError('INVALID_RESPONSE: batch result identifies a different asset')
            if row['status'] == 'failed':
                error = row.get('error')
                if not isinstance(error, dict) or not isinstance(error.get('code'), str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', error['code']):
                    raise ToolError('INVALID_RESPONSE: invalid batch error')
                row['error'] = {'code': error['code']}
            elif not isinstance(row.get('result'), dict):
                raise ToolError('INVALID_RESPONSE: invalid batch result')
        return rows

    async def save_confirmation(ctx, prefix, target, identity, **payload):
        code = secrets.token_hex(16).upper()
        await set_state(ctx, prefix + code, {'target': target, **identity, **payload, 'expires': time.time() + 600})
        return code

    async def read_confirmation(ctx, prefix, confirmation, confirmed, target, identity, *, preview_message, expired_message):
        if not confirmation:
            if confirmed:
                raise ToolError('CONFIRMATION_REQUIRED: ' + preview_message)
            return None
        if not confirmed:
            raise ToolError('USER_CONFIRMATION_REQUIRED: request explicit user approval')
        record = await get_state(ctx, prefix + confirmation)
        if (not isinstance(record, dict) or record.get('expires', 0) < time.time()
                or record.get('target') != target or any(record.get(key) != value for key, value in identity.items())):
            raise ToolError('CONFIRMATION_EXPIRED: ' + expired_message)
        return record

    def batch_deletion_targets(rows, *, subframes):
        items = []
        for row in rows:
            if row['status'] != 'succeeded':
                continue
            revision = row['result'].get('impact_revision')
            kind = row.get('kind')
            if (not isinstance(revision, str) or not revision
                    or (kind != 'subframe_collection' if subframes else kind not in ('subframe_collection', 'video', 'image_result'))):
                raise ToolError('INVALID_RESPONSE: invalid ' + ('subframe deletion impact' if subframes else 'deletion impact'))
            try:
                canonical_id(row.get('id'))
                if subframes:
                    canonical_id(row.get('member_id'))
            except ToolError:
                raise ToolError('INVALID_RESPONSE: invalid ' + ('subframe deletion target' if subframes else 'deletion target')) from None
            item = {'kind': kind, 'id': row['id'], 'impact_revision': revision}
            if subframes:
                item['member_id'] = row['member_id']
            items.append(item)
        if subframes and len({item['member_id'] for item in items}) != len(items):
            raise ToolError('INVALID_ARGUMENT: multiple selections identify the same subframe')
        return items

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
        if len({name_key(name) for name in names}) != len(names):
            raise ToolError('INVALID_ARGUMENT: repeated asset name')
        changes = {**patch(notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                           master_type=master_type, bias_calibration_state=bias_calibration_state),
                   **equipment_fields(equipment), **capture_fields(capture)}
        if not changes:
            raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
        target = await deletion_binding()
        rows = await batch_request('batch-edit', [{'name': name} for name in names], target, patch=changes)
        return {'items': rows}

    @server.tool(annotations=WRITE)
    async def library_apply_preset(names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                   preset_id: str) -> dict:
        """Apply a camera preset's known values to each compatible asset and report individual failures."""
        if len({name_key(name) for name in names}) != len(names):
            raise ToolError('INVALID_ARGUMENT: repeated asset name')
        target = await deletion_binding()
        rows = await batch_request('batch-apply-preset', [{'name': name} for name in names], target,
                                   preset_id=canonical_id(preset_id))
        return {'items': rows}

    @server.tool(annotations=DELETE)
    async def library_batch_remove_subframes(collection_name: Name,
                                             files: Annotated[list[Path], Field(min_length=1, max_length=100)],
                                             selector: Literal['file_name', 'file_path'] = 'file_name',
                                             confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm deletion of selected registered subframes, reporting each result."""
        if len(set(files)) != len(files):
            raise ToolError('INVALID_ARGUMENT: repeated file selection')
        target = await deletion_binding()
        selection = {'collection_name': collection_name, 'files': files, 'selector': selector}
        record = await read_confirmation(ctx, 'batch-subframes:', confirmation, confirmed, target,
                                         {'selection': selection}, preview_message='preview deletion effects first',
                                         expired_message='preview deletion again')
        if record is None:
            rows = await batch_request('batch-deletion-impact',
                [{'name': collection_name, selector: value} for value in files], target)
            items = batch_deletion_targets(rows, subframes=True)
            code = await save_confirmation(ctx, 'batch-subframes:', target, {'selection': selection},
                                           items=items, preview=rows)
            return {'status': 'preview', 'items': [{**row, selector: value} for row, value in zip(rows, files, strict=True)],
                    'confirmation': code}
        results = await batch_request('batch-delete', record['items'], target) if record['items'] else []
        by_member = {row['member_id']: row for row in results}
        rows = []
        for preview, value in zip(record['preview'], files, strict=True):
            row = by_member[preview['member_id']] if preview['status'] == 'succeeded' else preview
            rows.append({**row, 'name': collection_name, selector: value})
        return {'status': 'submitted', 'items': rows}

    @server.tool(annotations=DELETE)
    async def library_batch_remove(names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                   confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview individual deletion effects; submit the confirmation only after explicit user approval."""
        if len({name_key(name) for name in names}) != len(names):
            raise ToolError('INVALID_ARGUMENT: repeated asset name')
        target = await deletion_binding()
        record = await read_confirmation(ctx, 'batch-deletion:', confirmation, confirmed, target,
                                         {'names': names}, preview_message='preview deletion effects first',
                                         expired_message='preview deletion again')
        if record is None:
            rows = await batch_request('batch-deletion-impact', [{'name': name} for name in names], target)
            items = batch_deletion_targets(rows, subframes=False)
            code = await save_confirmation(ctx, 'batch-deletion:', target, {'names': names}, items=items,
                resolved_names={row['id']: row['name'] for row in rows if row['status'] == 'succeeded'},
                failed=[row for row in rows if row['status'] == 'failed'])
            return {'status': 'preview', 'items': rows, 'confirmation': code}
        if not record['items']:
            return {'status': 'submitted', 'items': record['failed']}
        rows = await batch_request('batch-delete', record['items'], target)
        for row in rows:
            row['name'] = record['resolved_names'][row['id']]
        return {'status': 'submitted', 'items': rows + record['failed']}

    @server.tool(annotations=READ)
    async def library_deletion_impact(ctx: Context, name: Name, file_path: Path | None = None, file_name: FileName | None = None) -> dict:
        """Inspect deletion effects; ask the user to approve associated changes before deleting.

        For a single subframe specify its registered path or its unique exact filename.
        Supply the returned confirmation only after the user approves the effects.
        """
        if file_path is not None and file_name is not None:
            raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
        target = await deletion_binding()
        selection = compact(name=name, file_path=file_path, file_name=file_name)
        impact = await api.request_object('POST', 'library/named/deletion-impact', body=selection,
                                          expected_instance=target[-1])
        revision = impact.get('impact_revision')
        if not isinstance(revision, str) or not revision:
            raise ToolError('INVALID_RESPONSE: invalid deletion impact')
        try:
            canonical_id(impact.get('id'))
            if impact.get('member_id') is not None:
                canonical_id(impact['member_id'])
        except ToolError:
            raise ToolError('INVALID_RESPONSE: invalid deletion target') from None
        if (file_path is not None or file_name is not None) != (impact.get('member_id') is not None):
            raise ToolError('INVALID_RESPONSE: deletion impact identifies a different target')
        if target != await deletion_binding():
            raise ToolError('INSTANCE_CHANGED: inspect deletion impact again')
        code = secrets.token_hex(16).upper()
        await set_state(ctx, 'deletion:' + code, {'target': target, 'selection': selection, 'asset': impact['id'],
            'member': impact.get('member_id'), 'revision': revision, 'expires': time.time() + 600})
        return {**impact, 'confirmation': code}

    @server.tool(annotations=DELETE)
    async def library_remove(ctx: Context, name: Name, confirmation: str | None = None, confirmed: bool = False) -> dict:
        """Delete an asset, preserving its external originals, after inspecting relevant effects."""
        result = await named_delete(ctx, name, None, None, confirmation, confirmed)
        return {**result, 'name': name, 'removed': result['deleted']}

    @server.tool(annotations=DELETE)
    async def library_remove_subframe(ctx: Context, collection_name: Name, file_path: Path | None = None,
                                     file_name: FileName | None = None, confirmation: str | None = None,
                                     confirmed: bool = False) -> dict:
        """Delete one managed subframe, preserving its external original."""
        if bool(file_path) == bool(file_name):
            raise ToolError('INVALID_ARGUMENT: provide exactly one file selector')
        result = await named_delete(ctx, collection_name, file_path, file_name, confirmation, confirmed)
        return {**result, 'collection_name': collection_name, 'removed': result['deleted']}

    @server.tool(annotations=READ)
    async def library_find_calibration(collection_name: Name, master_type: CalibrationType | None | MISSING = UNSET,
                                       query: str | MISSING = UNSET, sort_by: DatedSort | MISSING = UNSET, limit: Limit | MISSING = UNSET,
                                       continue_with: str | None = None, *, ctx: Context) -> dict:
        """Find calibration masters and report recorded differences and unknown values without excluding them.

        Args:
            collection_name: Unique subframe collection name.
            master_type: Optional calibration master type.
            query: Search text for the master name.
            sort_by: Sort order for the results.
            limit: Maximum results per page.
            continue_with: Short continuation returned by this tool.
        """
        if continue_with and any(v is not UNSET for v in (master_type, query, sort_by, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        master_type = None if master_type is UNSET else master_type
        query = '' if query is UNSET else query
        sort_by = 'name_asc' if sort_by is UNSET else sort_by
        limit = 50 if limit is UNSET else limit
        target = await pagination_target_binding(api)
        identity = {'collection_name': name_key(collection_name)}
        args = dict(master_type=master_type, query=query, sort_by=sort_by, limit=limit)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'library_find_calibration', target, identity)
        params = compact(collection_name=collection_name, master_type=args['master_type'], q=args['query'], sort=args['sort_by'])
        scope = ['calibration_master', params]
        query_params = prepare_query(params, args['limit'], cursor, scope)
        if cursor is not None:
            query_params['expected_collection_id'] = args['collection_id']
        raw = await api.catalog_request('GET', 'calibration_master', params=query_params, page=True, expected_instance=target[1])
        collection_id = raw.get('collection_id')
        try:
            canonical_id(collection_id)
        except ToolError:
            raise ToolError('INVALID_RESPONSE: invalid collection identity') from None
        if cursor is not None and collection_id != args['collection_id']:
            raise ToolError('INVALID_RESPONSE: calibration page identifies a different collection')
        args['collection_id'] = collection_id
        result = page_with_cursor(raw, scope)
        result['collection_name'] = collection_name
        result['items'] = [{**public(item), 'status': item['status'], 'warnings': item.get('warnings', []),
                            'comparison': comparison_view(item['comparison'])} for item in result['items']]
        return await save_page(ctx, 'library_find_calibration', target, identity, args, result)

    async def calibration_action(ctx, collection_names, master_name, action, confirmation, confirmed):
        target = await deletion_binding()
        collection_names = [name.strip() for name in collection_names]
        if any(not name for name in collection_names):
            raise ToolError('INVALID_ARGUMENT: collection name must not be blank')
        if len({name_key(name) for name in collection_names}) != len(collection_names):
            raise ToolError('INVALID_ARGUMENT: repeated collection')
        body = {'collection_names': collection_names, 'master_name': master_name, 'action': action}

        async def request(preview, tokens=None):
            result = await client.call('POST', 'calibration-bindings/batch',
                                       body={**body, 'preview': preview,
                                             **({'confirmation_tokens': tokens} if tokens is not None else {})},
                                       expected_instance=target[-1])
            items = result.get('items') if isinstance(result, dict) else None
            if (not isinstance(items, list) or len(items) != len(collection_names)
                    or any(not isinstance(item, dict) for item in items)
                    or [item.get('collection_name') for item in items] != collection_names):
                raise ToolError('INVALID_RESPONSE: calibration outcome may be unknown; inspect the collections')
            for item in items:
                if item.get('error') is not None:
                    if not isinstance(item['error'], str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', item['error']):
                        raise ToolError('INVALID_RESPONSE: invalid calibration error')
                    continue
                try:
                    canonical_id(item.get('collection_id'))
                except ToolError:
                    raise ToolError('INVALID_RESPONSE: invalid calibration collection identity') from None
                if preview and (not isinstance(item.get('confirmation_token'), str) or not item['confirmation_token']):
                    raise ToolError('INVALID_RESPONSE: missing calibration confirmation token')
                if action == 'bind':
                    comparison = item.get('comparison')
                    if (not isinstance(comparison, dict) or not isinstance(comparison.get('id'), str)
                            or not isinstance(comparison.get('name'), str)
                            or name_key(comparison['name']) != name_key(master_name)
                            or not isinstance(comparison.get('warnings'), list)
                            or any(not isinstance(w, str) for w in comparison['warnings'])):
                        raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
                    try:
                        canonical_id(comparison['id'])
                    except ToolError:
                        raise ToolError('INVALID_RESPONSE: invalid calibration master identity') from None
                    if comparison.get('previous_master_name') is not None and not isinstance(comparison['previous_master_name'], str):
                        raise ToolError('INVALID_RESPONSE: invalid previous calibration master')
                    if comparison.get('previous_master_id') is not None:
                        try:
                            canonical_id(comparison['previous_master_id'])
                        except ToolError:
                            raise ToolError('INVALID_RESPONSE: invalid previous calibration master') from None
                    comparison_view(comparison.get('fields'))
                elif type(item.get('bound')) is not bool:
                    raise ToolError('INVALID_RESPONSE: invalid calibration binding state')
            return items

        record = await read_confirmation(ctx, 'calibration:', confirmation, confirmed, target, {'body': body},
                                         preview_message='preview calibration first', expired_message='preview calibration again')
        if record is None:
            items = await request(True)
            code = await save_confirmation(ctx, 'calibration:', target, {'body': body}, items=items)
            status = 'preview'
        else:
            if target != await deletion_binding():
                raise ToolError('INSTANCE_CHANGED: preview calibration again')
            tokens = {item['collection_name']: item['confirmation_token'] for item in record['items']
                      if item.get('error') is None}
            items = await request(False, tokens)
            status = 'submitted'
        output = []
        for item in items:
            result = {'collection_name': item['collection_name'], 'error': item.get('error')}
            if item.get('comparison') is not None:
                comp = item['comparison']
                result['comparison'] = {'name': comp['name'], 'fields': comparison_view(comp['fields']),
                                        'previous_master_name': comp.get('previous_master_name'),
                                        'bias_exposure_seconds': comp.get('bias_exposure_seconds'),
                                        'warnings': comp['warnings']}
            if item.get('bound') is not None:
                result['bound'] = item['bound']
            output.append(result)
        return {'status': status, 'action': action, 'master_name': master_name, 'items': output,
                **({'confirmation': code} if status == 'preview' else {})}

    @server.tool(annotations=READ)
    async def library_find_import_calibration(frame_type: FrameType | MISSING = UNSET,
                                              equipment: EquipmentBinding | None | MISSING = UNSET,
                                              capture: CaptureParameters | None | MISSING = UNSET,
                                              selected_master_names: Annotated[list[Name], Field(max_length=100)] | MISSING = UNSET,
                                              limit: Limit | MISSING = UNSET, continue_with: str | None = None,
                                              *, ctx: Context) -> dict:
        """Find calibration candidates for a collection before importing it, without creating an asset."""
        if continue_with and any(value is not UNSET for value in (frame_type, equipment, capture, selected_master_names, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        target = await pagination_target_binding(api)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'library_find_import_calibration', target, {})
        else:
            names = [] if selected_master_names is UNSET else selected_master_names
            if len({name_key(name) for name in names}) != len(names):
                raise ToolError('INVALID_ARGUMENT: repeated master name')
            body = {'frame_type': 'unknown' if frame_type is UNSET else frame_type}
            if names:
                body['selected_master_names'] = names
            if equipment is not UNSET and equipment is not None:
                body.update(equipment_fields(equipment))
            if capture is not UNSET and capture is not None:
                body.update(capture_fields(capture))
            args = {'body': body, 'limit': 50 if limit is UNSET else limit}
        result = await client.page('calibration-candidates', {}, cursor, args['limit'], body=args['body'],
                                   expected_instance=target[1])
        result['items'] = [{**public(item), 'status': item['status'], 'warnings': item.get('warnings', []),
                            'comparison': comparison_view(item['comparison'])} for item in result['items']]
        return await save_page(ctx, 'library_find_import_calibration', target, {}, args, result)

    async def single_calibration_action(ctx, collection_name, master_names, confirmation, confirmed):
        target = await deletion_binding()
        if len({name_key(name) for name in master_names}) != len(master_names):
            raise ToolError('INVALID_ARGUMENT: repeated master')
        body = {'collection_name': collection_name, 'master_names': master_names}
        async def request(preview, token=None):
            response = await client.call('POST', 'calibration-bindings/named',
                                         body={**body, 'preview': preview,
                                               **({'confirmation_token': token} if token else {})},
                                         expected_instance=target[-1])
            items = response.get('items') if isinstance(response, dict) else None
            if (not isinstance(items, list) or len(items) != len(master_names)
                    or any(not isinstance(item, dict) or not isinstance(item.get('name'), str) for item in items)
                    or {name_key(item['name']) for item in items} != {name_key(name) for name in master_names}):
                raise ToolError('INVALID_RESPONSE: calibration outcome may be unknown; inspect the collection')
            try:
                canonical_id(response.get('collection_id'))
                for item in items:
                    canonical_id(item.get('id'))
            except ToolError:
                raise ToolError('INVALID_RESPONSE: invalid calibration identity') from None
            if preview and (not isinstance(response.get('confirmation_token'), str) or not response['confirmation_token']):
                raise ToolError('INVALID_RESPONSE: missing calibration confirmation token')
            for item in items:
                if (not isinstance(item.get('warnings'), list) or any(not isinstance(w, str) for w in item['warnings'])
                        or (item.get('previous_master_name') is not None and not isinstance(item['previous_master_name'], str))):
                    raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
                comparison_view(item.get('fields'))
            return response
        record = await read_confirmation(ctx, 'calibration-single:', confirmation, confirmed, target, {'body': body},
                                         preview_message='preview calibration first', expired_message='preview calibration again')
        if record is None:
            result = await request(True)
            code = await save_confirmation(ctx, 'calibration-single:', target, {'body': body}, preview=result)
            status = 'preview'
        else:
            result = await request(False, record['preview']['confirmation_token'])
            if result['collection_id'] != record['preview']['collection_id']:
                raise ToolError('INVALID_RESPONSE: calibration result identifies a different collection')
            status = 'submitted'
        return {'status': status, 'collection_name': collection_name, 'items': [
            {'name': item['name'], 'fields': comparison_view(item['fields']),
             'previous_master_name': item.get('previous_master_name'),
             'bias_exposure_seconds': item.get('bias_exposure_seconds'), 'warnings': item['warnings']}
            for item in result['items']], **({'confirmation': code} if status == 'preview' else {})}


    @server.tool(annotations=WRITE)
    async def library_bind_calibration(collection_name: Name, master_names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                       confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview and confirm binding or replacing calibration masters for a collection."""
        return await single_calibration_action(ctx, collection_name, master_names, confirmation, confirmed)

    @server.tool(annotations=DELETE)
    async def library_unbind_calibration(collection_name: Name, master_name: Name,
                                         confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm removal of a calibration binding."""
        return await calibration_action(ctx, [collection_name], master_name, 'unbind', confirmation, confirmed)

    @server.tool(annotations=WRITE)
    async def library_batch_calibration(collection_names: Annotated[list[Name], Field(min_length=1, max_length=100)],
                                        master_name: Name, action: Literal['bind', 'unbind'],
                                        confirmation: str | None = None, confirmed: bool = False, *, ctx: Context) -> dict:
        """Preview, then confirm batch binding or removal. Results report per-target errors; bound is the prior state."""
        return await calibration_action(ctx, collection_names, master_name, action, confirmation, confirmed)
