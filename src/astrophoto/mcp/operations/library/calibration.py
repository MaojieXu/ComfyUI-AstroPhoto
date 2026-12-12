"""Calibration candidate lookup and binding state machines."""

import re
from contextlib import contextmanager

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.errors import canonical_id
from ...api.library.views import comparison_view, public
from ...protocol.annotations import UNSET
from ...protocol.binding import target_binding
from ...protocol.confirmations import confirm, preview
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import capture_fields, compact
from . import failure, unexpected_output
from .payloads import equipment_fields

ERROR_CODE = re.compile(r'[A-Z][A-Z0-9_]{0,127}')


async def find_calibration(services, ctx, *, collection_name, master_type, query, sort_by, limit, continue_with):
    args, continue_with = page_arguments(
        {'master_type': master_type, 'query': query, 'sort_by': sort_by, 'limit': limit,
         'continue_with': continue_with},
        {'master_type': None, 'query': '', 'sort_by': 'name_asc', 'limit': 50})
    target = await target_binding(services)
    identity = {'collection_name': key(collection_name)}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_find_calibration', target, identity)
    params = compact(collection_name=collection_name, master_type=args['master_type'], q=args['query'],
                     sort=args['sort_by'])
    scope = ['calibration_master', params]
    query_params = prepare_query(params, args['limit'], cursor, scope)
    if cursor is not None:
        query_params['expected_collection_id'] = args['collection_id']
    try:
        raw = await services.library.calibration_candidates(target[1], query_params)
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('calibration page') from exc
    collection_id = raw.get('collection_id')
    try:
        canonical_id(collection_id)
    except ToolError:
        raise unexpected_output('collection identity') from None
    if cursor is not None and collection_id != args['collection_id']:
        raise unexpected_output('calibration page identifying a different collection')
    args['collection_id'] = collection_id
    result = page_with_cursor(raw, scope)
    result['collection_name'] = collection_name
    result['items'] = [{**public(item), 'status': item['status'], 'warnings': item.get('warnings', []),
                        'comparison': comparison_view(item['comparison'])} for item in result['items']]
    return await save_page(ctx, 'library_find_calibration', target, identity, args, result)


async def find_import_calibration(services, ctx, *, frame_type, equipment, capture, selected_master_names,
                                  limit, continue_with):
    args, continue_with = page_arguments(
        {'frame_type': frame_type, 'equipment': equipment, 'capture': capture,
         'selected_master_names': selected_master_names, 'limit': limit, 'continue_with': continue_with},
        {'frame_type': UNSET, 'equipment': None, 'capture': None, 'selected_master_names': [], 'limit': 50})
    target = await target_binding(services)
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_find_import_calibration', target, {})
    else:
        names = args['selected_master_names']
        if len({key(name) for name in names}) != len(names):
            raise ToolError('INVALID_ARGUMENT: repeated master name')
        body = {'frame_type': 'unknown' if args['frame_type'] is UNSET else args['frame_type']}
        if names:
            body['selected_master_names'] = names
        if args['equipment'] is not None:
            body.update(equipment_fields(args['equipment']))
        if args['capture'] is not None:
            body.update(capture_fields(args['capture']))
        args = {'body': body, 'limit': args['limit']}
    scope = ['calibration-candidates', {}, args['body']]
    try:
        raw = await services.library.import_candidates(
            target[1], args['body'], prepare_query({}, args['limit'], cursor, scope))
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('calibration candidate page') from exc
    result = page_with_cursor(raw, scope)
    result['items'] = [{**public(item), 'status': item['status'], 'warnings': item.get('warnings', []),
                        'comparison': comparison_view(item['comparison'])} for item in result['items']]
    return await save_page(ctx, 'library_find_import_calibration', target, {}, args, result)


