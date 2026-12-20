"""Library asset queries and edits."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...api.library.views import comparison_view, public, validate_summary
from ....core.errors import StorageError, WriteUnconfirmed
from ...protocol.annotations import UNSET
from ...protocol.confirmations import confirm, preview
from ...protocol.binding import require_library
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import capture_fields, compact, patch, resource
from . import failure, unexpected_output
from .payloads import equipment_fields


async def list_assets(services, ctx, *, query, asset_type, frame_type, master_type, calibration_state,
                      equipment_group, filter_name, camera, capture, project_name, unknown, sort_by,
                      limit, continue_with):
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
    require_library(services)
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_list', {})
    params = compact(q=args['query'], frame_type=args['frame_type'], master_type=args['master_type'],
                     calibration_state=args['calibration_state'],
                     equipment=args['equipment_group'], filter=args['filter_name'], camera=args['camera'],
                     sort=args['sort_by'], asset_type=args['asset_type'], project_name=args['project_name'],
                     unknown=','.join(args['unknown']) or None)
    if args['capture'] is not None:
        params.update({name: value for name, value in args['capture'].items() if value is not None})
    scope = ['assets', params, None]
    try:
        page = await services.library.list_assets(prepare_query(params, args['limit'], cursor, scope))
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('asset page') from exc
    result = page_with_cursor(page, scope)
    result['items'] = [public(row) for row in result['items']]
    return await save_page(ctx, 'library_list', {}, args, result)


async def get_asset(services, name):
    require_library(services)
    try:
        resolved = await services.library.resolve({'name': name})
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('catalog resolution') from exc
    row = resolved.get('resource')
    validate_summary(row)
    if key(row['name']) != key(name) or resolved.get('kind') != resource(row['asset_type']):
        raise unexpected_output('catalog resolution')
    result = public(row)
    if row['asset_type'] == 'subframe_collection':
        masters = resolved.get('calibration_masters')
        if not isinstance(masters, dict) or not isinstance(masters.get('items'), list):
            raise unexpected_output('calibration masters')
        for master in masters['items']:
            if (not isinstance(master, dict) or master.get('status') not in ('match', 'difference', 'unknown')
                    or not isinstance(master.get('warnings'), list)
                    or any(not isinstance(w, str) for w in master['warnings'])):
                raise unexpected_output('calibration master')
        result['calibration_masters'] = [
            {**public(master), 'status': master['status'], 'warnings': master.get('warnings', []),
             'comparison': comparison_view(master['comparison'], row, master)}
            for master in masters['items']
        ]
    return result


async def update_asset(services, *, name, new_name, notes, equipment, frame_type, calibration_state,
                       master_type, capture, ctx=None, master_names=None, confirmation=None, confirmed=False, continue_with=None):
    require_library(services)
    changes = {**patch(name=new_name, notes=notes, frame_type=frame_type, calibration_state=calibration_state,
                       master_type=master_type),
               **capture_fields(capture), **equipment_fields(equipment)}
    if master_names:
        changes["master_names"] = master_names
    if continue_with is not None:
        if changes or confirmation is not None or confirmed:
            raise ToolError("CONTINUATION_MISMATCH: pass only name and continue_with for the next impact page")
        saved, offset = await load_page(ctx, continue_with, "library_update", {"name": name})
        changes = saved["patch"]
    elif not changes:
        raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
    request = {"name": name, "patch": changes}
    record = await confirm(ctx, "library_update", "preview library_update", confirmation, confirmed, request)
    if record:
        request.update(expected_id=record["target"], confirmation_token=record["token"])
    elif continue_with is not None or changes.keys() & {"equipment_group", "camera", "frame_type", "master_type", "master_names"}:
        try:
            impact = await services.library.preview_update(request)
        except StorageError as exc:
            raise failure(exc) from exc
        except ValidationError as exc:
            raise unexpected_output("edit preview") from exc
        token = impact["confirmation_token"]
        if continue_with is not None and (saved["token"] != token or saved["target"] != impact["id"]):
            raise ToolError("REVISION_CONFLICT: affected bindings changed; preview library_update again from the start")
        if impact["detach"]:
            start = offset if continue_with is not None else 0
            end = start + 50
            total = max(len(impact["detach"]), len(impact["keep"]))
            if start >= total:
                raise ToolError("CONTINUATION_EXPIRED: preview library_update again")
            result = {"status": "preview", "name": name, "detach": impact["detach"][start:end],
                      "keep": impact["keep"][start:end], "attach": impact["attach"],
                      "detach_count": len(impact["detach"]), "keep_count": len(impact["keep"])}
            if end < total:
                page = await save_page(ctx, "library_update", {"name": name},
                                       {"target": impact["id"], "token": token, "patch": changes},
                                       {"next_cursor": end, "items": result["detach"]})
                if not page["continue_with"]:
                    raise ToolError("SESSION_SCOPE_UNAVAILABLE: impact continuation requires a session")
                return {**result, "continue_with": page["continue_with"]}
            result["confirmation"] = await preview(ctx, "library_update", request, target=impact["id"], token=token)
            return result
        request.update(expected_id=impact["id"], confirmation_token=impact["confirmation_token"])
    try:
        result = await services.library.update_asset(request)
    except (WriteUnconfirmed, ValidationError) as exc:
        raise update_unconfirmed(name, changes.get("name")) from exc
    except StorageError as exc:
        raise failure(exc) from exc
    try:
        updated = public(result["resource"])
        if (key(updated["name"]) != key(changes.get("name", name))
                or not isinstance(result.get("updated_fields"), list)
                or not isinstance(result.get("cleared_fields"), list)):
            raise unexpected_output("update receipt")
        updated["updated_fields"] = result["updated_fields"]
        updated["cleared_fields"] = result["cleared_fields"]
        for field in ("detach", "attach"):
            if result.get(field):
                updated[field] = result[field][:50]
                updated[field + "_count"] = len(result[field])
        return updated
    except (ToolError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise update_unconfirmed(name, changes.get("name")) from exc


def update_unconfirmed(name, new_name):
    """Check both names after a potentially committed rename."""
    checks = f"library_get(name={name!r})"
    if new_name and new_name != name:
        checks += f" and library_get(name={new_name!r})"
    return ToolError(f"UPDATE_UNCONFIRMED: check {checks} in the current library; "
                     "do not retry until the original asset is identified")
