"""Project asset references."""

from fastmcp.exceptions import ToolError

from ...api import status
from ...api.errors import canonical_id, write_result_unconfirmed
from ...api.projects.views import logical_path, node_view
from ...protocol.naming import key
from ...protocol.payloads import compact
from .tree import project_record


async def add_assets(client, *, project_name, folder_path, assets):
    target = await status.target_binding(client)
    project = await project_record(client, project_name, target[1])
    folder_path = logical_path(folder_path)
    entries = [compact(resource_name=item.name, name=item.alias) for item in assets]
    try:
        result = await client.call('POST', f"projects/{project['id']}/references",
                                   body={'parent_path': folder_path, 'assets': entries},
                                   expected_instance=target[1])
        rows = result.get('items') if isinstance(result, dict) else None
        if not isinstance(rows, list) or len(rows) != len(entries):
            raise ToolError('INVALID_RESPONSE: invalid project reference receipt')
        items = []
        for row, requested in zip(rows, assets):
            item = node_view(row, folder_path)
            if (not isinstance(row.get('resource_id'), str)
                    or key(row['resource_name']) != key(requested.name)
                    or key(row['name']) != key(requested.alias or requested.name)):
                raise ToolError('INVALID_RESPONSE: project reference does not match request')
            try:
                canonical_id(row['resource_id'])
            except ToolError:
                raise ToolError('INVALID_RESPONSE: invalid project resource identifier') from None
            items.append(item)
    except ToolError as exc:
        if not write_result_unconfirmed(exc):
            raise
        raise ToolError('PROJECT_REFERENCES_UNCONFIRMED: additions may have completed; inspect the original project before retrying') from exc
    return {'project_name': project['name'], 'items': items}