async def calibration_action(ctx, services, *, collection_names, master_name, action, confirmation, confirmed):
    target = await target_binding(services)
    collection_names = [name.strip() for name in collection_names]
    if any(not name for name in collection_names):
        raise ToolError('INVALID_ARGUMENT: collection name must not be blank')
    if len({key(name) for name in collection_names}) != len(collection_names):
        raise ToolError('INVALID_ARGUMENT: repeated collection')
    body = {'collection_names': collection_names, 'master_name': master_name, 'action': action}

    async def request(preview_mode, tokens=None):
        try:
            result = await services.library.batch_calibration(target[1], {
                **body, 'preview': preview_mode,
                **({'confirmation_tokens': tokens} if tokens is not None else {})})
        except WriteUnconfirmed as exc:
            raise calibration_unconfirmed(body['collection_names']) from exc
        except StorageError as exc:
            raise failure(exc) from exc
        except ValidationError as exc:
            raise (unexpected_output('calibration outcome') if preview_mode
                   else calibration_unconfirmed(body['collection_names'])) from exc
        with receipt_check(preview_mode, collection_names):
            items = result.get('items') if isinstance(result, dict) else None
            if (not isinstance(items, list) or len(items) != len(collection_names)
                    or any(not isinstance(item, dict) for item in items)
                    or [item.get('collection_name') for item in items] != collection_names):
                raise ToolError('INVALID_RESPONSE: calibration outcome may be unknown; inspect the collections')
            for item in items:
                if item.get('error') is not None:
                    if not isinstance(item['error'], str) or not ERROR_CODE.fullmatch(item['error']):
                        raise ToolError('INVALID_RESPONSE: invalid calibration error')
                    continue
                try:
                    canonical_id(item.get('collection_id'))
                except ToolError:
                    raise ToolError('INVALID_RESPONSE: invalid calibration collection identity') from None
                if preview_mode and (not isinstance(item.get('confirmation_token'), str) or not item['confirmation_token']):
                    raise ToolError('INVALID_RESPONSE: missing calibration confirmation token')
                if action == 'bind':
                    comparison = item.get('comparison')
                    if (not isinstance(comparison, dict) or not isinstance(comparison.get('id'), str)
                            or not isinstance(comparison.get('name'), str)
                            or key(comparison['name']) != key(master_name)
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
            if not preview_mode:
                for old, current in zip(record["items"], items, strict=True):
                    if current.get("error") is not None:
                        continue
                    if (old.get("error") is not None or old["collection_id"] != current["collection_id"]
                            or action == "bind" and old["comparison"]["id"] != current["comparison"]["id"]):
                        raise unexpected_output("calibration target")
        return items

    record = await confirm(ctx, 'calibration', 'preview calibration', confirmation, confirmed, target,
                           {'body': body})
    if record is None:
        items = await request(True)
        code = await preview(ctx, 'calibration', target, {'body': body}, items=items)
        status_name = 'preview'
    else:
        if target != await target_binding(services):
            raise ToolError('INSTANCE_CHANGED: preview calibration again')
        tokens = {item['collection_name']: item['confirmation_token'] for item in record['items']
                  if item.get('error') is None}
        items = await request(False, tokens)
        status_name = 'submitted'
    with receipt_check(record is None, collection_names):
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
        return {'status': status_name, 'action': action, 'master_name': master_name, 'items': output,
                **({'confirmation': code} if status_name == 'preview' else {})}


async def bind_calibration(ctx, services, *, collection_name, master_names, confirmation, confirmed):
    target = await target_binding(services)
    if len({key(name) for name in master_names}) != len(master_names):
        raise ToolError('INVALID_ARGUMENT: repeated master')
    body = {'collection_name': collection_name, 'master_names': master_names}

    async def request(preview_mode, token=None):
        try:
            response = await services.library.bind_calibration_by_name(target[1], {
                **body, 'preview': preview_mode,
                **({'confirmation_token': token} if token else {})})
        except WriteUnconfirmed as exc:
            raise calibration_unconfirmed([collection_name]) from exc
        except StorageError as exc:
            raise failure(exc) from exc
        except ValidationError as exc:
            raise (unexpected_output('calibration outcome') if preview_mode
                   else calibration_unconfirmed([collection_name])) from exc
        with receipt_check(preview_mode, [collection_name]):
            items = response.get('items') if isinstance(response, dict) else None
            if (not isinstance(items, list) or len(items) != len(master_names)
                    or any(not isinstance(item, dict) or not isinstance(item.get('name'), str) for item in items)
                    or {key(item['name']) for item in items} != {key(name) for name in master_names}):
                raise ToolError('INVALID_RESPONSE: calibration outcome may be unknown; inspect the collection')
            try:
                canonical_id(response.get('collection_id'))
                for item in items:
                    canonical_id(item.get('id'))
            except ToolError:
                raise ToolError('INVALID_RESPONSE: invalid calibration identity') from None
            if preview_mode and (not isinstance(response.get('confirmation_token'), str) or not response['confirmation_token']):
                raise ToolError('INVALID_RESPONSE: missing calibration confirmation token')
            for item in items:
                if (not isinstance(item.get('warnings'), list) or any(not isinstance(w, str) for w in item['warnings'])
                        or (item.get('previous_master_name') is not None and not isinstance(item['previous_master_name'], str))):
                    raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
                comparison_view(item.get('fields'))
            if not preview_mode:
                original = record["preview"]
                if (response["collection_id"] != original["collection_id"]
                        or {key(i["name"]): i["id"] for i in items}
                        != {key(i["name"]): i["id"] for i in original["items"]}):
                    raise unexpected_output("calibration target")
        return response

    record = await confirm(ctx, 'calibration-single', 'preview calibration', confirmation, confirmed, target,
                           {'body': body})
    if record is None:
        result = await request(True)
        code = await preview(ctx, 'calibration-single', target, {'body': body}, preview=result)
        status_name = 'preview'
    else:
        result = await request(False, record['preview']['confirmation_token'])
        status_name = 'submitted'
    with receipt_check(record is None, [collection_name]):
        return {'status': status_name, 'collection_name': collection_name, 'items': [
            {'name': item['name'], 'fields': comparison_view(item['fields']),
             'previous_master_name': item.get('previous_master_name'),
             'bias_exposure_seconds': item.get('bias_exposure_seconds'), 'warnings': item['warnings']}
            for item in result['items']], **({'confirmation': code} if status_name == 'preview' else {})}


@contextmanager
def receipt_check(preview_mode, names):
    """Invalid previews are read failures. Invalid write receipts need reconciliation."""
    try:
        yield
    except (ToolError, KeyError, TypeError, ValueError, AttributeError) as exc:
        if preview_mode:
            raise unexpected_output("calibration preview") from exc
        raise calibration_unconfirmed(names) from exc


def calibration_unconfirmed(collection_names):
    """Return the tool error for a binding change whose receipt could not be confirmed."""
    names = ', '.join(collection_names)
    return ToolError(f'CALIBRATION_UNCONFIRMED: bindings of {names} may have changed; '
                     f'check each original collection with library_get on the original instance before retrying')
