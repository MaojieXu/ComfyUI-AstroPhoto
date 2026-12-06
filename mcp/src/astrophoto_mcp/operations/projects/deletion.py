"""Project and logical-node deletion state machines."""

from fastmcp import Context
from fastmcp.exceptions import ToolError

from ...api import status
from ...api.errors import write_result_unconfirmed
from ...protocol.confirmations import confirm, preview
from .tree import node_record, project_record


async def impact(client, project, path, expected_instance):
    result = await client.call('GET', f"projects/{project['id']}",
                               params={"path": path, "view": "impact"}, expected_instance=expected_instance)
    return {"project_name": project["name"], "path": path, **result}


async def remove(client, project, path, expected_instance, expected_impact):
    route = f"projects/{project['id']}"
    removed_id = project['id']
    if path != "/":
        row = await node_record(client, project, path, expected_instance)
        route += f"/nodes/{row['id']}"
        removed_id = row['id']
    try:
        result = await client.call('DELETE', route, body={"expected_impact": expected_impact},
                                   expected_instance=expected_instance)
    except ToolError as exc:
        if not write_result_unconfirmed(exc):
            raise
        raise ToolError("PROJECT_REMOVE_UNCONFIRMED: deletion may have completed; inspect the original project before retrying") from exc
    if (not isinstance(result, dict) or result.get("id") != removed_id or result.get("deleted") is not True
            or any(type(result.get(key)) is not int or result[key] < 0
                   for key in ("affected_folders", "affected_references"))):
        raise ToolError("PROJECT_REMOVE_UNCONFIRMED: deletion may have completed; inspect the original project before retrying")
    return {"status": "removed", "project_name": project["name"], "path": path,
            "affected_folders": result["affected_folders"], "affected_references": result["affected_references"]}


async def project_impact(ctx: Context, client, *, project_name, path):
    target = await status.target_binding(client)
    project = await project_record(client, project_name, target[1])
    result = await impact(client, project, path, target[1])
    token = result.pop('impact_token', None)
    if (not isinstance(token, str) or not token
            or any(type(result.get(key)) is not int or result[key] < 0
                   for key in ('affected_folders', 'affected_references'))):
        raise ToolError('INVALID_RESPONSE: invalid project deletion impact')
    code = await preview(ctx, 'project-deletion', target,
                         {'project_id': project['id'], 'path': path}, impact_token=token)
    return {**result, 'confirmation': code}


async def _confirmed(ctx, client, *, project_name, confirmation, confirmed, path):
    target = await status.target_binding(client)
    project = await project_record(client, project_name, target[1])
    record = await confirm(ctx, 'project-deletion', 'inspect project impact', confirmation, confirmed, target,
                           {'project_id': project['id'], 'path': path},
                           expired_action='inspect impact and obtain approval')
    return project, target, record['impact_token']


async def delete_project(ctx: Context, client, *, project_name, confirmation, confirmed):
    project, target, token = await _confirmed(ctx, client, project_name=project_name, confirmation=confirmation,
                                              confirmed=confirmed, path='/')
    return await remove(client, project, '/', target[1], token)


async def remove_node(ctx: Context, client, *, project_name, path, confirmation, confirmed):
    if path == '/':
        raise ToolError('INVALID_PATH: use project_delete to remove the project')
    project, target, token = await _confirmed(ctx, client, project_name=project_name, confirmation=confirmation,
                                              confirmed=confirmed, path=path)
    return await remove(client, project, path, target[1], token)
